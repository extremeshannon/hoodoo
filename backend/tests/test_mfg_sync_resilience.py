"""Synchronization keeps linked files, skips what it cannot link and leaves workspace roots unlinked."""

from __future__ import annotations

from uuid import uuid4

from sqlalchemy import func, select

from app.database import SessionLocal
from app.mfg.linking import _link_entry, synchronize
from app.mfg.models import MfgFile, MfgFileVersion, MfgRemoteFile
from tests.test_mfg_dropbox import PNG


class StubClient:
    def __init__(self, listing):
        self.listing = listing
        self.commit_calls = 0

    def list_folder(self, path, recursive=False):
        return [item for item in self.listing if item["path_display"].lower().startswith(path.lower() + "/")]

    def iter_folder_pages(self, path, recursive=False, cursor=None):
        entries = self.list_folder(path, recursive=recursive)
        yield entries, "stub-cursor", False

    def download_id(self, remote_id, rev):
        yield PNG


def _entry(path, tag):
    return {
        ".tag": "file",
        "name": path.rsplit("/", 1)[-1],
        "path_display": path,
        "id": f"id:{tag}-{uuid4().hex}",
        "rev": "r" + uuid4().hex[:8],
        "content_hash": "h" + uuid4().hex[:8],
    }


def _counts(db):
    return (
        db.scalar(select(func.count()).select_from(MfgRemoteFile)),
        db.scalar(select(func.count()).select_from(MfgFile)),
        db.scalar(select(func.count()).select_from(MfgFileVersion)),
    )


def test_sync_skips_unlinkable_files_and_does_not_bulk_link_workspace_roots():
    suffix = uuid4().hex[:8]
    managed = f"/SyncManaged{suffix}"
    workspace = f"/SyncWorkspace{suffix}"
    seed = _entry(f"{managed}/seed.png", "seed")
    new_png = _entry(f"{managed}/new.png", "new")
    unmapped = _entry(f"{managed}/archive.zip", "zip")
    forge_png = _entry(f"{workspace}/notes.png", "forge")
    client = StubClient([seed, new_png, unmapped, forge_png])

    with SessionLocal() as db:
        _link_entry(db, client, seed, [managed], None, "", [], None)
        db.commit()
        before = _counts(db)

    with SessionLocal() as db:
        run = synchronize(db, client, [managed, workspace], None)
        assert run.status == "succeeded"
        assert run.linked == 1
        assert "archive.zip" in (run.error or "")
        assert "left unlinked" in (run.error or "")
        after = _counts(db)
        assert after[0] == before[0] + 1
        assert after[1] == before[1] + 1
        assert after[2] == before[2] + 1
        linked = set(db.scalars(select(MfgRemoteFile.remote_id)).all())
        assert new_png["id"] in linked
        assert seed["id"] in linked
        assert forge_png["id"] not in linked
        assert unmapped["id"] not in linked
