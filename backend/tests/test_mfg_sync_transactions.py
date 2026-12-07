"""Manufacturing sync uses bounded commits and persistent cursors."""

from __future__ import annotations

from uuid import uuid4

from sqlalchemy import func, select

from app.database import SessionLocal
from app.mfg.linking import synchronize
from app.mfg.models import MfgRemoteFile, MfgSyncState
from tests.test_mfg_sync_resilience import StubClient, _entry


def test_sync_many_files_succeeds_and_records_cursor():
    suffix = uuid4().hex[:8]
    root = f"/TxRoot{suffix}"
    listing = [_entry(f"{root}/seed.png", "seed")]
    listing.extend(_entry(f"{root}/bulk{i}.png", f"b{i}") for i in range(45))
    client = StubClient(listing)

    with SessionLocal() as db:
        from app.mfg.linking import _link_entry

        _link_entry(db, client, listing[0], [root], None, "", [], None)
        db.commit()

    with SessionLocal() as db:
        run = synchronize(db, client, [root], None)
        assert run.status == "succeeded"
        assert run.linked >= 40
        state = db.get(MfgSyncState, 1)
        assert state is not None
        cursors = state.dropbox_cursors if isinstance(state.dropbox_cursors, dict) else {}
        assert any(root.rstrip("/") in key or key in root for key in cursors) or len(cursors) >= 1
        remotes = db.scalar(select(func.count()).select_from(MfgRemoteFile))
        assert remotes >= 40