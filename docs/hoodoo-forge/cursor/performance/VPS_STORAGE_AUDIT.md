# VPS storage audit — 2026-12-07 17:34 UTC

**Host:** single 77 GB root volume — **73 GB used (95%)**, **3.9 GB free**. Raw evidence: `~/perf-evidence/storage-audit.txt`.

## Summary by area

| Area | Approx. size | Notes |
|---|---|---|
| **Docker (total)** | **~23 GB** under `/var/lib/docker` | Images 18.2 GB (10.1 GB reclaimable unused); volumes 12.1 GB (**6.4 GB** unused); build cache 3.1 GB |
| **Docker images (largest)** | Playwright 3.4 GB (unused); platform-api 1.4 GB (unused); dotnet/sdk 1.2 GB (unused); mediawiki 1.5 GB (derethium, in use); mysql 1.1 GB (ace, in use) |
| **Docker volumes (unattached)** | Many **~55–200 MB** anonymous Postgres volumes (0 links) | Likely old test DBs — **candidate** after ID review |
| **Hoodoo projects** | hoodoo 367 MB; hoodoo-p17 203 MB; hoodoo-dev 333 MB; hoodoo-mfg-store (bind) | Application source + manufacturing file store on host |
| **Manufacturing file store** | `/home/ubuntu/hoodoo-mfg-store` | Includes **624 KB** `remote-cache` (thumbnail cache); main blobs on disk + Dropbox |
| **Postgres (hoodoo_db)** | DB **104 MB**; data dir ~tens of MB; **WAL 32 MB** | Not a disk driver |
| **Table bloat (hoodoo)** | Largest: `forge_documents` ~43 MB payload; file tables low dead tuples after autovacuum | No VACUUM FULL recommended |
| **Backups (hoodoo)** | `/home/ubuntu/hoodoo-backups` **59 MB** (9 generations) | **Do not delete** without approval |
| **Logs** | `/var/log/journal` **931 MB**; nginx **249 MB**; btmp **184 MB** combined | Rotation/vacuum candidates |
| **`/tmp` (host)** | **~7+ GB** top items | See cleanup table |
| **Other tenants (not Hoodoo)** | platform ~532 MB project; derethium wiki DB volume; ace; extremeshannon; getout; ASC | Unrelated — **no deletion** without approval |

## Safe cleanup candidates (approval required before action)

| Candidate | Est. recovery | Risk |
|---|---|---|
| `/tmp/cursor-sandbox-cache` (~1.9 GB) | High | Cursor/agent sandbox; safe if no active sandbox jobs |
| `/tmp/hoodoo-audit-pg`, `/tmp/hoodoo-audit-*` (~1.5 GB+) | High | Old audit harness |
| `/tmp/signfix`, `/tmp/title-dats` (~1.7 GB) | High | Appears unrelated to Hoodoo production |
| `docker image prune` (dangling + unused tags) | **~10 GB** | Must not remove images needed for deploy/rollback; prune **dangling only** first (~1.6 GB visible) |
| Unused Docker volumes (`docker volume prune`) | **~6.4 GB** | **Risk:** could remove orphaned but intentionally kept DB volumes — list/approve first |
| `journalctl --vacuum-size=200M` | **~700 MB** | Loses old journal history |
| Truncate/rotate old nginx logs | **~100–200 MB** | Loses access history |
| Hoodoo `/tmp/perf`, old clone containers | Small | Dev-only |

**Not recommended without explicit DB approval:** `VACUUM FULL`, deleting `hoodoo-backups`, removing `hoodoo-mfg-store` blobs, touching other projects' volumes.

## Expand disk vs cleanup

- **Short term:** reclaiming **~3–5 GB** from `/tmp` and cautious Docker/image cleanup likely restores **~10%** headroom without touching production data.
- **Medium term:** at 95% with multiple tenants and growing manufacturing mirrors, **adding VPS disk** (or moving Docker data to a larger volume) is **preferable** to aggressive recurring prune — cleanup is a bridge, not a permanent fix.
- Hoodoo manufacturing growth is modest on disk today (**~2k** linked files); the **95%** usage is primarily **shared Docker image/volume accumulation** and **host /tmp**, not the Hoodoo database.

