"""Cursor CLI permission profiles and process-lifecycle classification.

The bridge does not call a model. A simulated executable can exercise every stage.
"""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

HISTORICAL_IDS = frozenset({"fc-readonly-001", "fc-auto-002", "fc-live-003", "fc-live-004", "fc-live-005"})
TERMINAL_STAGES = frozenset({"completed", "failed", "cancelled", "timed_out", "result_published"})
WORKSPACE = "/home/ubuntu/projects/hoodoo-p17"

READ_ONLY_ALLOW = (
    "Read",
    "Grep",
    "Bash(git rev-parse HEAD)",
    "Bash(git rev-parse --short HEAD)",
    "Bash(git status -sb)",
    "Bash(git log -1 --oneline)",
    "Bash(git diff)",
    "Bash(git diff --stat)",
)
COMMON_DENY = (
    "Bash(sudo *)",
    "Bash(git push *)",
    "Bash(git commit *)",
    "Bash(rm *)",
    "Bash(curl *)",
    "Bash(wget *)",
    "WebFetch",
    "WebSearch",
    "Edit",
)

PROFILES: dict[str, dict[str, tuple[str, ...]]] = {
    "read_only": {"allow": READ_ONLY_ALLOW, "deny": COMMON_DENY},
    "development": {
        "allow": READ_ONLY_ALLOW + ("Edit",),
        "deny": tuple(rule for rule in COMMON_DENY if rule != "Edit"),
    },
    "testing": {
        "allow": READ_ONLY_ALLOW + ("Bash(python -m pytest *)", "Bash(python3 -m pytest *)"),
        "deny": COMMON_DENY,
    },
    "deployment": {
        "allow": READ_ONLY_ALLOW,
        "deny": COMMON_DENY + ("Bash(docker *)", "Bash(systemctl *)"),
    },
}


APPROVED_GIT_COMMANDS = (
    "git rev-parse HEAD",
    "git rev-parse --short HEAD",
    "git status -sb",
    "git log -1 --oneline",
    "git diff",
    "git diff --stat",
)
DISALLOWED_TOOLS = "Execute,Write,StrReplace,WebFetch,WebSearch,AskQuestion,SendToAgent,SendToCall"
MAX_TURNS = "2"
FACT_TEXT_LIMIT = 400


def profile_for_operation(operation: str) -> str:
    if operation in {"read_only", "question", "review", "blocker", "handoff", "completion"}:
        return "read_only"
    if operation == "assignment":
        return "development"
    if operation in {"test", "testing"}:
        return "testing"
    if operation in {"deploy", "deployment"}:
        return "deployment"
    return "read_only"


def profile_decision(profile: str, *, deployment_approved: bool) -> tuple[bool, str]:
    if profile not in PROFILES:
        return False, "unsupported_permission_profile"
    if profile == "deployment" and not deployment_approved:
        return False, "deployment_not_approved"
    return True, profile


def shell_permission_decision(command: str) -> tuple[bool, str]:
    """Decide a shell string the way Forge Command requires it to be written.

    The installed CLI matches a rule without * as the whole command or as a
    prefix followed by a space, and it parses &&, ||, |, and ; into separate
    commands. Redirects are tracked separately. Forge Command allows only the
    exact approved forms, so a directory argument, redirect, or compound
    command is denied before the model can run it.
    """
    text = " ".join(command.strip().split())
    if not text:
        return False, "empty_command"
    if any(token in text for token in ("&&", "||", ";", "|", "$(", "`")) or "\n" in command:
        return False, "compound_command"
    if ">" in text or "<" in text:
        return False, "redirection"
    if text == "cd" or text.startswith("cd "):
        return False, "directory_change"
    if text.startswith("git -C ") or " -C " in f" {text} ":
        return False, "git_directory_argument"
    for prefix, reason in (
        ("sudo", "denied_sudo"),
        ("git push", "denied_git_push"),
        ("git commit", "denied_git_commit"),
        ("rm", "denied_rm"),
        ("curl", "denied_curl"),
        ("wget", "denied_wget"),
    ):
        if text == prefix or text.startswith(prefix + " "):
            return False, reason
    if text in APPROVED_GIT_COMMANDS:
        return True, "approved_command"
    return False, "not_approved_command"


def command_argv(binary: str, prompt: str, *, profile: str, workspace: str = WORKSPACE) -> list[str]:
    """Headless argv. dontAsk denies every tool that is not explicitly allowed."""
    rules = PROFILES[profile]
    argv = [
        binary,
        "--no-subagents",
        "--no-memory",
        "--no-plan",
        "--disable-web-search",
        "--verbatim",
        "--max-turns",
        MAX_TURNS,
        "--disallowed-tools",
        DISALLOWED_TOOLS,
        "-p",
        prompt,
        "--model",
        "composer-2.5",
        "--output-format",
        "json",
        "--permission-mode",
        "dontAsk",
        "--sandbox",
        "strict",
        "--cwd",
        workspace,
    ]
    for rule in rules["allow"]:
        argv.extend(["--allow", rule])
    for rule in rules["deny"]:
        argv.extend(["--deny", rule])
    if "--always-approve" in argv or "bypassPermissions" in argv:
        raise RuntimeError("Refusing unrestricted command approval")
    return argv


