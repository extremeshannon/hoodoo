# Backup verification report (Phase 5)

**Dropbox layout:** `/Hoodoo Forge/Backups/` — see `DROPBOX_BACKUP_ARCHITECTURE.md`.

## Deploy bundle upload

| Item | Path / tool |
| --- | --- |
| Local bundle | `~/hoodoo-backups/deploy-{timestamp}/` |
| Upload tool | `tools/forge-backup/upload_deploy_backup.py` |
| Dropbox prefix | `/Hoodoo Forge/Backups/03 Deployment/{label}/` |
| DB registry | `forge_deploy_backups` (per-artifact sha256, byte_size, verified) |

**Verified 2026-12-07 ~21:15 UTC:** `upload_deploy_backup.py` uploaded **`deploy-20261207T195852`** and **`deploy-20261207T211115`** (4 artifacts each) to `/Hoodoo Forge/Backups/03 Deployment/{label}/`. `forge_deploy_backups` reports **8** verified rows.

## Integrity

- `tools/forge-backup/verify_backup_integrity.py` — metadata size check against `forge_deploy_backups`.
- Scheduled manufacturing backups: `MfgBackupRun` surfaced on `GET /api/v1/forge/command/backup-status`.

## Restoration testing

Restoration remains **owner-authorized** and out of band for production DB. Deploy bundles support commit rollback via `prev-commit` + `db-pre.dump` per existing deploy gate; documented in deploy runbook, not auto-executed from Forge Command while STANDBY.