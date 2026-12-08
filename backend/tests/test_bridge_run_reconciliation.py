from pathlib import Path

from app.forge.bridge_run_reconciliation import (
    relocate_archived_run_files,
    should_ingest_terminal,
    terminal_fingerprint,
)


def test_should_reject_archived_run_path(tmp_path: Path):
    meta = {}
    record = {"id": "fc-e2e", "stage": "failed", "exit_code": 1, "attempt_id": "old"}
    archive = tmp_path / "fc-e2e.old.json"
    archive.write_text("{}", encoding="utf-8")
    assert should_ingest_terminal(meta, record, archive) is False


def test_should_not_downgrade_success(tmp_path: Path):
    meta = {
        "terminal_outcome": {"stage": "completed", "exit_code": 0, "attempt_id": "att-2"},
        "ingested_terminal_fingerprints": [],
    }
    record = {"id": "fc-e2e", "stage": "failed", "exit_code": 1, "pid": "3428433"}
    canonical = tmp_path / "fc-e2e.json"
    canonical.write_text("{}", encoding="utf-8")
    assert should_ingest_terminal(meta, record, canonical) is False


def test_relocate_moves_non_canonical_files(tmp_path: Path):
    canon = tmp_path / "fc-e2e.json"
    canon.write_text('{"id": "fc-e2e", "stage": "completed"}', encoding="utf-8")
    extra = tmp_path / "fc-e2e.att-1.json"
    extra.write_text('{"id": "fc-e2e", "stage": "failed"}', encoding="utf-8")
    assert relocate_archived_run_files(tmp_path) == 1
    assert (tmp_path / "archive" / "fc-e2e.att-1.json").is_file()
    assert not extra.is_file()


def test_fingerprint_stable():
    record = {"id": "a", "attempt_id": "att-1", "stage": "completed", "exit_code": 0}
    assert terminal_fingerprint(record) == terminal_fingerprint(record)