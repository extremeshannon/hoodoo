# VPS storage architecture — initial audit

**As of:** 2026-12-07 UTC · **Disk:** ~78% used (~18 GB free on 77 GB volume) · **Expansion:** not approved

## Authoritative storage (owner policy)

Manufacturing sources, artwork, backups, and development reports: **Dropbox**.  
Source code: **GitHub**.  
Live runtime, PostgreSQL, metadata, caches: **VPS**.

## Manufacturing on VPS (verified)

| Location | Size | Role |
|----------|------|------|
| `/home/ubuntu/hoodoo-mfg-store` (bind `/var/lib/hoodoo/mfg`) | **~4 MB** total | Metadata, Forge Command state, monitor payloads — **not** a full Dropbox library mirror |
| `remote-cache/` | ~624 KB | Thumbnail/preview cache (bounded module) |
| `forge-command/` | ~1.2 MB | Session, bridge state, tokens (restricted) |
| PostgreSQL `hoodoo` | **~108 MB** | Manufacturing metadata + app data |

Sync links Dropbox paths to DB (`mfg_remote_files` / versions); linking may **download temporarily** during processing but permanent store on VPS remains small today.

## Local backups (temporary)

`/home/ubuntu/hoodoo-backups` — deploy-generation dumps (~82 MB observed); must have verified Dropbox copies before any local deletion (Phase 5 backup track).

## Retention / monitoring (in progress)

- Host collector: `tools/forge-storage/collect-storage-snapshot.sh` → `forge-command/storage-snapshot.json`
- Forge Command API: `/api/v1/forge/command/storage` (commit `4d60cca`, pending production deploy)
- Thresholds: 70% advisory, 80% warning, 90% critical, 95% emergency

## Items needing separate approval

Unused Docker volumes (~6.9 GB reported earlier), build cache prune, nginx/journal rotation at scale.