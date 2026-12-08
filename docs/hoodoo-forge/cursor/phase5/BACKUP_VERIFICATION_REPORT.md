# Backup verification report (Phase 5)

**Dropbox layout:** `/Hoodoo Forge/Backups/` — see `DROPBOX_BACKUP_ARCHITECTURE.md`.

## Deploy bundle upload

| Item | Path / tool |
| --- | --- |
| Local bundle | `~/hoodoo-backups/deploy-{timestamp}/` |
| Upload tool | `tools/forge-backup/upload_deploy_backup.py` |
| Dropbox prefix | `/Hoodoo Forge/Backups/03 Deployment/{label}/` |
| DB registry | `forge_deploy_backups` (per-artifact sha256, byte_size, verified) |

**Verified 2026-12-08 ~00:41 UTC:** `forge_deploy_backups` **16 rows**. Isolated restore of **`deploy-20261208T002346/db-pre.dump`** into **`hoodoo_restore_test`** on `hoodoo_phase_testdb` succeeded; smoke query counted **16** deploy-backup rows. Run `tools/forge-backup/isolated_restore_verify.py <dump>`. Dropbox remote size verification: `verify_all_deploy_backups.py` (from `hoodoo-api` image with repo mount).

Remote verification uses Dropbox metadata **byte size**; independent remote content SHA256 requires download (not run on every artifact). Local `db-pre.dump` SHA256 matches DB record when bundle is present.

## Integrity

- `tools/forge-backup/verify_backup_integrity.py` — metadata size check against `forge_deploy_backups`.
- Scheduled manufacturing backups: `MfgBackupRun` surfaced on `GET /api/v1/forge/command/backup-status`.

## Restoration testing

Restoration remains **owner-authorized** and out of band for production DB. Deploy bundles support commit rollback via `prev-commit` + `db-pre.dump` per existing deploy gate; documented in deploy runbook, not auto-executed from Forge Command while STANDBY.