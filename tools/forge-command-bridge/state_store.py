"""Persistent bridge state outside git."""

from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any


def default_state_dir() -> Path:
    explicit = os.environ.get("FORGE_COMMAND_STATE_DIR", "").strip()
    if explicit:
        return Path(explicit).expanduser()
    hoodoo = Path.home() / ".hoodoo" / "forge-command-bridge"
    mfg = Path("/home/ubuntu/hoodoo-mfg-store/forge-command-bridge")
    if mfg.parent.exists():
        return mfg
    return hoodoo


@dataclass
class BridgeState:
    version: int = 1
    seen: dict[str, dict[str, Any]] = field(default_factory=dict)
    workstreams: dict[str, dict[str, str]] = field(default_factory=dict)
    tracked: dict[str, dict[str, Any]] = field(default_factory=dict)
    developer: str = "cursor"
    updated_at: str = ""

    @classmethod
    def load(cls, path: Path) -> BridgeState:
        if not path.exists():
            return cls(updated_at=datetime.now(UTC).isoformat())
        data = json.loads(path.read_text(encoding="utf-8"))
        return cls(
            version=int(data.get("version") or 1),
            seen=dict(data.get("seen") or {}),
            workstreams=dict(data.get("workstreams") or {}),
            tracked=dict(data.get("tracked") or {}),
            developer=str(data.get("developer") or "cursor"),
            updated_at=str(data.get("updated_at") or ""),
        )

    def save(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        self.updated_at = datetime.now(UTC).isoformat()
        path.write_text(
            json.dumps(
                {
                    "version": self.version,
                    "seen": self.seen,
                    "workstreams": self.workstreams,
                    "tracked": self.tracked,
                    "developer": self.developer,
                    "updated_at": self.updated_at,
                },
                indent=2,
                sort_keys=True,
            )
            + "\n",
            encoding="utf-8",
        )


def mailbox_path(state_dir: Path) -> Path:
    return state_dir / "mailbox.json"


def write_mailbox(state_dir: Path, pending: list[dict[str, Any]]) -> None:
    state_dir.mkdir(parents=True, exist_ok=True)
    payload = {
        "schema": "forge.command.mailbox.v1",
        "updated_at": datetime.now(UTC).isoformat(),
        "pending": pending,
    }
    tmp = mailbox_path(state_dir).with_suffix(".tmp")
    tmp.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    tmp.replace(mailbox_path(state_dir))