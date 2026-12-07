"""Read-only backup health snapshot for Forge Command."""

from __future__ import annotations

from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.forge.models import ForgeDeployBackup
from app.mfg.models import MfgBackupRun

SCHEMA = "forge.backup_status.v1"


def snapshot(db: Session) -> dict[str, Any]:
    last_ok = db.scalar(
        select(MfgBackupRun)
        .where(MfgBackupRun.status == "succeeded")
        .order_by(MfgBackupRun.finished_at.desc().nullslast())
        .limit(1)
    )
    last_any = db.scalar(select(MfgBackupRun).order_by(MfgBackupRun.finished_at.desc().nullslast()).limit(1))
    failed_n = db.scalar(select(func.count()).select_from(MfgBackupRun).where(MfgBackupRun.status == "failed")) or 0
    deploy_rows = list(
        db.scalars(
            select(ForgeDeployBackup).order_by(ForgeDeployBackup.created_at.desc()).limit(40)
        ).all()
    )
    deploy_labels = sorted({row.deploy_label for row in deploy_rows}, reverse=True)
    return {
        "schema": SCHEMA,
        "last_success": _row(last_ok),
        "last_attempt": _row(last_any),
        "failed_count": int(failed_n),
        "retention_auto_delete": False,
        "deploy_bundles": _deploy_summary(deploy_rows),
        "deploy_labels_recent": deploy_labels[:12],
        "note": "Measured from MfgBackupRun and forge_deploy_backups; Dropbox upload paths on each row.",
    }


def _row(row: MfgBackupRun | None) -> dict[str, Any] | None:
    if row is None:
        return None
    return {
        "recovery_point": row.recovery_point,
        "kind": row.kind,
        "status": row.status,
        "finished_at": row.finished_at.isoformat().replace("+00:00", "Z") if row.finished_at else None,
        "byte_size": row.byte_size,
        "sha256": row.sha256,
        "verified": bool(row.verified),
        "dropbox_path": row.dropbox_path,
        "error": (row.error or "")[:200] or None,
    }


def compact(data: dict[str, Any]) -> dict[str, Any]:
    ok = data.get("last_success")
    deploy = data.get("deploy_bundles") or {}
    return {
        "state": "reported" if ok or deploy.get("verified_count") else "not_reported",
        "last_success_at": ok.get("finished_at") if ok else None,
        "last_kind": ok.get("kind") if ok else None,
        "verified": ok.get("verified") if ok else None,
        "failed_count": data.get("failed_count", 0),
        "deploy_verified_artifacts": deploy.get("verified_count"),
        "deploy_labels": (data.get("deploy_labels_recent") or [])[:3],
    }


def _deploy_summary(rows: list[ForgeDeployBackup]) -> dict[str, Any]:
    by_label: dict[str, list[ForgeDeployBackup]] = {}
    for row in rows:
        by_label.setdefault(row.deploy_label, []).append(row)
    verified = sum(1 for row in rows if row.verified)
    return {
        "bundle_count": len(by_label),
        "artifact_rows": len(rows),
        "verified_count": verified,
        "labels": {
            label: [{"artifact": r.artifact, "sha256": r.sha256, "bytes": r.byte_size, "path": r.dropbox_path} for r in items]
            for label, items in by_label.items()
        },
    }