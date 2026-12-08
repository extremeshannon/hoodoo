"""Idempotent ingestion of host Cursor run records into bridge tracked state."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any


def terminal_rank(stage: str | None, exit_code: int | None) -> int:
    st = str(stage or "")
    if st == "completed" and exit_code in (0, None):
        return 3
    if st == "result_published":
        return 2
    if st in {"failed", "cancelled", "timed_out", "startup_failed"}:
        return 1
    return 0


def terminal_fingerprint(record: dict[str, Any]) -> str:
    return "|".join(
        [
            str(record.get("id") or ""),
            str(record.get("attempt_id") or record.get("pid") or ""),
            str(record.get("stage") or record.get("phase") or ""),
            str(record.get("exit_code")),
        ]
    )


def canonical_run_path(run_dir: Path, assignment_id: str) -> Path:
    return run_dir / f"{assignment_id}.json"


def relocate_archived_run_files(run_dir: Path) -> int:
    """Move non-canonical run copies (retry archives) out of the active poll directory."""
    archive = run_dir / "archive"
    moved = 0
    if not run_dir.is_dir():
        return moved
    archive.mkdir(parents=True, exist_ok=True)
    for path in run_dir.glob("*.json"):
        try:
            record = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        key = str(record.get("id") or "")
        if not key or path.name == f"{key}.json":
            continue
        target = archive / path.name
        if target.exists():
            path.unlink(missing_ok=True)
        else:
            path.replace(target)
        moved += 1
    return moved


def should_ingest_terminal(meta: dict[str, Any], record: dict[str, Any], run_path: Path) -> bool:
    """Reject duplicate terminals, archived copies, and downgrades after success."""
    key = str(record.get("id") or "")
    if run_path.name != f"{key}.json":
        return False
    stage = str(record.get("stage") or record.get("phase") or "")
    if stage not in {"completed", "failed", "cancelled", "timed_out"}:
        return True
    fingerprint = terminal_fingerprint(record)
    ingested = set(meta.get("ingested_terminal_fingerprints") or [])
    if fingerprint in ingested:
        return False
    prior = meta.get("terminal_outcome") or {}
    old_rank = terminal_rank(str(prior.get("stage") or ""), prior.get("exit_code"))
    new_rank = terminal_rank(stage, record.get("exit_code"))
    if old_rank >= 3 and new_rank < old_rank:
        return False
    published = str(meta.get("published_attempt_id") or "")
    attempt = str(record.get("attempt_id") or record.get("pid") or "")
    if (
        meta.get("result_published")
        and published
        and attempt
        and published == attempt
        and terminal_rank(str(meta.get("stage") or ""), meta.get("exit_code")) >= new_rank
    ):
        return False
    return True


def record_terminal_ingestion(meta: dict[str, Any], record: dict[str, Any], *, stage: str) -> None:
    fingerprint = terminal_fingerprint(record)
    ingested = list(meta.get("ingested_terminal_fingerprints") or [])
    if fingerprint not in ingested:
        ingested.append(fingerprint)
    meta["ingested_terminal_fingerprints"] = ingested[-30:]
    meta["terminal_outcome"] = {
        "attempt_id": record.get("attempt_id") or record.get("pid"),
        "stage": stage,
        "exit_code": record.get("exit_code"),
    }