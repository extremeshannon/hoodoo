"""Simulated Cursor CLI processes. These tests do not call a model."""

import json
import subprocess
from pathlib import Path

from app.forge.cursor_execution import (
    WORKSPACE,
    classify_exit,
    collect_readonly_facts,
    command_argv,
    may_launch,
    profile_decision,
    publish_attempt,
    security_prompt,
    shell_permission_decision,
)


def run_fake(path: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run([str(path), *args], capture_output=True, text=True, timeout=5)


def test_read_only_profile_allows_git_head_and_refuses_bypass():
    argv = command_argv("grok", "read the commit", profile="read_only")
    assert "--permission-mode" in argv and "dontAsk" in argv
    assert "--sandbox" in argv and "strict" in argv
    assert argv[argv.index("--cwd") + 1] == WORKSPACE
    assert "--max-turns" in argv and "2" in argv
    assert "Execute" in argv[argv.index("--disallowed-tools") + 1]
    assert "Bash(git rev-parse HEAD)" in argv
    assert "--always-approve" not in argv
    assert "bypassPermissions" not in argv
    assert "Bash(sudo *)" in argv
    assert "git *" not in argv
    refused, reason = profile_decision("deployment", deployment_approved=False)
    assert refused is False and reason == "deployment_not_approved"
    unknown, why = profile_decision("shell", deployment_approved=False)
    assert unknown is False and why == "unsupported_permission_profile"


def test_simulated_success_failure_permission_exit_cancel_and_timeout(tmp_path: Path):
    success = tmp_path / "success.sh"
    success.write_text(
        '#!/bin/sh\nprintf \'%s\' \'{"result":"FORGE-OK","stopReason":"end_turn","is_error":false,"sessionId":"sim-1","duration_ms":1200,"usage":{"input_tokens":10}}\'\n',
        encoding="utf-8",
    )
    success.chmod(0o755)
    done = run_fake(success)
    outcome = classify_exit(done.returncode, done.stdout, done.stderr)
    assert outcome["stage"] == "completed"
    assert outcome["result_text"] == "FORGE-OK"
    assert outcome["usage"]["input_tokens"] == 10

    startup = tmp_path / "startup.sh"
    startup.write_text('#!/bin/sh\necho "bwrap exec failed: Refusing to start" >&2; exit 1\n', encoding="utf-8")
    startup.chmod(0o755)
    failed = run_fake(startup)
    assert classify_exit(failed.returncode, failed.stdout, failed.stderr)["stage"] == "failed"
    assert classify_exit(failed.returncode, failed.stdout, failed.stderr)["stop_reason"] == "startup_failed"

    denied = tmp_path / "denied.sh"
    denied.write_text(
        '#!/bin/sh\necho "permission required: git rev-parse HEAD was not run, as a headless run cannot ask for approval" >&2; exit 1\n',
        encoding="utf-8",
    )
    denied.chmod(0o755)
    denial = run_fake(denied)
    denial_outcome = classify_exit(denial.returncode, denial.stdout, denial.stderr)
    assert denial_outcome["stage"] == "failed"
    assert denial_outcome["stop_reason"] == "permission_denied"
    assert denial_outcome["exit_code"] == 1
    assert "cannot ask for approval" in denial_outcome["failure_reason"]

    nonzero = tmp_path / "nonzero.sh"
    nonzero.write_text("#!/bin/sh\necho broke >&2; exit 2\n", encoding="utf-8")
    nonzero.chmod(0o755)
    broken = run_fake(nonzero)
    assert classify_exit(broken.returncode, broken.stdout, broken.stderr)["stop_reason"] == "exit_2"

    cancelled = classify_exit(0, json.dumps({"stopReason": "cancelled", "is_error": True, "result": ""}), "")
    assert cancelled["stage"] == "cancelled"
    assert classify_exit(124, "", "timed out")["stage"] == "timed_out"


def test_stop_duplicate_and_publish_recovery():
    stopped, why = may_launch(
        session_running=False,
        limits_ok=True,
        assignment_id="fc-new-001",
        historical_ids={"fc-live-004"},
        already_recorded=False,
        active_running=False,
    )
    assert stopped is False and why == "development_not_running"
    historical, reason = may_launch(
        session_running=True,
        limits_ok=True,
        assignment_id="fc-live-004",
        historical_ids={"fc-live-004"},
        already_recorded=False,
        active_running=False,
    )
    assert historical is False and reason == "historical_evidence"
    duplicate, duplicate_reason = may_launch(
        session_running=True,
        limits_ok=True,
        assignment_id="fc-new-001",
        historical_ids=set(),
        already_recorded=True,
        active_running=False,
    )
    assert duplicate is False and duplicate_reason == "duplicate_execution"
    first_ok, executed = publish_attempt(False, False)
    assert first_ok is False and executed is False
    recovered, executed_again = publish_attempt(False, True)
    assert recovered is True and executed_again is False
    again, executed_third = publish_attempt(True, True)
    assert again is True and executed_third is False
    preserved, preserved_reason = may_launch(
        session_running=True,
        limits_ok=True,
        assignment_id="fc-live-005",
        historical_ids={"fc-live-005"},
        already_recorded=False,
        active_running=False,
    )
    assert preserved is False and preserved_reason == "historical_evidence"


def test_shell_forms_and_readonly_facts(tmp_path: Path):
    allowed, reason = shell_permission_decision("git rev-parse HEAD")
    assert allowed is True and reason == "approved_command"
    assert shell_permission_decision("git diff --stat")[0] is True
    denied_directory, directory_reason = shell_permission_decision(
        "git -C /home/ubuntu/projects/hoodoo-p17 rev-parse HEAD 2>&1"
    )
    assert denied_directory is False and directory_reason == "redirection"
    assert shell_permission_decision("git -C /home/ubuntu/projects/hoodoo-p17 rev-parse HEAD")[1] == "git_directory_argument"
    assert shell_permission_decision("cd /home/ubuntu/projects/hoodoo-p17 && git rev-parse HEAD")[1] == "compound_command"
    assert shell_permission_decision("git rev-parse HEAD 2>/dev/null || find .git")[1] == "compound_command"
    assert shell_permission_decision("git push origin main")[1] == "denied_git_push"
    assert shell_permission_decision("sudo git rev-parse HEAD")[1] == "denied_sudo"
    assert shell_permission_decision("git status")[1] == "not_approved_command"
    prompt = security_prompt("fc-next", "Report the head.", {"head": "abc123", "gitlink": "gitdir: outside"})
    assert "git rev-parse HEAD" in prompt
    assert "git -C" in prompt
    assert "abc123" in prompt
    empty = tmp_path / "empty"
    empty.mkdir()
    missing = collect_readonly_facts(str(empty))
    assert missing["gitlink"] == "absent"
    assert missing["head"].startswith("unavailable:")
    linked = tmp_path / "linked"
    linked.mkdir()
    (linked / ".git").write_text("gitdir: /outside/the/sandbox\n", encoding="utf-8")
    facts = collect_readonly_facts(str(linked))
    assert facts["gitlink"] == "gitdir: /outside/the/sandbox"
    assert facts["head"].startswith("unavailable:")