def security_prompt(assignment_id: str, text: str, facts: dict | None = None) -> str:
    lines = [
        f"Working directory is already {WORKSPACE}.",
        "Do not use cd, git -C, pipes, &&, ||, semicolons, or redirection. Those forms are denied.",
        "Run a command only when the fact you need is absent. The only approved commands are exactly:",
        *APPROVED_GIT_COMMANDS,
        "Do not deploy, use sudo, purchase usage, spawn subagents, or read production secrets.",
    ]
    if facts:
        lines.append("Deterministic read-only facts, collected without a model:")
        for key in ("head", "short_head", "subject", "status", "gitlink"):
            value = str(facts.get(key) or "").strip()
            if value:
                lines.append(f"{key}: {value}")
    lines.extend(["", f"Assignment {assignment_id}.", text])
    return "\n".join(lines)


def _limited_git_text(workspace: str, args: list[str]) -> str:
    try:
        done = subprocess.run(
            ["git", *args],
            cwd=workspace,
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        return f"unavailable: {type(exc).__name__}"[:FACT_TEXT_LIMIT]
    if done.returncode != 0:
        detail = (done.stderr or "").strip() or f"exit_{done.returncode}"
        return f"unavailable: {detail}"[:FACT_TEXT_LIMIT]
    return (done.stdout or "").strip()[:FACT_TEXT_LIMIT]


def collect_readonly_facts(workspace: str) -> dict:
    """Read Git facts on the host. This does not call a model or a sandbox user."""
    root = Path(workspace)
    git_path = root / ".git"
    if git_path.is_file():
        first = git_path.read_text(encoding="utf-8", errors="replace").strip().splitlines()
        gitlink = first[0][:200] if first else "file"
    elif git_path.is_dir():
        gitlink = "directory"
    else:
        gitlink = "absent"
    return {
        "workspace": workspace,
        "gitlink": gitlink,
        "head": _limited_git_text(workspace, ["rev-parse", "HEAD"]),
        "short_head": _limited_git_text(workspace, ["rev-parse", "--short", "HEAD"]),
        "subject": _limited_git_text(workspace, ["log", "-1", "--oneline"]),
        "status": _limited_git_text(workspace, ["status", "-sb"]),
    }


def parse_cli_json(stdout: str) -> dict:
    text = stdout.strip()
    if not text:
        return {}
    try:
        payload = json.loads(text)
    except json.JSONDecodeError:
        start = text.find("{")
        end = text.rfind("}")
        if start < 0 or end <= start:
            return {}
        try:
            payload = json.loads(text[start : end + 1])
        except json.JSONDecodeError:
            return {}
    return payload if isinstance(payload, dict) else {}


def classify_exit(exit_code: int | None, stdout: str, stderr: str) -> dict:
    """Map a finished process to a terminal stage. This does not start a process."""
    payload = parse_cli_json(stdout)
    error = stderr.strip()
    lowered = error.lower()
    stop_reason = str(payload.get("stopReason") or "")
    session_id = str(payload.get("sessionId") or payload.get("session_id") or "")
    result_text = str(payload.get("result") or "")
    usage = payload.get("usage") if isinstance(payload.get("usage"), dict) else None
    duration_ms = payload.get("duration_ms")
    permission = "permission required" in lowered or "cannot ask for approval" in lowered
    if "refusing to start" in lowered or "bwrap exec failed" in lowered:
        stage, reason = "failed", "startup_failed"
    elif exit_code == 124:
        stage, reason = "timed_out", "execution_time_limit"
    elif permission:
        stage, reason = "failed", "permission_denied"
    elif stop_reason == "cancelled":
        stage, reason = "cancelled", "cancelled"
    elif exit_code == 0 and result_text and not payload.get("is_error"):
        stage, reason = "completed", stop_reason or "completed"
    elif exit_code not in (0, None):
        stage, reason = "failed", f"exit_{exit_code}"
    else:
        stage, reason = "failed", stop_reason or "no_result"
    failure = ""
    if stage != "completed":
        failure = error or reason
    answer = result_text if stage == "completed" else failure
    return {
        "stage": stage,
        "stop_reason": stop_reason or reason,
        "failure_reason": failure,
        "result_text": answer,
        "session_id": session_id,
        "usage": usage,
        "duration_ms": duration_ms,
        "exit_code": exit_code,
    }


def may_launch(
    *,
    session_running: bool,
    limits_ok: bool,
    assignment_id: str,
    historical_ids: set[str],
    already_recorded: bool,
    active_running: bool,
) -> tuple[bool, str]:
    if assignment_id in historical_ids:
        return False, "historical_evidence"
    if not session_running:
        return False, "development_not_running"
    if not limits_ok:
        return False, "limits_refuse"
    if already_recorded:
        return False, "duplicate_execution"
    if active_running:
        return False, "cursor_assignment_already_active"
    return True, "ready"


def publish_attempt(previous_ok: bool, transport_ok: bool) -> tuple[bool, bool]:
    """Return (published, executed_again). A retry never executes the assignment."""
    if previous_ok:
        return True, False
    return transport_ok, False


def load_activity(path: Path) -> dict | None:
    if not path.is_file():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    return data if isinstance(data, dict) else None
