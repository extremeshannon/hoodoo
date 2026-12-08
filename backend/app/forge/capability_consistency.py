"""Ensure assignment schemas, examples, and enforcement allowlists stay aligned."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from app.forge.dropbox_schema import CAPABILITIES, validate_message_payload
from app.forge.submission import DEVELOPMENT_CAPABILITIES, GRANTABLE_OPERATIONS, authorize, authorize_development


def _repo_chatgpt_examples(root: Path) -> list[Path]:
    folder = root / "docs/hoodoo-forge/chatgpt"
    if not folder.is_dir():
        return []
    return sorted(
        path
        for path in folder.glob("*.json")
        if "EXAMPLE" in path.name or path.name.startswith("CHATGPT_E2E_")
    )


def validate_example_file(path: Path, *, grant_view: dict | None = None) -> list[str]:
    errors: list[str] = []
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        return [f"{path.name}: invalid_json:{exc}"]
    try:
        message = validate_message_payload(payload)
    except Exception as exc:
        return [f"{path.name}: schema:{exc}"]
    caps = set(payload.get("allowed_operations") or ())
    unknown = caps - set(CAPABILITIES)
    if unknown:
        errors.append(f"{path.name}: unknown_capabilities:{sorted(unknown)}")
    op = message.operation
    if op == "assignment":
        verdict, code, _ = authorize_development(
            message,
            grant_view or {"active": True, "scopes": ["scratch"], "assignees": ["cursor"], "max_open": 3},
            open_assignments=0,
            assignee=message.assignee or "cursor",
            operational_mode="ACTIVE",
        )
        if verdict != "allow":
            errors.append(f"{path.name}: development_authorize:{code}")
    elif op in {"read_only", "question", "review", "heartbeat"}:
        for item in caps:
            if item not in DEVELOPMENT_CAPABILITIES and item not in {"read_website_api"}:
                pass
    for item in payload.get("operations") or []:
        if item not in GRANTABLE_OPERATIONS:
            errors.append(f"{path.name}: grant_operation:{item}")
    return errors


def validate_all_examples(repo_root: Path | None = None) -> dict[str, Any]:
    root = repo_root or Path(__file__).resolve().parents[3]
    errors: list[str] = []
    for path in _repo_chatgpt_examples(root):
        errors.extend(validate_example_file(path))
    return {
        "schema": "forge.capability_consistency.v1",
        "ok": not errors,
        "errors": errors,
        "development_allowlist": sorted(DEVELOPMENT_CAPABILITIES),
        "schema_capabilities": list(CAPABILITIES),
    }