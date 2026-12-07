# Backup verification report (Phase 5)

**Dropbox layout:** `/Hoodoo Forge/Backups/` — see `DROPBOX_BACKUP_ARCHITECTURE.md`.

## Deploy bundle upload

| Item | Path / tool |
| --- | --- |
| Local bundle | `~/hoodoo-backups/deploy-{timestamp}/` |
| Upload tool | `tools/forge-backup/upload_deploy_backup.py` |
| Dropbox prefix | `/Hoodoo Forge/Backups/03 Deployment/{label}/` |
| DB registry | `forge_deploy_backups` (per-artifact sha256, byte_size, verified) |

**Verified 2026-12-07 ~23:40 UTC:** `forge_deploy_backups` **16 rows**; `verify_all_deploy_backups.py` reports **0** remote size failures. Local SHA256 checked when bundle files exist on VPS (`--local-sha`). Bundles include through **`deploy-20261207T233555`** (rollback to `9e2afcc` before sync fix deploy).

Remote verification uses Dropbox metadata **byte size**; independent remote content SHA256 requires download (not run on every artifact). Local `db-pre.dump` SHA256 matches DB record when bundle is present.

## Integrity

- `tools/forge-backup/verify_backup_integrity.py` — metadata size check against `forge_deploy_backups`.
- Scheduled manufacturing backups: `MfgBackupRun` surfaced on `GET /api/v1/forge/command/backup-status`.

## Restoration testing

Restoration remains **owner-authorized** and out of band for production DB. Deploy bundles support commit rollback via `prev-commit` + `db-pre.dump` per existing deploy gate; documented in deploy runbook, not auto-executed from Forge Command while STANDBY.