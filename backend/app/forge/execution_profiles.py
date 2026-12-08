"""Configurable Cursor CLI execution profiles (within existing authorization boundaries)."""

from __future__ import annotations

from typing import Any

# Profile keys map to cursor_execution.PROFILES allow/deny rules.
EXECUTION_PROFILES: dict[str, dict[str, Any]] = {
    "scratch_simple": {
        "label": "Simple scratch file",
        "base_profile": "scratch_dev",
        "max_turns": 8,
        "timeout_s": 120,
        "max_retries": 2,
        "recoverable_exit_codes": (1,),
        "recoverable_reasons": ("max turns", "timed_out", "timeout"),
    },
    "read_only": {
        "label": "Read-only investigation",
        "base_profile": "read_only",
        "max_turns": 2,
        "timeout_s": 300,
        "max_retries": 1,
        "recoverable_exit_codes": (),
        "recoverable_reasons": (),
    },
    "development": {
        "label": "Software development",
        "base_profile": "development",
        "max_turns": 2,
        "timeout_s": 900,
        "max_retries": 1,
        "recoverable_exit_codes": (),
        "recoverable_reasons": (),
    },
    "acceptance": {
        "label": "Acceptance / evidence",
        "base_profile": "acceptance",
        "max_turns": 6,
        "timeout_s": 300,
        "max_retries": 2,
        "recoverable_exit_codes": (1,),
        "recoverable_reasons": ("max turns",),
    },
    "testing": {
        "label": "Testing and verification",
        "base_profile": "testing",
        "max_turns": 2,
        "timeout_s": 600,
        "max_retries": 1,
        "recoverable_exit_codes": (),
        "recoverable_reasons": (),
    },
    "documentation": {
        "label": "Documentation",
        "base_profile": "read_only",
        "max_turns": 2,
        "timeout_s": 300,
        "max_retries": 1,
        "recoverable_exit_codes": (),
        "recoverable_reasons": (),
    },
    "recovery": {
        "label": "Bounded recovery retry",
        "base_profile": "scratch_dev",
        "max_turns": 10,
        "timeout_s": 300,
        "max_retries": 1,
        "recoverable_exit_codes": (),
        "recoverable_reasons": (),
    },
}


def resolve_profile(operation: str, scope_kind: str | None, *, retry: bool = False) -> tuple[str, dict[str, Any]]:
    from app.forge.cursor_execution import profile_for_operation

    base = profile_for_operation(operation, scope_kind)
    if retry and operation == "assignment" and scope_kind == "scratch":
        key = "recovery"
    elif operation == "assignment" and scope_kind == "scratch":
        key = "scratch_simple"
    elif base == "read_only":
        key = "read_only"
    elif base == "testing":
        key = "testing"
    elif base == "acceptance":
        key = "acceptance"
    elif base == "development":
        key = "development"
    else:
        key = "read_only"
    cfg = dict(EXECUTION_PROFILES[key])
    cfg["profile_key"] = key
    cfg["base_profile"] = base
    return key, cfg


def is_recoverable_failure(reason: str, exit_code: int | None, profile_key: str) -> bool:
    cfg = EXECUTION_PROFILES.get(profile_key, {})
    text = (reason or "").lower()
    reasons = cfg.get("recoverable_reasons") or ()
    if not any(frag in text for frag in reasons):
        return False
    codes = cfg.get("recoverable_exit_codes") or ()
    if not codes:
        return True
    return exit_code in codes or exit_code is None