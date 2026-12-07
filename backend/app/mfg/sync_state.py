"""Persistent Dropbox sync cursors and resume checkpoints."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from sqlalchemy.orm import Session

from app.mfg.models import MfgSyncState


def load_state(db: Session) -> MfgSyncState:
    row = db.get(MfgSyncState, 1)
    if row is None:
        row = MfgSyncState(id=1)
        db.add(row)
        db.flush()
    return row


def root_cursor(state: MfgSyncState, root: str) -> dict[str, Any]:
    cursors = state.dropbox_cursors if isinstance(state.dropbox_cursors, dict) else {}
    entry = cursors.get(root) if isinstance(cursors.get(root), dict) else {}
    return entry


def save_root_cursor(db: Session, state: MfgSyncState, root: str, *, cursor: str, mode: str) -> None:
    cursors = dict(state.dropbox_cursors or {})
    cursors[root] = {"cursor": cursor, "mode": mode, "updated_at": datetime.now(timezone.utc).isoformat()}
    state.dropbox_cursors = cursors
    state.updated_at = datetime.now(timezone.utc)


def save_checkpoint(db: Session, state: MfgSyncState, checkpoint: dict[str, Any]) -> None:
    state.checkpoint = checkpoint
    state.updated_at = datetime.now(timezone.utc)
    db.commit()


def clear_checkpoint(db: Session, state: MfgSyncState) -> None:
    state.checkpoint = {}
    state.updated_at = datetime.now(timezone.utc)
    db.commit()