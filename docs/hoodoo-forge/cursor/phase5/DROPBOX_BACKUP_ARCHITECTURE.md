# Dropbox backup architecture — Phase 5 reconciliation

**Policy:** Permanent Hoodoo Forge backups reside in **Dropbox**; VPS retains only temporary copies during generate/upload/verify/rollback.

## Target layout (owner)

```text
Hoodoo Forge/Backups/
  01 Database/
  02 Website/
  03 Deployment/
  04 Configuration/
  05 Forge Command/
  06 Manufacturing/
  07 Workstations/
  08 Recovery Documentation/
  99 Archive/
```

## Deployed Hoodoo Backups app (today)

Existing encrypted archives use **HAK-*** recovery points via `app/backup/runner.py` and `named_backup_path()`:

| Kind | Dropbox path (app folder root) |
|------|--------------------------------|
| database | `/Database/{HAK}-{kind}.hbak` |
| website | `/Website/...` |
| configuration | `/Configuration/...` |
| manufacturing snapshot | `/Manufacturing Archive/...` |
| manifest | `/Backup Logs/{HAK}-{kind}.json` |

**Reconciliation:** Map these folders to `01 Database/`, `02 Website/`, etc., either by Dropbox folder move (owner) or by updating `BACKUP_DIRECTORIES` in `dropbox_paths.py` after verifying no duplicate trees. **No automatic moves in Phase 5 without owner confirmation.**

## Automation (existing)

- `POST /api/mfg/backups/run` — owner with `mfg.backup`
- Encrypted `.hbak` uploads, SHA-256 manifests, `MfgBackupRun` rows
- Deploy-time dumps: `/home/ubuntu/hoodoo-backups/deploy-*` (temporary; require verified Dropbox copy before deletion)

## Phase 5 next steps

1. Inventory local `hoodoo-backups/` vs `MfgBackupRun.dropbox_path` (verification report).
2. Forge Command **backup dashboard** (last success, verified upload, local temp size).
3. Daily DB job + manifest to Dropbox; retention defaults documented, **auto-delete not enabled**.
4. `08 Recovery Documentation/DISASTER_RECOVERY_RUNBOOK.md` published to Dropbox.

## Exclusions

- Full manufacturing Dropbox library is **not** duplicated on every VPS backup (Dropbox version history + selective manufacturing archive only).