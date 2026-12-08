"""Host runner for one Cursor CLI assignment.

It does not call a model while Forge Command is stopped. It watches a process
until that process exits, and it never retries an assignment.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import threading
import time
from pathlib import Path

ROOT = Path("/home/ubuntu/hoodoo-mfg-store/forge-command")
SESSION = ROOT / "session.json"
LIMITS = Path("/home/ubuntu/hoodoo-secrets/forge-command/cursor-cli.json")
LAUNCH = ROOT / "cursor-launch"
DONE = ROOT / "cursor-launch-done"
RUNS = ROOT / "cursor-runs"
LOG = ROOT / "cursor-runner.log"
ACTIVITY = ROOT / "cursor-activity.json"
GROK = "/home/forge-cursor/.local/bin/grok"
BACKEND = Path(__file__).resolve().parents[2] / "backend"
sys.path.insert(0, str(BACKEND))

from app.forge.cursor_execution import (  # noqa: E402
    forge_command_host_status,
    HISTORICAL_IDS,
    PROFILES,
    TERMINAL_STAGES,
    classify_exit,
    collect_readonly_facts,
    command_argv,
    deterministic_report,
    format_scratch_report,
    may_launch,
    observe_acceptance,
    observe_scratch_dev,
    run_scratch_tests,
    workspace_manifest,
    operation_category,
    profile_decision,
    profile_for_operation,
    security_prompt,
)

PROCESSES: dict[str, subprocess.Popen] = {}

# Read-only mirror of the private GitHub command repository. The bridge reads the mirror and the index;
# nothing here writes to GitHub. The deploy key is read-only and valid for this one repository.
GITHUB_REPO = "git@github.com:extremeshannon/hoodoo-forge-command.git"
GITHUB_KEY = Path("/home/ubuntu/hoodoo-secrets/forge-command/github-inbox-deploy-key")
MIRROR = ROOT / "github-inbox"
INDEX = ROOT / "github-inbox-index.json"
GITHUB_INTERVAL_S = 30


def log(message: str) -> None:
    LOG.parent.mkdir(parents=True, exist_ok=True)
    with LOG.open("a", encoding="utf-8") as handle:
        handle.write(message.rstrip() + "\n")


def read_json(path: Path) -> dict:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return data if isinstance(data, dict) else {}


def write_json(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    temporary.replace(path)


def session_running() -> bool:
    data = read_json(SESSION)
    return data.get("display_status") == "running" and data.get("mode") == "running"


def limits_data() -> dict:
    return read_json(LIMITS)


def limits_ok(data: dict) -> bool:
    return (
        data.get("enabled") is True
        and data.get("model") == "composer-2.5"
        and data.get("auto_purchase") is False
        and int(data.get("max_retries") or 0) == 0
        and int(data.get("timeout_s") or 900) <= 900
        and int(data.get("max_active") or 1) <= 1
    )


def historical_ids(data: dict) -> set[str]:
    return set(HISTORICAL_IDS) | {str(item) for item in data.get("historical_ids") or []}


def pid_alive(pid: int) -> bool:
    if pid <= 0:
        return False
    result = subprocess.run(["ps", "-p", str(pid)], capture_output=True)
    return result.returncode == 0


def write_activity(record: dict) -> None:
    existing = read_json(ACTIVITY)
    current_id = str(existing.get("assignment_id") or "")
    current_started = str(existing.get("started_at") or "")
    new_started = str(record.get("started_at") or "")
    if current_id and current_id != str(record.get("id") or "") and current_started and new_started and new_started < current_started:
        return
    started = record.get("started_epoch") or time.time()
    elapsed = int(time.time() - float(started))
    write_json(
        ACTIVITY,
        {
            "assignment_id": record.get("id"),
            "stage": record.get("stage"),
            "started_at": record.get("started_at"),
            "elapsed_s": record.get("duration_s") if record.get("stage") in TERMINAL_STAGES else elapsed,
            "last_activity": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "result": record.get("result_text") if record.get("stage") == "completed" else None,
            "failure_reason": record.get("failure_reason") or None,
            "pid": record.get("pid"),
            "running": record.get("stage") in {"launching", "initialized", "running"},
            "session_id": record.get("session_id") or None,
            "exit_code": record.get("exit_code"),
            "category": record.get("category"),
        },
    )


def finalize(record: dict, exit_code: int | None) -> dict:
    assignment_id = str(record.get("id") or "")
    stdout = (RUNS / f"{assignment_id}.out").read_text(encoding="utf-8", errors="replace") if (RUNS / f"{assignment_id}.out").exists() else ""
    stderr = (RUNS / f"{assignment_id}.err").read_text(encoding="utf-8", errors="replace") if (RUNS / f"{assignment_id}.err").exists() else ""
    outcome = classify_exit(exit_code, stdout, stderr)
    started = float(record.get("started_epoch") or time.time())
    record.update(outcome)
    record["duration_s"] = outcome.get("duration_ms") and round(int(outcome["duration_ms"]) / 1000, 3) or round(time.time() - started, 3)
    if record.get("category") == "development" and record.get("profile") == "scratch_dev":
        observation = observe_scratch_dev(
            str(record.get("cwd") or ""),
            assignment_id,
            record.get("baseline") if isinstance(record.get("baseline"), dict) else None,
        )
        record["observation"] = observation
        record["deliverables"] = observation["deliverables"]
        if record.get("stage") == "completed" and not observation["ok"]:
            record["stage"] = "failed"
            reason = "scope_violation" if (observation["out_of_scope_files"] or observation["changed_tracked_files"] or observation["removed_tracked_files"]) else "no_deliverable_created"
            record["failure_reason"] = reason
            record["result_text"] = f"{reason}: " + str(record.get("result_text") or "")[:1500]
    if record.get("category") == "acceptance":
        record["observation"] = observe_acceptance(
            str(record.get("cwd") or ""),
            str(record.get("result_text") or ""),
            record.get("baseline") if isinstance(record.get("baseline"), dict) else None,
        )
        record["checksums"] = record["observation"]["checksums"]
    record["running"] = False
    record["result_published"] = False
    write_json(RUNS / f"{assignment_id}.json", record)
    write_activity(record)
    log(f"{record['stage']} {assignment_id} exit={exit_code}")
    return record


def tracked_exit_code(assignment_id: str, record: dict) -> int | None:
    """Return the process exit code when this runner still holds the process."""
    process = PROCESSES.get(assignment_id)
    if process is None:
        stored = record.get("exit_code")
        return stored if isinstance(stored, int) else None
    code = process.poll()
    if code is None:
        return None
    PROCESSES.pop(assignment_id, None)
    return int(code)


def reconcile() -> bool:
    """Update records for processes that already exited. Never starts a new one."""
    active = False
    if not RUNS.is_dir():
        return False
    for path in RUNS.glob("*.json"):
        record = read_json(path)
        stage = str(record.get("stage") or record.get("phase") or "")
        if stage in TERMINAL_STAGES or stage == "result_published":
            continue
        assignment_id = str(record.get("id") or path.stem)
        process = PROCESSES.get(assignment_id)
        if process is not None and process.poll() is None:
            record["stage"] = "running" if stage in {"initialized", "running", "launching"} else stage or "running"
            record["running"] = True
            write_json(path, record)
            write_activity(record)
            active = True
            continue
        pid = int(record.get("pid") or 0)
        if process is None and pid and pid_alive(pid):
            record["stage"] = "running" if stage in {"initialized", "running", "launching"} else stage or "running"
            record["running"] = True
            write_json(path, record)
            write_activity(record)
            active = True
            continue
        if process is not None or pid or stage in {"launching", "initialized", "running"}:
            finalize(record, tracked_exit_code(assignment_id, record))
    newest = None
    for path in RUNS.glob("*.json"):
        record = read_json(path)
        if newest is None or str(record.get("started_at") or "") > str(newest.get("started_at") or ""):
            newest = record
    if newest:
        write_activity(newest)
    return active


def start_one(path: Path) -> None:
    request = read_json(path)
    assignment_id = str(request.get("id") or "")
    limits = limits_data()
    recorded = (RUNS / f"{assignment_id}.json").exists()
    allowed, reason = may_launch(
        session_running=session_running(),
        limits_ok=limits_ok(limits),
        assignment_id=assignment_id,
        historical_ids=historical_ids(limits),
        already_recorded=recorded,
        active_running=reconcile(),
    )
    if not allowed:
        log(f"hold {assignment_id} {reason}")
        if reason == "historical_evidence":
            path.unlink(missing_ok=True)
        return
    operation = str(request.get("operation") or "read_only")
    category = operation_category(operation)
    if category == "deterministic":
        workspace = str(request.get("workspace") or "/home/ubuntu/projects/hoodoo-dev")
        scratch = run_scratch_tests(workspace) if operation == "scratch_test" else None
        report = format_scratch_report(scratch) if scratch else deterministic_report(operation, workspace, read_json(SESSION))
        exit_code = int(scratch["exit_code"]) if scratch else 0
        started = time.time()
        record = {
            "id": assignment_id,
            "model": None,
            "category": "deterministic",
            "operation": operation,
            "stage": "completed" if exit_code == 0 else "failed",
            "cwd": workspace,
            "result_text": report,
            "failure_reason": "" if exit_code == 0 else report,
            "exit_code": exit_code,
            "stdout": None if scratch is None else scratch["stdout"],
            "stderr": None if scratch is None else scratch["stderr"],
            "duration_s": None if scratch is None else scratch["duration_s"],
            "counts": None if scratch is None else scratch["counts"],
            "checksums": None if scratch is None else scratch["checksums"],
            "unexecuted_scratch_files": None if scratch is None else scratch.get("unexecuted_scratch_files"),
            "running": False,
            "result_published": False,
            "usage": None,
            "started_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(started)),
            "started_epoch": started,
        }
        write_json(RUNS / f"{assignment_id}.json", record)
        write_activity(record)
        DONE.mkdir(parents=True, exist_ok=True)
        path.replace(DONE / path.name)
        log(f"completed {assignment_id} deterministic exit={exit_code}")
        return
    profile = str(request.get("profile") or profile_for_operation(operation))
    approved, profile_reason = profile_decision(profile, deployment_approved=bool(limits.get("owner_approved_deployment")))
    if not approved:
        record = {
            "id": assignment_id,
            "stage": "failed",
            "failure_reason": profile_reason,
            "result_text": profile_reason,
            "exit_code": 1,
            "running": False,
            "result_published": False,
            "started_epoch": time.time(),
        }
        write_json(RUNS / f"{assignment_id}.json", record)
        write_activity(record)
        DONE.mkdir(parents=True, exist_ok=True)
        path.replace(DONE / path.name)
        log(f"failed {assignment_id} {profile_reason}")
        return
    workspace = str(request.get("workspace") or "/home/ubuntu/projects/hoodoo-dev")
    facts = collect_readonly_facts(workspace)
    allowed_ops = list(request.get("allowed_operations") or [])
    if "read_dropbox_forge_command" in allowed_ops:
        facts.update(forge_command_host_status(ROOT / "session.json"))
    max_turns = int(request.get("max_turns") or 6)
    prompt = security_prompt(
        assignment_id,
        str(request.get("prompt") or request.get("text") or ""),
        facts,
        workspace=workspace,
        profile=profile,
        max_turns=max_turns,
    )
    grok_argv = command_argv(GROK, prompt, profile=profile, workspace=workspace, max_turns=max_turns)
    command = [
        "sudo",
        "-u",
        "forge-cursor",
        "-H",
        "env",
        "-i",
        "HOME=/home/forge-cursor",
        "USER=forge-cursor",
        "LOGNAME=forge-cursor",
        "PATH=/home/forge-cursor/.local/bin:/usr/bin:/bin",
        "LANG=C.UTF-8",
        "GIT_CONFIG_COUNT=1",
        "GIT_CONFIG_KEY_0=safe.directory",
        "GIT_CONFIG_VALUE_0=/home/ubuntu/projects/hoodoo-dev",
        "timeout",
        "-k",
        "20",
        str(min(int(limits.get("timeout_s") or 900), 900)),
        *grok_argv,
    ]
    RUNS.mkdir(parents=True, exist_ok=True)
    stdout_path = RUNS / f"{assignment_id}.out"
    stderr_path = RUNS / f"{assignment_id}.err"
    started = time.time()
    with stdout_path.open("w", encoding="utf-8") as stdout, stderr_path.open("w", encoding="utf-8") as stderr:
        process = subprocess.Popen(command, cwd=workspace, stdout=stdout, stderr=stderr, start_new_session=True)
    PROCESSES[assignment_id] = process
    rules = PROFILES[profile]
    turns = grok_argv[grok_argv.index("--max-turns") + 1]
    tools = grok_argv[grok_argv.index("--tools") + 1] if "--tools" in grok_argv else None
    disallowed = grok_argv[grok_argv.index("--disallowed-tools") + 1]
    record = {
        "id": assignment_id,
        "pid": process.pid,
        "model": "composer-2.5",
        "profile": profile,
        "category": category,
        "cwd": workspace,
        "sandbox": "strict",
        "permission_mode": "dontAsk",
        "allow": list(rules["allow"]),
        "deny": list(rules["deny"]),
        "max_turns": turns,
        "profile_key": request.get("profile_key"),
        "attempt_id": request.get("attempt_id"),
        "allowed_operations": allowed_ops,
        "tools": tools,
        "disallowed_tools": disallowed,
        "readonly_facts": facts,
        "stage": "launching",
        "started_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(started)),
        "started_epoch": started,
        "running": True,
        "result_published": False,
        "exit_code": None,
        "baseline": workspace_manifest(workspace) if category in {"acceptance", "development"} else None,
    }
    write_json(RUNS / f"{assignment_id}.json", record)
    write_activity(record)
    DONE.mkdir(parents=True, exist_ok=True)
    path.replace(DONE / path.name)
    log(f"launching {assignment_id} pid={process.pid} profile={profile}")


def _git(*args: str, timeout: int = 40, env: dict | None = None) -> str:
    done = subprocess.run(["git", *args], capture_output=True, text=True, timeout=timeout, env=env, check=True)
    return done.stdout.strip()


def sync_github_inbox() -> dict:
    """Fetch main and index inbox/*.json with the last commit that touched each file."""
    stamp = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    if not GITHUB_KEY.is_file():
        return {"schema": "forge.command.github-inbox.v1", "fetched_at": stamp, "error": "deploy key not installed", "files": {}}
    env = {
        **os.environ,
        "GIT_TERMINAL_PROMPT": "0",
        "GIT_SSH_COMMAND": f"ssh -i {GITHUB_KEY} -o IdentitiesOnly=yes -o BatchMode=yes -o StrictHostKeyChecking=yes -o UserKnownHostsFile=/home/ubuntu/.ssh/known_hosts",
    }
    try:
        if not (MIRROR / ".git").is_dir():
            subprocess.run(["git", "clone", "--quiet", "--branch", "main", GITHUB_REPO, str(MIRROR)], capture_output=True, timeout=90, env=env, check=True)
        _git("-C", str(MIRROR), "fetch", "--quiet", "origin", "main", env=env)
        _git("-C", str(MIRROR), "reset", "--quiet", "--hard", "origin/main")
        head = _git("-C", str(MIRROR), "rev-parse", "HEAD")
        files = {}
        for path in sorted((MIRROR / "inbox").glob("*.json")):
            if path.is_symlink() or not path.is_file() or path.stat().st_size > 65_536:
                continue
            rel = f"inbox/{path.name}"
            commit, author, email, when = _git("-C", str(MIRROR), "log", "-1", "--format=%H%x09%an%x09%ae%x09%cI", "--", rel).split("\t")
            files[path.name] = {
                "path": rel,
                "commit": commit,
                "author": author,
                "author_email": email,
                "committed_at": when,
                "blob": _git("-C", str(MIRROR), "rev-parse", f"HEAD:{rel}"),
                "size": path.stat().st_size,
            }
        return {"schema": "forge.command.github-inbox.v1", "repo": "extremeshannon/hoodoo-forge-command", "branch": "main", "head": head, "fetched_at": stamp, "error": None, "files": files}
    except (subprocess.SubprocessError, OSError, ValueError) as exc:
        return {"schema": "forge.command.github-inbox.v1", "fetched_at": stamp, "error": type(exc).__name__, "files": {}}


def github_loop() -> None:
    while True:
        write_json(INDEX, sync_github_inbox())
        time.sleep(GITHUB_INTERVAL_S)


def main() -> None:
    LAUNCH.mkdir(parents=True, exist_ok=True)
    threading.Thread(target=github_loop, daemon=True).start()
    argv = command_argv(GROK, "prompt", profile="acceptance")
    log(
        "acceptance profile "
        f"max-turns={argv[argv.index('--max-turns') + 1]} "
        f"tools={argv[argv.index('--tools') + 1]} "
        f"disallowed={argv[argv.index('--disallowed-tools') + 1]} "
        f"sandbox={argv[argv.index('--sandbox') + 1]} "
        f"no-subagents={'--no-subagents' in argv}"
    )
    announced = False
    while True:
        active = reconcile()
        write_json(
            ROOT / "cursor-heartbeat.json",
            {
                "id": "cursor",
                "at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                "state": "working" if active else "idle",
            },
        )
        running = session_running()
        if not running:
            if not announced:
                log("idle; development is stopped")
                announced = True
            time.sleep(2)
            continue
        announced = False
        requests = sorted(LAUNCH.glob("*.json"))
        if requests:
            start_one(requests[0])
        time.sleep(2)


if __name__ == "__main__":
    main()
