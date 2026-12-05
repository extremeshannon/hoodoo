"""Owner limits for the Cursor CLI. Automatic execution stays off until enabled is true."""

from __future__ import annotations

import json
import os
from dataclasses import dataclass
from pathlib import Path

LIMITS_PATH = Path(
    os.environ.get(
        "FORGE_COMMAND_CURSOR_LIMITS_FILE",
        "/home/ubuntu/hoodoo-secrets/forge-command/cursor-cli.json",
    )
)
HISTORICAL_IDS = frozenset(
    {
        "fc-readonly-001",
        "fc-auto-002",
        "fc-live-003",
        "fc-live-004",
        "fc-live-005",
        "fc-live-006",
        "fc-live-007",
        "fc-live-009",
        "fc-live-010",
    }
)
SCRUBBED_ENV_KEYS = (
    "PATH",
    "HOME",
    "LANG",
    "TERM",
    "USER",
    "LOGNAME",
    "TMPDIR",
)


@dataclass(frozen=True)
class CursorLimits:
    enabled: bool = False
    model: str = "composer-2.5"
    timeout_s: int = 900
    max_retries: int = 0
    max_active: int = 1
    historical_ids: frozenset[str] = HISTORICAL_IDS
    workspace: str = "/home/ubuntu/projects/hoodoo-dev"
    run_as: str = "forge-cursor"
    auto_purchase: bool = False

    @classmethod
    def load(cls, path: Path | None = None) -> CursorLimits:
        target = path or LIMITS_PATH
        if not target.is_file():
            return cls()
        data = json.loads(target.read_text(encoding="utf-8"))
        historical = set(HISTORICAL_IDS)
        historical.update(str(item) for item in data.get("historical_ids") or [])
        return cls(
            enabled=bool(data.get("enabled", False)),
            model=str(data.get("model") or "composer-2.5"),
            timeout_s=max(60, int(data.get("timeout_s") or 900)),
            max_retries=max(0, int(data.get("max_retries") or 0)),
            max_active=1,
            historical_ids=frozenset(historical),
            workspace=str(data.get("workspace") or "/home/ubuntu/projects/hoodoo-dev"),
            run_as=str(data.get("run_as") or "forge-cursor"),
            auto_purchase=False,
        )


def allow_cursor_run(limits: CursorLimits, assignment_id: str, active_count: int) -> tuple[bool, str]:
    if assignment_id in limits.historical_ids:
        return False, "historical_evidence"
    if not limits.enabled:
        return False, "cursor_cli_disabled_by_owner"
    if limits.auto_purchase:
        return False, "auto_purchase_refused"
    if active_count >= limits.max_active:
        return False, "cursor_assignment_already_active"
    return True, "ready"


def scrubbed_environment(home: str, path: str) -> dict[str, str]:
    """Environment for the CLI. No API key and no application secrets."""
    return {
        "HOME": home,
        "USER": "forge-cursor",
        "LOGNAME": "forge-cursor",
        "PATH": path,
        "LANG": "C.UTF-8",
    }


def host_status(path: Path) -> dict:
    if not path.is_file():
        return {"installed": False, "authenticated": False}
    data = json.loads(path.read_text(encoding="utf-8"))
    return {
        "installed": bool(data.get("installed")),
        "authenticated": bool(data.get("authenticated")),
    }


def write_launch_request(directory: Path, payload: dict) -> Path:
    """Record a request for the host runner. This does not start a model."""
    directory.mkdir(parents=True, exist_ok=True)
    target = directory / f"{payload['id']}.json"
    temporary = target.with_suffix(".tmp")
    temporary.write_text(json.dumps(payload, sort_keys=True), encoding="utf-8")
    temporary.replace(target)
    return target
