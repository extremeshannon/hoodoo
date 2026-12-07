"""Sync checkpoint persistence for resume after interruption."""

from __future__ import annotations

from uuid import uuid4

from app.database import SessionLocal
from app.mfg.linking import synchronize
from app.mfg.models import MfgSyncState
from tests.test_mfg_sync_resilience import StubClient, _entry


class PagedClient(StubClient):
    def __init__(self, pages):
        self.pages = pages
        self.listing = [e for page in pages for e in page]

    def iter_folder_pages(self, path, recursive=False, cursor=None):
        start = 0
        if cursor == "page-1":
            start = 1
        for index in range(start, len(self.pages)):
            yield self.pages[index], f"page-{index + 1}", index + 1 < len(self.pages)


def test_checkpoint_cleared_after_success():
    suffix = uuid4().hex[:8]
    root = f"/Ckpt{suffix}"
    seed = _entry(f"{root}/seed.png", "seed")
    extra = _entry(f"{root}/extra.png", "extra")
    client = PagedClient([[seed], [extra]])

    with SessionLocal() as db:
        from app.mfg.linking import _link_entry

        _link_entry(db, client, seed, [root], None, "", [], None)
        db.commit()
        state = db.get(MfgSyncState, 1)
        state.checkpoint = {"resume": True, "root": root, "cursor": "page-1", "run_id": str(uuid4())}
        db.commit()

    with SessionLocal() as db:
        run = synchronize(db, client, [root], None)
        assert run.status == "succeeded"
        state = db.get(MfgSyncState, 1)
        assert state.checkpoint == {} or not state.checkpoint.get("resume")