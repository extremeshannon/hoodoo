# HOODOO-FORGE VPS storage review (2026-12-07)

Read-only investigation. Nothing was deleted or changed. `/` is 77 GB, 69 GB used, 7.8 GB free (about 90%).

## Where the 69 GB is

| Area | Size | Notes |
| --- | --- | --- |
| `/var/lib/containerd` (Docker image store) | 19 GB | 14 GB snapshots + 4.7 GB content. 32 images total 18.2 GB; Docker reports 10.1 GB reclaimable. |
| `/var/lib/docker` | 14 GB | 11 GB volumes (98 volumes, 7 in use, about 5 GB reclaimable), 3.6 GB container logs. |
| `/home` | 20 GB | `.grok` 4.6, `derethium` 3.8, `.cursor-server` 3.6, `ace` 2.4, `projects` 2.3, `forge-cursor` 0.7. |
| `/tmp` | 7.4 GB | Cursor sandbox cache 1.9, old audit/RC/apparel test trees from Dec 5-6 (`hoodoo-audit-pg` 1.1, `title-dats` 0.9, `signfix` 0.9 from Nov). |
| `/var/log` | 1.5 GB | systemd journal 0.9, nginx 0.2. |

## Hoodoo's own footprint is small

Hoodoo database 146 MB, Hoodoo runtime data 3.7 MB, all deploy backups under `/home/ubuntu/hoodoo-backups` about 6.4 MB each (about 32 MB total). Hoodoo is not what is filling the disk.

## Findings

1. **One unrotated container log is 3.2 GB**: `derethium_wiki` (another project, GPTBot crawler traffic). No Docker container has log rotation configured and there is no `/etc/docker/daemon.json`, so every container log grows without limit.
2. **Unused Docker images (not used by any container)**, about 10 GB: Playwright 3.4 GB (24 months old), dotnet SDK 1.2 GB, platform-api 1.4 GB, platform-py-api 1.0 GB, platform-platform_py and _demo about 1.0 GB each, mysql/postgres/php/other old images. Three dangling images (about 1.6 GB). Two images are ours: `hoodoo-api-git` (879 MB, test helper) and `hoodoo-api:pre-fc03` (rollback tag).
3. **92 dangling volumes** (about 5 GB reclaimable) with unknown owners.
4. **Test and audit leftovers in `/tmp`** (several GB) from earlier Hoodoo sessions.
5. **Build cache** 3 GB (0.24 GB reclaimable).

## Recommendation (tiered; run in order, stop when comfortable)

All of this needs your approval because it touches other projects' data or is deletion. I did not run any of it.

**Tier 0 - prevent regrowth (no data loss)**
- Set Docker's default log rotation (`/etc/docker/daemon.json`: `json-file`, `max-size 20m`, `max-file 3`). It applies to containers when they are next recreated; it needs a Docker restart to take effect on new containers, so schedule it, do not restart Docker casually.
- Cap the journal: `journalctl --vacuum-size=300M` and `SystemMaxUse=300M`.

**Tier 1 - low risk, about 5-6 GB**
- Truncate the `derethium_wiki` container log (3.2 GB) after the Derethium owner agrees. Truncation does not restart the container.
- `docker image prune` (dangling images only, about 1.6 GB).
- Remove Hoodoo test leftovers in `/tmp` (audit, RC, apparel, `hoodoo-mfg-pytest-*`, `hoodoo-p17-pytest-venv`) and our `hoodoo-api-git` image once the test-with-git helper is no longer needed.

**Tier 2 - about 8-10 GB, needs per-image confirmation**
- `docker image prune -a` removes every image not used by a container, including Playwright, dotnet SDK and old `platform-*` images. Review the list first; keep any image a future rebuild needs, or rebuild is a network pull.
- `docker volume ls -f dangling=true` and remove only volumes confirmed unused (verify each with its project owner; volume deletion is permanent).

**Tier 3 - structural**
- Offload large non-Hoodoo trees (`derethium`, `ace`) or grow the disk. At the current free space a Hoodoo deployment still has ample room (a deploy needs well under 100 MB).

## Backup retention proposal (Hoodoo)

Deploy backups are small. Keep the newest 20 in `/home/ubuntu/hoodoo-backups/`, plus the last backup taken before any migration, and copy the newest database dump off the VPS weekly. Nothing is pruned automatically; deleting any backup needs approval.

## Monitoring

The dashboard already reports disk percent. Suggested thresholds: warn at 85%, critical at 92%.
