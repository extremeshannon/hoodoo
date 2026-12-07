# VPS storage recovery — 2026-12-07

Authorized safe cleanup (no volume prune, no indiscriminate `docker system prune`, no DB maintenance).

## Utilization

| When | Used | Avail | Use% |
|------|------|-------|------|
| Before cleanup (~18:18 UTC) | 73 GB | 3.9 GB | **95%** |
| After cleanup (~18:30 UTC) | 59 GB | 18 GB | **~77–78%** |

Evidence: `~/perf-evidence/disk-before.txt`, `~/perf-evidence/cleanup-1818.log`, live `df -h /`.

**Target:** below 80% — **met**. Prefer below 70% — not met without further approved reclamation or disk expansion.

## Preserved (not touched)

- All Docker **volumes** and named production data (`hoodoo_db`, manufacturing store, tenant DBs).
- Active containers and current production / rollback images required for Hoodoo API (`hoodoo_api`), Postgres, nginx, and Forge Command bridge.
- `~/hoodoo-mfg-store`, `~/hoodoo-backups`, customer and manufacturing files.
- Unrelated hosted applications (derethium, platform, ace, extremeshannon, etc.).

## Actions taken

1. **Disposable `/tmp` artifacts** — removed verified unused dirs/logs (cursor sandbox cache, hoodoo audit harness trees, signfix/title-dats, dotnet8 installer tree, rclone install, ui-pkgs-host, old acpedia log, etc.). Details in cleanup log.
2. **Docker images** — `docker image prune -f` (dangling only); removed **named** unused images only after confirming no running container reference (e.g. Playwright 3.4 GB, duplicate SDK/API images, old certbot/curl layers). **No** `docker system prune -a`. **No** `docker volume prune`.
3. **Journal** — `journalctl --vacuum-size=300M` (~653 MB freed per cleanup log).

## Post-cleanup Docker summary

- Images ~8.3 GB total (~195 MB dangling reclaimable).
- Volumes ~12.6 GB (**~6.9 GB** marked unused / 0-link — **requires separate owner approval** before any prune).
- Build cache ~3 GB (~2 GB reclaimable with `docker builder prune` — optional, separate approval).

## Additional cleanup (not executed — needs authorization)

| Opportunity | Est. recovery | Risk |
|-------------|---------------|------|
| Unused Docker volumes (listed, not pruned) | ~6.9 GB | Could be orphaned test DBs or forgotten data |
| Docker build cache prune | ~2 GB | Slower next image builds |
| Nginx log rotation / truncation | ~100–200 MB | Loses access history |
| Further `/tmp` review | variable | Must verify no active jobs |

## Permanent storage recommendation

| | |
|--|--|
| **Current capacity** | 77 GB root (`/dev/sda1`), multi-tenant Docker host |
| **Observed pressure** | 95% pre-cleanup; growth driven by shared images/volumes and `/tmp`, not Hoodoo DB (~2 ms `count(*)` on `mfg_files`) |
| **Recommended capacity** | **120–160 GB** minimum for headroom; **200 GB** preferable if manufacturing mirror and tenant count grow without frequent manual cleanup |
| **Rationale** | Cleanup restored ~14 GB but 78% use remains with 6.9 GB unused volumes still on disk; expanding avoids recurring emergency prune and protects rollback image generations |

Deploy after cleanup: `629472b` (Phase 4 operational mode), backups `~/hoodoo-backups/deploy-20261207T182639`.