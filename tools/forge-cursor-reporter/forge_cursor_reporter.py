#!/usr/bin/env python3
"""Forge Cursor reporter for HOODOO-LAPTOP.

Builds a small, metadata-only Cursor activity report and (only when asked)
posts it to the Forge Monitor API using the forge.monitor.v1 contract.

Safety defaults
---------------
* Dry-run is the default. Nothing leaves this machine unless --live is given.
* --live also requires a credential. The credential is read from the
  environment variable FORGE_AGENT_TOKEN, or from the file named by
  FORGE_AGENT_TOKEN_FILE. That file must be outside any git work tree.
  The token is never printed, logged, or written to the report.
* The report holds only: git branch, task sentence, last test counts, last
  commit SHA, and UTC timestamps. No source code, no file contents, no diffs,
  no commit messages, no environment, no paths beyond the repo folder name.
* Heartbeat and status are NOT posted by default. The server dashboard
  currently picks the newest status/heartbeat across all agents, so a second
  agent posting them would take over the Hoodoo Base card. Events and tests
  are posted by default. Use --channels to add heartbeat,status only after the
  dashboard is made per-agent (see docs/hoodoo-forge/cursor/HOODOO_LAPTOP_PLAN.md).
* The script refuses the Hoodoo Base and legacy agent ids.

Rate limits (per agent id, per type, enforced by the server)
  heartbeat 3 s, status 10 s, screenshot 2 s, events 1 s (tests 1 s).
This script never posts screenshots. Loop intervals are clamped to at least
these values and a 429 is honoured with Retry-After.

Python 3.9+ standard library only.

Examples
  python forge_cursor_reporter.py --repo ~/projects/hoodoo-p17 --task "Build the Forge dashboard"
  FORGE_AGENT_TOKEN_FILE=~/.hoodoo/laptop.token python forge_cursor_reporter.py --live --repo ...
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import time
import urllib.error
import urllib.request
import uuid
from datetime import datetime, timezone
from pathlib import Path

SCHEMA = "forge.monitor.v1"
DEFAULT_BASE = "https://forge.hoodooak.com/api/v1/forge"
DEFAULT_AGENT_ID = "forge-agent-hoodoo-laptop"
DEFAULT_COMPUTER = "HOODOO-LAPTOP"
FORBIDDEN_AGENT_IDS = {"forge-agent-51982cd23578", "claude-windows-monitor"}
AGENT_ID_RE = re.compile(r"^[A-Za-z0-9._:-]{3,80}$")

# Server rate limits, seconds per (agent_id, type).
MIN_INTERVAL = {"heartbeat": 3, "status": 10, "events": 1, "tests": 1, "screenshot": 2}
CHANNELS = ("events", "tests", "heartbeat", "status")
DEFAULT_CHANNELS = ("events", "tests")

TASK_LIMIT = 240
MESSAGE_LIMIT = 500

SECRET_PATTERNS = [
    re.compile(r"hfm_[A-Za-z0-9_-]{6,}"),
    re.compile(r"(?i)bearer\s+[A-Za-z0-9._~+/=-]{8,}"),
    re.compile(r"(?i)(token|secret|password|passwd|api[_-]?key|authorization)\s*[:=]\s*\S+"),
    re.compile(r"\b[A-Fa-f0-9]{32,}\b"),
    re.compile(r"\b[A-Za-z0-9_-]{40,}\b"),
]


def utc_now() -> datetime:
    return datetime.now(timezone.utc).replace(microsecond=0)


def iso(value: datetime) -> str:
    return value.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def scrub(text: str, limit: int) -> str:
    """Keep one short line of plain text and remove anything that looks like a secret."""
    text = " ".join(str(text).replace("\x00", " ").split())
    for pattern in SECRET_PATTERNS:
        text = pattern.sub("[redacted]", text)
    return text[:limit]


def git(repo: Path, *args: str) -> str:
    try:
        out = subprocess.run(
            ["git", "-C", str(repo), *args],
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return ""
    return out.stdout.strip() if out.returncode == 0 else ""


def inside_git_work_tree(path: Path) -> bool:
    folder = path if path.is_dir() else path.parent
    return git(folder, "rev-parse", "--is-inside-work-tree") == "true"


def load_token() -> str | None:
    """Return the credential or None. Never prints it."""
    token = os.environ.get("FORGE_AGENT_TOKEN", "").strip()
    file_name = os.environ.get("FORGE_AGENT_TOKEN_FILE", "").strip()
    if not token and file_name:
        path = Path(file_name).expanduser().resolve()
        if inside_git_work_tree(path):
            raise SystemExit("FORGE_AGENT_TOKEN_FILE is inside a git work tree. Move it outside git.")
        if os.name == "posix" and path.exists() and (path.stat().st_mode & 0o077):
            raise SystemExit("FORGE_AGENT_TOKEN_FILE must be private (chmod 600).")
        try:
            token = path.read_text(encoding="utf-8").strip()
        except OSError:
            raise SystemExit("FORGE_AGENT_TOKEN_FILE could not be read.")
    if not token:
        return None
    if not token.startswith("hfm_"):
        raise SystemExit("The credential does not look like a Forge agent credential (hfm_...).")
    return token


def read_task(args: argparse.Namespace) -> str:
    if args.task:
        return scrub(args.task, TASK_LIMIT)
    if args.task_file:
        try:
            first = Path(args.task_file).expanduser().read_text(encoding="utf-8").strip().splitlines()
        except OSError:
            return ""
        return scrub(first[0], TASK_LIMIT) if first else ""
    return scrub(os.environ.get("FORGE_CURSOR_TASK", ""), TASK_LIMIT)


def read_tests(args: argparse.Namespace) -> dict:
    """Only counts and a time. Accepts a JSON file or the last pytest-style summary line of a log."""
    empty = {"state": "not_reported", "passed": None, "failed": None, "ts_utc": None}
    if not args.test_result_file:
        return empty
    path = Path(args.test_result_file).expanduser()
    try:
        raw = path.read_text(encoding="utf-8", errors="replace")
        modified = datetime.fromtimestamp(path.stat().st_mtime, timezone.utc)
    except OSError:
        return empty
    passed = failed = None
    stamp = iso(modified)
    try:
        data = json.loads(raw)
        if isinstance(data, dict):
            passed = data.get("passed") if isinstance(data.get("passed"), int) else None
            failed = data.get("failed") if isinstance(data.get("failed"), int) else None
            if isinstance(data.get("ts_utc"), str):
                stamp = scrub(data["ts_utc"], 30)
    except ValueError:
        for line in reversed(raw.splitlines()[-200:]):
            p = re.search(r"(\d+)\s+passed", line)
            f = re.search(r"(\d+)\s+failed", line)
            if p or f:
                passed = int(p.group(1)) if p else 0
                failed = int(f.group(1)) if f else 0
                break
    if passed is None and failed is None:
        return empty
    return {"state": "reported", "passed": passed or 0, "failed": failed or 0, "ts_utc": stamp}


def collect(args: argparse.Namespace) -> dict:
    repo = Path(args.repo).expanduser().resolve()
    branch = git(repo, "rev-parse", "--abbrev-ref", "HEAD") or "unknown"
    sha = git(repo, "rev-parse", "HEAD")
    commit_utc = git(repo, "log", "-1", "--format=%cI")
    committed = None
    if commit_utc:
        try:
            committed = iso(datetime.fromisoformat(commit_utc))
        except ValueError:
            committed = None
    return {
        "repo": scrub(repo.name, 60),
        "branch": scrub(branch, 120),
        "task": read_task(args),
        "tests": read_tests(args),
        "last_commit_sha": sha if re.fullmatch(r"[0-9a-f]{40}", sha) else None,
        "last_commit_utc": committed,
        "collected_utc": iso(utc_now()),
    }


def summary_message(report: dict) -> str:
    tests = report["tests"]
    if tests["state"] == "reported":
        test_text = f"tests passed {tests['passed']} failed {tests['failed']} at {tests['ts_utc']}"
    else:
        test_text = "tests not reported"
    sha = (report["last_commit_sha"] or "none")[:12]
    task = report["task"] or "no task text"
    return scrub(f"Cursor on {report['branch']}: {task} | {test_text} | commit {sha}", MESSAGE_LIMIT)


class Sequence:
    """instance-counter revisions. The counter must increase for each new document."""

    def __init__(self) -> None:
        self.instance = uuid.uuid4().hex[:8]
        self.counter = 0

    def next(self) -> str:
        self.counter += 1
        return f"{self.instance}-{self.counter:06d}"


def envelope(agent_id: str) -> dict:
    return {"schema_version": SCHEMA, "agent_id": agent_id}


def event_id(prefix: str, content: str, stamp: str) -> str:
    return prefix + hashlib.sha256((content + stamp).encode()).hexdigest()[:24]


def build_payloads(args: argparse.Namespace, report: dict, seq: Sequence, started: float) -> dict:
    now = iso(utc_now())
    uptime = int(time.monotonic() - started)
    payloads: dict[str, dict] = {}
    message = summary_message(report)

    payloads["events"] = {
        **envelope(args.agent_id),
        "events": [
            {
                "id": event_id("cursor-act-", message, now),
                "ts_utc": now,
                "type": "activity",
                "source": "cursor-hoodoo-laptop",
                "message": message,
                "session_id": args.session_id,
            }
        ],
    }
    tests = report["tests"]
    if tests["state"] == "reported":
        text = scrub(f"Tests passed {tests['passed']} failed {tests['failed']} at {tests['ts_utc']}", MESSAGE_LIMIT)
        payloads["tests"] = {
            **envelope(args.agent_id),
            "events": [
                {
                    "id": event_id("cursor-test-", text, now),
                    "ts_utc": now,
                    "type": "test",
                    "source": "cursor-hoodoo-laptop",
                    "message": text,
                    "session_id": args.session_id,
                }
            ],
        }
    payloads["heartbeat"] = {
        **envelope(args.agent_id),
        "ts_utc": now,
        "computer": args.computer,
        "uptime_s": uptime,
        "publish_every_s": args.interval,
        "offline_if_older_than_s": max(120, args.interval * 4),
        "revision": seq.next(),
    }
    development = {
        "session_id": args.session_id,
        "phase": "Cursor development",
        "milestone": report["branch"],
        "task": report["task"] or "Not reported",
        "application": "Cursor",
        "last_commit_sha": report["last_commit_sha"],
        "last_commit_utc": report["last_commit_utc"],
    }
    if tests["state"] == "reported":
        development["tests"] = {"passed": tests["passed"], "failed": tests["failed"]}
    payloads["status"] = {
        **envelope(args.agent_id),
        "revision": seq.next(),
        "session_id": args.session_id,
        "generated_at_utc": now,
        "publisher": "cursor-reporter",
        "computer": args.computer,
        "computer_state": "online",
        "offline_after_s": max(120, args.interval * 4),
        "monitor_uptime_s": uptime,
        "development": development,
        "progress": message,
        "applications": [{"id": "cursor", "name": "Cursor", "module": "development", "state": "running", "detail": report["branch"]}],
        "owner_actions": [],
        "notifications": [],
        "warnings": [],
        "errors": [],
    }
    return payloads


ENDPOINTS = {
    "events": "/events",
    "tests": "/tests",
    "heartbeat": "/agents/heartbeat",
    "status": "/status",
}


def post(base: str, path: str, token: str, body: dict, idempotency: str | None) -> tuple[int, str]:
    data = json.dumps(body, ensure_ascii=False).encode("utf-8")
    request = urllib.request.Request(base + path, data=data, method="POST")
    request.add_header("Authorization", "Bearer " + token)
    request.add_header("Content-Type", "application/json")
    request.add_header("User-Agent", "forge-cursor-reporter/0.1")
    if idempotency:
        request.add_header("Idempotency-Key", idempotency)
    try:
        with urllib.request.urlopen(request, timeout=20) as response:
            return response.status, response.headers.get("Retry-After", "")
    except urllib.error.HTTPError as error:
        return error.code, error.headers.get("Retry-After", "")
    except (urllib.error.URLError, TimeoutError, OSError):
        return 0, ""


def run_once(args: argparse.Namespace, token: str | None, seq: Sequence, started: float, last: dict) -> bool:
    report = collect(args)
    fingerprint = json.dumps({k: v for k, v in report.items() if k != "collected_utc"}, sort_keys=True)
    payloads = build_payloads(args, report, seq, started)
    changed = fingerprint != last.get("fingerprint")
    last["fingerprint"] = fingerprint
    keep_going = True
    for channel in args.channels:
        if channel not in payloads:
            continue
        if channel in ("events", "tests") and not changed and args.loop:
            continue
        body = payloads[channel]
        if not args.live:
            print(f"[dry-run] POST {args.base_url}{ENDPOINTS[channel]}  (Authorization: Bearer <not sent>)")
            print(json.dumps(body, indent=2, ensure_ascii=False))
            continue
        if time.monotonic() < last.get(channel, 0):
            continue
        status, retry = post(args.base_url, ENDPOINTS[channel], token or "", body, body.get("revision") if channel == "status" else None)
        wait = MIN_INTERVAL[channel]
        if status == 429:
            wait = max(wait, int(retry) if retry.isdigit() else wait)
        last[channel] = time.monotonic() + wait
        print(f"{iso(utc_now())} {channel} -> HTTP {status}")
        if status in (401, 403):
            print("The credential was rejected. Stopping. Ask the owner to check the credential page.", file=sys.stderr)
            keep_going = False
            break
    return keep_going


def parse_args(argv: list[str]) -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Forge Cursor reporter (dry-run by default)")
    p.add_argument("--repo", default=".", help="git work tree to describe (branch and last commit SHA only)")
    p.add_argument("--task", help="short task sentence (or FORGE_CURSOR_TASK, or --task-file)")
    p.add_argument("--task-file", help="file whose first line is the current task sentence")
    p.add_argument("--test-result-file", help="JSON {passed,failed,ts_utc} or a log with a pytest-style summary line")
    p.add_argument("--agent-id", dest="agent_id", default=os.environ.get("FORGE_AGENT_ID", DEFAULT_AGENT_ID))
    p.add_argument("--computer", default=DEFAULT_COMPUTER)
    p.add_argument("--base-url", dest="base_url", default=os.environ.get("FORGE_BASE_URL", DEFAULT_BASE))
    p.add_argument("--session-id", dest="session_id", default="cursor-" + uuid.uuid4().hex[:8])
    p.add_argument("--channels", default=",".join(DEFAULT_CHANNELS), help="comma list from: " + ",".join(CHANNELS))
    p.add_argument("--live", action="store_true", help="really post. Needs a credential. Default is dry-run")
    p.add_argument("--allow-status-takeover", action="store_true", help="permit heartbeat/status channels (the dashboard is not per-agent yet)")
    p.add_argument("--loop", action="store_true", help="repeat until stopped")
    p.add_argument("--interval", type=int, default=30, help="loop seconds, clamped to the slowest enabled channel minimum")
    args = p.parse_args(argv)
    args.base_url = args.base_url.rstrip("/")
    args.channels = [c.strip() for c in args.channels.split(",") if c.strip()]
    return args


def main(argv: list[str]) -> int:
    args = parse_args(argv)
    if not AGENT_ID_RE.fullmatch(args.agent_id):
        print("Invalid agent id.", file=sys.stderr)
        return 2
    if args.agent_id in FORBIDDEN_AGENT_IDS:
        print("Refusing: that agent id belongs to Hoodoo Base or a legacy credential.", file=sys.stderr)
        return 2
    unknown = [c for c in args.channels if c not in CHANNELS]
    if unknown:
        print("Unknown channel: " + ",".join(unknown), file=sys.stderr)
        return 2
    if {"heartbeat", "status"} & set(args.channels) and not args.allow_status_takeover:
        print("Refusing heartbeat/status without --allow-status-takeover (dashboard is not per-agent yet).", file=sys.stderr)
        return 2
    args.interval = max(args.interval, max(MIN_INTERVAL[c] for c in args.channels) if args.channels else 1)

    token = load_token()
    if args.live and token is None:
        print("Live mode needs FORGE_AGENT_TOKEN or FORGE_AGENT_TOKEN_FILE. Staying idle. Nothing was sent.", file=sys.stderr)
        return 2
    if not args.live:
        mode = "credential found but unused" if token else "no credential"
        print(f"[dry-run] mode: {mode}. Nothing is sent. Use --live to post.", file=sys.stderr)

    seq = Sequence()
    started = time.monotonic()
    last: dict = {}
    while True:
        if not run_once(args, token, seq, started, last):
            return 1
        if not args.loop:
            return 0
        time.sleep(args.interval)


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv[1:]))
    except KeyboardInterrupt:
        sys.exit(130)
