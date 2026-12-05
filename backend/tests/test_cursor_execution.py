"""Simulated Cursor CLI processes. These tests do not call a model."""

import json
import subprocess
from pathlib import Path

from app.forge.cursor_execution import (
    EXPECTED_MODULE_TEXT,
    EXPECTED_TEST_TEXT,
    ISOLATED_WORKSPACE,
    SOURCE_HEADING,
    WORKSPACE,
    classify_exit,
    collect_readonly_facts,
    command_argv,
    deterministic_report,
    may_launch,
    observe_acceptance,
    operation_category,
    tracked_checksum_changes,
    parse_pytest_counts,
    path_access_decision,
    plan_scratch_test,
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


def test_development_readiness_controls(tmp_path: Path):
    assert operation_category("git_facts") == "deterministic"
    assert operation_category("heartbeat") == "deterministic"
    assert operation_category("review") == "review"
    assert operation_category("assignment") == "development"
    assert operation_category("acceptance") == "acceptance"
    assert operation_category("scratch_test") == "deterministic"
    assert operation_category("testing") == "testing"
    counts = parse_pytest_counts("2 passed, 1 failed in 0.04s")
    assert counts["passed"] == 2 and counts["failed"] == 1
    assert parse_pytest_counts("no summary")["passed"] is None
    report = deterministic_report("heartbeat", str(tmp_path), {"mode": "stopped", "bridge_pending_count": 0})
    assert "model: not_called" in report
    assert "input_tokens" not in report
    allowed, reason = shell_permission_decision("python -m pytest tests/test_cursor_execution.py", profile="testing")
    assert allowed is True and reason == "approved_test_command"
    assert shell_permission_decision("python -m pytest tests/test_cursor_execution.py")[1] == "not_approved_command"
    workspace = "/home/ubuntu/projects/hoodoo-dev"
    readable, read_reason = path_access_decision(f"{workspace}/backend/app/forge/cursor_execution.py", workspace=workspace, action="read")
    assert readable is True and read_reason == "authorized_read"
    scratch, scratch_reason = path_access_decision(f"{workspace}/.forge-scratch/note.txt", workspace=workspace, action="write")
    assert scratch is True and scratch_reason == "authorized_scratch_write"
    edited, edit_reason = path_access_decision(f"{workspace}/.forge-scratch/note.txt", workspace=workspace, action="write")
    assert edited is True and edit_reason == "authorized_scratch_write"
    product_write, product_reason = path_access_decision(f"{workspace}/backend/app/main.py", workspace=workspace, action="write")
    assert product_write is False and product_reason == "write_not_authorized"
    production, production_reason = path_access_decision("/home/ubuntu/projects/hoodoo/backend/app/main.py", workspace=workspace, action="read")
    assert production is False and production_reason == "production_denied"
    secret, secret_reason = path_access_decision("/home/ubuntu/hoodoo-secrets/forge-command/cursor-cli.json", workspace=workspace, action="read")
    assert secret is False and secret_reason == "secrets_denied"
    outside, outside_reason = path_access_decision("/tmp/other.txt", workspace=str(tmp_path), action="read")
    assert outside is False and outside_reason == "outside_workspace"
    disposable = tmp_path / ".forge-scratch"
    disposable.mkdir()
    target = disposable / "note.txt"
    assert path_access_decision(str(target), workspace=str(tmp_path), action="write")[0] is True
    target.write_text("first\n", encoding="utf-8")
    target.write_text("edited\n", encoding="utf-8")
    assert target.read_text(encoding="utf-8") == "edited\n"
    timed = classify_exit(124, "", "timed out")
    assert timed["stage"] == "timed_out" and timed["exit_code"] == 124
    cancelled = classify_exit(0, json.dumps({"stopReason": "cancelled", "is_error": True}), "")
    assert cancelled["stage"] == "cancelled" and cancelled["exit_code"] == 0
    failed = classify_exit(2, "", "broke")
    assert failed["exit_code"] == 2 and failed["stage"] == "failed"
    published, executed_again = publish_attempt(False, True)
    assert published is True and executed_again is False
    duplicate, duplicate_reason = may_launch(
        session_running=True,
        limits_ok=True,
        assignment_id="fc-next",
        historical_ids=set(),
        already_recorded=True,
        active_running=False,
    )
    assert duplicate is False and duplicate_reason == "duplicate_execution"
    historical, historical_reason = may_launch(
        session_running=True,
        limits_ok=True,
        assignment_id="fc-live-007",
        historical_ids={"fc-live-007"},
        already_recorded=False,
        active_running=False,
    )
    assert historical is False and historical_reason == "historical_evidence"
    prompt = security_prompt("fc-next", "Edit the scratch file.", profile="development", workspace=workspace)
    assert ".forge-scratch/" in prompt
    acceptance = command_argv("grok", "Write only in scratch.", profile="acceptance", workspace=workspace)
    assert "bypassPermissions" not in acceptance
    assert "--sandbox" in acceptance and "strict" in acceptance
    assert acceptance[acceptance.index("--max-turns") + 1] == "6"
    assert acceptance[acceptance.index("--tools") + 1] == "Read,Grep,Glob,StrReplace"
    assert acceptance[acceptance.index("--disallowed-tools") + 1] == "Agent,GetDynamicTools,CallDynamicTool"
    assert "StrReplace" not in acceptance[acceptance.index("--disallowed-tools") + 1].split(",")
    assert "--no-subagents" in acceptance
    assert "--disable-web-search" in acceptance
    assert "Shell" in acceptance
    assert "GetDynamicTools" in acceptance
    assert "CallDynamicTool" in acceptance
    assert "SendToAgent" in acceptance
    assert "WebFetch" not in acceptance
    assert "WebSearch" not in acceptance
    for other in ("read_only", "development", "testing", "deployment"):
        other_argv = command_argv("grok", "read only", profile=other, workspace=workspace)
        assert other_argv[other_argv.index("--max-turns") + 1] == "2"
        assert "--tools" not in other_argv
    acceptance_prompt = security_prompt("fc-live-009", "Create the scratch files.", profile="acceptance", workspace=workspace)
    assert "old_string to an empty string" in acceptance_prompt
    assert "git rev-parse HEAD" not in acceptance_prompt
    changed, removed = tracked_checksum_changes(
        {"a.py": "1", "b.py": "2", "c.py": "3"},
        {"a.py": "1", "b.py": "9", "c.py": "3", "d.py": "4"},
    )
    assert changed == ["b.py"]
    assert removed == ["d.py"]
    refused = plan_scratch_test(str(tmp_path))
    assert refused["ok"] is False and "unapproved_workspace" in refused["reasons"]
    approved = plan_scratch_test(ISOLATED_WORKSPACE)
    joined = " ".join(approved["argv"])
    assert approved["target"] == ".forge-scratch/test_fc_live_009.py"
    assert "/work/test_fc_live_009.py" in approved["argv"]
    assert "--unshare-net" in approved["argv"] and "forge-cursor" in approved["argv"]
    assert "/home/ubuntu/hoodoo-secrets" not in joined
    assert "/home/ubuntu/projects/hoodoo/" not in joined
    (disposable / "fc_live_009.py").write_text(EXPECTED_MODULE_TEXT, encoding="utf-8")
    (disposable / "test_fc_live_009.py").write_text(EXPECTED_TEST_TEXT, encoding="utf-8")
    (disposable / "test_old.py").write_text("def test_old():\n    raise AssertionError('historical')\n", encoding="utf-8")
    seen = observe_acceptance(
        str(tmp_path),
        f"{SOURCE_HEADING}\nFORGE-LIVE-007-OK",
        {"tracked": {}, "porcelain": "", "scratch_files": []},
    )
    assert seen["module_exact"] and seen["test_exact"] and seen["source_heading_reported"]
    assert seen["checksums"][".forge-scratch/fc_live_009.py"]
    assert ".forge-scratch/test_old.py" in seen["unauthorized_scratch_files"]
