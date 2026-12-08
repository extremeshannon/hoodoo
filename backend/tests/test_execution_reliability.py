from pathlib import Path

from app.forge.cursor_execution import forge_command_host_status, security_prompt
from app.forge.execution_profiles import is_recoverable_failure, resolve_profile


def test_scratch_profile_allows_more_turns_than_read_only():
    _, scratch = resolve_profile("assignment", "scratch")
    _, ro = resolve_profile("read_only", None)
    assert scratch["max_turns"] > ro["max_turns"]


def test_max_turns_failure_is_recoverable_for_scratch():
    assert is_recoverable_failure("Error: max turns reached", 1, "scratch_simple")
    assert is_recoverable_failure("Error: max turns reached", None, "scratch_simple")


def test_active_cursor_count_excludes_current_key():
    from app.forge.execution_retry import active_cursor_count

    state = {
        "tracked": {
            "a": {"stage": "retry_pending", "completed_at": None},
            "b": {"stage": "running", "running": True, "completed_at": None},
        }
    }
    assert active_cursor_count(state, exclude_key="a") == 1


def test_security_prompt_injects_operational_mode_facts():
    prompt = security_prompt(
        "fc-e2e-phase5-accept-01",
        "Create evidence.txt",
        {
            "forge_command_status_operational_mode": "ACTIVE",
            "head": "abc",
        },
        profile="scratch_dev",
        max_turns=8,
    )
    assert "forge_command_status_operational_mode: ACTIVE" in prompt
    assert "8 turns" in prompt
    assert "Dropbox" in prompt


def test_forge_command_host_status_reads_session_file(tmp_path):
    session = tmp_path / "session.json"
    session.write_text(
        '{"operational_mode":{"mode":"ACTIVE"},"dispatch_allowed":true,"display_status":"running"}',
        encoding="utf-8",
    )
    facts = forge_command_host_status(session)
    assert facts["forge_command_status_operational_mode"] == "ACTIVE"


def test_forge_command_host_status_reads_execution_host_context(tmp_path):
    from app.forge.cursor_execution import HOST_CONTEXT_FILE, forge_command_host_status

    session = tmp_path / "session.json"
    session.write_text('{"dispatch_allowed":true,"display_status":"running"}', encoding="utf-8")
    (tmp_path / HOST_CONTEXT_FILE).write_text(
        '{"operational_mode":{"mode":"ACTIVE"},"dispatch_allowed":true,"display_status":"running"}',
        encoding="utf-8",
    )
    facts = forge_command_host_status(session)
    assert facts["forge_command_status_operational_mode"] == "ACTIVE"