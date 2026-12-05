"""Persist Forge Command bridge session on manufacturing storage (not git)."""

from __future__ import annotations

import json
from pathlib import Path

from app.config import get_settings
from app.forge.bridge_session import DevelopmentSession


def session_file_path() -> Path:
    root = (get_settings().mfg_storage_root or "").strip()
    if not root:
        root = "/tmp/hoodoo-mfg-storage"
    return Path(root) / "forge-command" / "session.json"


def load_session() -> DevelopmentSession:
    path = session_file_path()
    if not path.exists():
        return DevelopmentSession.defaults()
    data = json.loads(path.read_text(encoding="utf-8"))
    return DevelopmentSession.from_dict(data)


def save_session(session: DevelopmentSession) -> DevelopmentSession:
    path = session_file_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    session.apply_expiration()
    path.write_text(json.dumps(session.to_dict(), indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return session