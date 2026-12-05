"""Host runner for one Cursor CLI assignment.

It does not call a model while Forge Command is stopped. It never buys usage,
never retries, and never starts a second assignment.
"""

from __future__ import annotations

import json
import subprocess
import time
from pathlib import Path

ROOT = Path("/home/ubuntu/hoodoo-mfg-store/forge-command")
SESSION = ROOT / "session.json"
LIMITS = Path("/home/ubuntu/hoodoo-secrets/forge-command/cursor-cli.json")
LAUNCH = ROOT / "cursor-launch"
DONE = ROOT / "cursor-launch-done"
RUNS = ROOT / "cursor-runs"
LOG = ROOT / "cursor-runner.log"
GROK = "/home/forge-cursor/.local/bin/grok"
HISTORICAL = {"fc-auto-002", "fc-live-003"}


def log(message: str) -> None:
    LOG.parent.mkdir(parents=True, exist_ok=True)
    with LOG.open("a", encoding="utf-8") as handle:
        handle.write(message.rstrip() + "\n")


def session_running() -> bool:
    try:
        data = json.loads(SESSION.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return False
    return data.get("display_status") == "running" and data.get("mode") == "running"


def limits_allow() -> bool:
    try:
        data = json.loads(LIMITS.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return False
    return (
        data.get("enabled") is True
        and data.get("model") == "composer-2.5"
        and data.get("auto_purchase") is False
        and int(data.get("max_retries") or 0) == 0
        and int(data.get("timeout_s") or 0) <= 900
        and int(data.get("max_active") or 1) <= 1
    )


def active_cli() -> bool:
    result = subprocess.run(["pgrep", "-u", "forge-cursor", "-x", "grok"], capture_output=True, text=True)
    return result.returncode == 0


def start_one(path: Path) -> None:
    request = json.loads(path.read_text(encoding="utf-8"))
    assignment_id = str(request.get("id") or "")
    if assignment_id in HISTORICAL or "fc-auto-002" in set(request.get("historical_ids") or []):
        log(f"skip historical {assignment_id}")
        path.unlink(missing_ok=True)
        return
    if not session_running() or not limits_allow() or active_cli():
        log(f"hold {assignment_id}")
        return
    if request.get("model") != "composer-2.5":
        log(f"refuse model {assignment_id}")
        return
    env = {
        "HOME": "/home/forge-cursor",
        "USER": "forge-cursor",
        "LOGNAME": "forge-cursor",
        "PATH": "/home/forge-cursor/.local/bin:/usr/bin:/bin",
        "LANG": "C.UTF-8",
    }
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
        "timeout",
        "-k",
        "20",
        "900",
        GROK,
        "--no-subagents",
        "--no-memory",
        "-p",
        str(request.get("prompt") or ""),
        "--model",
        "composer-2.5",
        "--output-format",
        "json",
        "--permission-mode",
        "dontAsk",
        "--sandbox",
        "strict",
        "--cwd",
        "/home/ubuntu/projects/hoodoo-p17",
    ]
    RUNS.mkdir(parents=True, exist_ok=True)
    stdout_path = RUNS / f"{assignment_id}.out"
    stderr_path = RUNS / f"{assignment_id}.err"
    with stdout_path.open("w", encoding="utf-8") as stdout, stderr_path.open("w", encoding="utf-8") as stderr:
        process = subprocess.Popen(
            command,
            env=env,
            cwd="/home/ubuntu/projects/hoodoo-p17",
            stdout=stdout,
            stderr=stderr,
        )
        try:
            exit_code = process.wait(timeout=3)
        except subprocess.TimeoutExpired:
            exit_code = None
    error = ""
    if stderr_path.exists():
        error = stderr_path.read_text(encoding="utf-8", errors="replace")[-500:]
    initialized = exit_code is None and "Refusing to start" not in error
    record = {
        "id": assignment_id,
        "pid": process.pid,
        "model": "composer-2.5",
        "started_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "process_launched": True,
        "agent_initialized": initialized,
        "phase": "initialized" if initialized else "startup_failed",
        "exit_code": exit_code,
        "error": error.strip(),
    }
    (RUNS / f"{assignment_id}.json").write_text(json.dumps(record), encoding="utf-8")
    DONE.mkdir(parents=True, exist_ok=True)
    path.replace(DONE / path.name)
    log(f"{record['phase']} {assignment_id} pid={process.pid}")


def main() -> None:
    LAUNCH.mkdir(parents=True, exist_ok=True)
    announced = False
    while True:
        running = session_running()
        if not running:
            if not announced:
                log("idle; development is stopped")
                announced = True
            time.sleep(5)
            continue
        announced = False
        if not limits_allow() or active_cli():
            time.sleep(5)
            continue
        requests = sorted(LAUNCH.glob("*.json"))
        if requests:
            start_one(requests[0])
        time.sleep(5)


if __name__ == "__main__":
    main()
