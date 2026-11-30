# Hoodoo Manufacturing — Dropbox and Backup Implementation

Development implementation is complete. Production was not changed.

The live API process is still the one that started on 2026-09-21. `http://127.0.0.1:8004/api/health` returned 200. The live database Alembic revision is still `f9b8ce54fd23`. No production migration was applied, `hoodoo_api` was not restarted, and the live nginx configuration was not edited. Dropbox is not connected. Backup timers are not installed. The owner setup script was not run.

Unrelated working-tree changes (embroidery, screen print, 3D sizing archives, and the earlier discovery and architecture notes) were left in place.

## Implementation status

| Area | Status |
| --- | --- |
| Two Dropbox applications, OAuth with offline access and refresh | Implemented. Credentials are read from an env file outside Git. |
| Manufacturing file linking, roots, sync, streaming download, chunked upload | Implemented against official Dropbox HTTP endpoints. |
| Approved-revision archive separate from Dropbox history | Implemented. Approval writes a local checksummed copy. A later Dropbox edit becomes a new draft. |
| Standalone encrypted backup service | Implemented. It does not require the web process. |
| America/Anchorage schedule and retention | Timer units are written. They are not enabled. |
| Manufacturing Settings UI | Implemented. Settings API and page script were checked on a throwaway server. |
| Automated tests | 12 passed on a disposable database with mocked Dropbox responses. |
| Production deployment | Stopped, as requested. |

Dropbox is called through the official HTTP API (`api.dropboxapi.com` and `content.dropboxapi.com`). The running API image already contains the cryptography library used for token and backup encryption, so this does not require a new pip package or an image rebuild before the code can load. No sharing endpoints are called.

## Files changed

New or updated for this phase:

- `backend/alembic/versions/c4e2b8a17d30_mfg_dropbox_and_backups.py`
- `backend/app/mfg/dropbox_api.py`
- `backend/app/mfg/dropbox_paths.py`
- `backend/app/mfg/connections.py`
- `backend/app/mfg/linking.py`
- `backend/app/mfg/secrets.py`
- `backend/app/mfg/sync_cli.py`
- `backend/app/mfg/models.py`
- `backend/app/mfg/deps.py`
- `backend/app/mfg/bootstrap.py`
- `backend/app/backup/cli.py`
- `backend/app/backup/crypto.py`
- `backend/app/backup/retention.py`
- `backend/app/backup/runner.py`
- `backend/app/backup/service.py`
- `backend/app/routers/mfg_dropbox.py`
- `backend/app/routers/mfg.py`
- `backend/app/templates/mfg/app.js`
- `backend/app/config.py`
- `backend/app/main.py`
- `backend/tests/conftest.py`
- `backend/tests/test_mfg_dropbox.py`
- `backend/tests/test_mfg_phase1.py`
- `ops/configure-manufacturing-dropbox.sh`
- `ops/run-hoodoo-backup.sh`
- `ops/systemd/hoodoo-backup-*.service`
- `ops/systemd/hoodoo-backup-*.timer`
- `ops/systemd/hoodoo-mfg-sync.service`
- `ops/systemd/hoodoo-mfg-sync.timer`
- `.gitignore`
- `.env.example`

`docker-compose.yml` was not changed in this phase. No secret values were written into it.

## Database migrations

Two manufacturing revisions exist on disk and have not been applied to `hoodoo_db`:

| Revision | Revises | What it adds |
| --- | --- | --- |
| `b7c1a9e04d21` | `f9b8ce54fd23` | Phase 1 manufacturing tables. Already on disk from the previous phase. |
| `c4e2b8a17d30` | `b7c1a9e04d21` | Dropbox connections, roots, OAuth state, storage policy, remote file links, sync runs, and backup runs. |

`c4e2b8a17d30` also inserts permission `mfg.backup` (id 11) and role `mfg_backup`. That permission is not granted to `mfg_admin`. `mfg.admin` still implies the other manufacturing permissions and does not imply backup access.

Tables added by `c4e2b8a17d30`:

- `mfg_provider_connections` — one row per purpose (`manufacturing` or `backup`). Refresh tokens are stored as AES-GCM ciphertext.
- `mfg_provider_roots` — permitted manufacturing folders.
- `mfg_oauth_states` — single-use PKCE state, 15 minutes, bound to the signed-in user.
- `mfg_storage_policy` — singleton. Stays `local` until manufacturing Dropbox is connected and at least one root exists.
- `mfg_remote_files` — stable Dropbox id, path, rev, and content hash for a file version. Deleting the website row does not delete the Dropbox file.
- `mfg_sync_runs`
- `mfg_backup_runs` — recovery point, kind, size, plaintext SHA-256, Dropbox content hash, verification, and error text.

The API directory and Alembic directory are bind-mounted into `hoodoo_api`. A restart of that container would apply both pending revisions to the live database. Do not restart it until the controlled procedure below is approved.

## Exact Dropbox application settings

Create two scoped apps in the [Dropbox App Console](https://www.dropbox.com/developers/apps). Leave both apps in Development while only the owner account will authorize them.

### 1. Hoodoo Manufacturing

| Setting | Value |
| --- | --- |
| API | Scoped access |
| Access type | Full Dropbox |
| Name | Hoodoo Manufacturing |
| Redirect URI | `https://www.hoodooak.com/api/mfg/dropbox/manufacturing/callback` |
| Permissions | `account_info.read`, `files.metadata.read`, `files.metadata.write`, `files.content.read`, `files.content.write` |
| Sharing permissions | None |
| Token type | Offline refresh tokens. The authorize request sends `token_access_type=offline` and PKCE S256. |

This app is used to browse existing folders, choose manufacturing roots, link files, and upload new manufacturing files. It can see the folders the owner selects. Every file operation is rejected unless the path is inside a configured root.

### 2. Hoodoo Backups

| Setting | Value |
| --- | --- |
| API | Scoped access |
| Access type | App folder |
| Name | Hoodoo Backups |
| Redirect URI | `https://www.hoodooak.com/api/mfg/dropbox/backups/callback` |
| Permissions | `account_info.read`, `files.metadata.read`, `files.metadata.write`, `files.content.read`, `files.content.write` |
| Sharing permissions | None |
| Token type | Offline refresh tokens, same PKCE flow. |

This app can only see its own App folder. Backup generations are uploaded there. It is a separate authorization from the manufacturing app.

Do not enable `sharing.write`, `sharing.read`, or any public-link permission on either app.

## Required OAuth callback URLs

Register these exactly, including `www` and `https`:

- `https://www.hoodooak.com/api/mfg/dropbox/manufacturing/callback`
- `https://www.hoodooak.com/api/mfg/dropbox/backups/callback`

The default redirect base is `https://www.hoodooak.com`. Override it only with `MFG_DROPBOX_REDIRECT_BASE` if the public hostname changes. The callback requires the same browser session that started the authorization. Access tokens stay in process memory. Refresh tokens are encrypted with the key in `MFG_TOKEN_KEY_FILE` and are not returned by any API response.

## Secure credential configuration

Run this on the VPS, in a private terminal, after both Dropbox apps exist and the callback URLs are saved in the console:

```sh
/home/ubuntu/projects/hoodoo/ops/configure-manufacturing-dropbox.sh
```

The script:

1. Creates `/home/ubuntu/hoodoo-secrets/` with mode 0700.
2. Generates `mfg-token.key` and `backup.key` (32 random bytes each) if they are missing.
3. Prints the backup recovery key once, as URL-safe Base64. Write it down and store it offline. It is not shown again. Do not put it in Dropbox, email, Git, or the VPS notes that sync anywhere.
4. Prompts for the four app values (manufacturing key, manufacturing secret, backup key, backup secret) with secrets hidden.
5. Writes `/home/ubuntu/hoodoo-secrets/manufacturing.env` mode 0600.

That env file is listed in `.gitignore` (`/hoodoo-secrets/` and `*.hbak`). The script does not restart the API and does not enable timers.

The web process will not see those variables until a future, approved restart loads the env file. Do not paste the secrets into `docker-compose.yml` or `.env`.

## Manufacturing storage behavior

- Default provider remains local until the manufacturing Dropbox account is connected and at least one root is saved. Disconnect returns the default to local and clears the stored refresh token. Roots and website file rows remain. Dropbox files are not deleted.
- Browse and root selection use an unrestricted client so the first root can be chosen. After roots exist, list, link, upload, download, and sync reject paths outside those roots, including `..` and `id:` paths.
- Linking an existing file records its Dropbox id, path, rev, and content hash and streams the bytes only long enough to compute SHA-256. The bytes are not copied into local storage until the version is approved.
- Recursive folder import, category, tags, and description are stored on the manufacturing file records.
- The same Dropbox id with a new path and the same content hash is treated as a rename or move.
- A new content hash or rev on a draft updates that draft. A new content hash on a file that already has an approved version creates a new draft and leaves the approved row unchanged.
- Approval downloads the pinned Dropbox rev and writes a local content-addressed archive. The archive checksum must match before approval finishes. Dropbox revision history is not the only copy of an approved file.
- Download serves the local archive when it exists. Otherwise it streams the pinned Dropbox rev to an authorized user.
- Uploads larger than one chunk use Dropbox upload sessions. The default chunk is 8 MiB.
- Removing a website association deletes the manufacturing link only. The test asserts that no Dropbox delete call is made. Dropbox delete is limited to backup generation names that start with `HAK-`.
- Manual sync is `POST /api/mfg/dropbox/sync`. The hourly timer unit is `ops/systemd/hoodoo-mfg-sync.timer`. It is not enabled.
- Missing and deleted remote files are flagged on the remote row and shown in Settings. They are not silently dropped.

## Backup service configuration

The backup command is independent of uvicorn:

```sh
python -m app.backup.cli database|website|manufacturing|verify|restore
```

On this host, the systemd units call `ops/run-hoodoo-backup.sh`, which runs that module inside `hoodoo-api:latest` with the repository mounted. It does not restart `hoodoo_api`. The wrapper is aimed at the live database URL and must not be run until deployment is approved.

Prepared schedule, America/Anchorage. None of these timers are installed or enabled:

| Timer | When | Job |
| --- | --- | --- |
| `hoodoo-backup-database.timer` | Daily 02:00 | PostgreSQL custom-format dump. Writes the recovery-point marker. |
| `hoodoo-backup-website.timer` | Daily 02:30 | Repository archive plus the nginx site file, if present. |
| `hoodoo-backup-manufacturing.timer` | Daily 03:00 | Local manufacturing files and the approved-file index. |
| `hoodoo-backup-verify.timer` | Daily 03:20 | Confirms the three archives share one recovery point and that uploaded size and Dropbox content hash match. |
| `hoodoo-backup-restore.timer` | Sunday 04:00 | Decrypts the database archive in a temp file, checks plaintext SHA-256, then deletes the temp file. |
| `hoodoo-mfg-sync.timer` | Hourly | Manufacturing metadata sync. |

A recovery point looks like `HAK-YYYYMMDDTHHMMSS`. The database job creates it. Website, manufacturing, verify, and restore reuse it, so the database dump and the file archives from that night belong together.

Each archive is encrypted with AES-256-GCM before upload (header `HOODOOBAK1`, 1 MiB chunks). The upload is checked with Dropbox's content hash and the byte size. Local plaintext and ciphertext are removed only after that check succeeds. A SHA-256 manifest of the plaintext is stored in `mfg_backup_runs`. Overlapping runs take a non-blocking file lock; a second run exits without starting another job.

Retention keeps verified generations only: the last 7 daily points, the last 4 Sunday points, and the last 3 distinct months. Unverified generations and the newest verified generation are kept. Nothing is deleted unless a newer verified generation exists and at least two verified generations are present.

Website archives skip `.env`, `.git`, virtualenvs, caches, `node_modules`, `mfg-storage`, `hoodoo-secrets`, `incoming`, and `.pyc` files. Local manufacturing bytes are in the separate manufacturing archive, not in the website archive.

Database dumps require `pg_dump` on the command path used by the backup container. The current API image does not include it. There is no fallback that runs `docker exec` against `hoodoo_db`.

## Backup and restore procedure

Backup, after the owner has approved deployment and the backup Dropbox app is connected:

1. Confirm `/home/ubuntu/hoodoo-secrets/backup.key` exists on the VPS and a copy of that key is offline, away from Dropbox and this machine.
2. Install PostgreSQL client tools so `pg_dump` is available to the backup command.
3. Run database, then website, then manufacturing, then verify. The Settings **Run backup** button does those four steps in that order. **Verify** runs verification alone.
4. Confirm Settings shows succeeded database, website, and manufacturing rows, matching sizes, and integrity `passed`.
5. On Sunday, or on demand with kind `restore`, the service downloads the encrypted database archive, decrypts it, compares the plaintext SHA-256 with the manifest, and deletes the temporary plaintext.

Restore onto a replacement machine, not onto the live database until a restore window is approved:

1. Install the offline backup key at the path in `MFG_BACKUP_KEY_FILE`.
2. Download the three `HAK-…` objects for one recovery point from the Hoodoo Backups app folder: `database.hbak`, `website.hbak`, and `manufacturing.hbak`.
3. Decrypt with the backup tool's AES-GCM reader. Reject the file if the plaintext SHA-256 does not match `mfg_backup_runs.sha256` for that recovery point.
4. Restore the database with `pg_restore` into an empty database. Confirm `alembic_version` and a sample of manufacturing file rows before pointing the site at it.
5. Unpack the manufacturing archive into the private storage root. Approved files are addressed by their SHA-256 storage key.
6. Unpack the website archive only after reviewing it. Do not copy `.env` from Dropbox; secrets were excluded and the backup key must come from the offline copy.

## Administration interface

Manufacturing Settings is at `/manufacturing`, visible to `mfg.admin` or `mfg.backup`.

Storage providers, for `mfg.admin`, shows connection, account, roots, default provider, quota, last sync, files linked, pending draft revisions, missing files, errors, and the manufacturing callback URL. Controls: connect, disconnect, synchronize, and save a root.

Backup management, for `mfg.backup` only, shows connection, last success, next scheduled times, database, website, and manufacturing status and sizes, integrity, last restore verification, retention counts, errors, and the backup callback URL. Controls: connect backup Dropbox, run backup, and verify.

A manufacturing administrator without `mfg.backup` receives 404 for backup settings. A backup operator without manufacturing admin does not get storage-provider controls. API responses contain account labels and status, not refresh tokens, app secrets, or encryption keys.

The browser tool could not open `127.0.0.1` (it returned a Chrome network error). On a throwaway server bound to port 18080 and the disposable database, the settings page returned 200 for a signed-in staff session, `/manufacturing/app.js` contained both settings panels, and both settings endpoints returned the callback URLs above with no secrets. That throwaway server and the disposable database container were stopped afterward. The live site on port 8004 was not used for this check.

## Automated test results

Command, against disposable Postgres on `127.0.0.1:5437` only:

```sh
python -m pytest tests/test_mfg_phase1.py tests/test_mfg_dropbox.py -q --tb=line
```

Result: **12 passed**, 3 existing deprecation warnings, 13.47 seconds. Dropbox HTTP was mocked. The disposable schema was empty at the start of that run. The tests cover path and root rejection, chunked upload, OAuth callback without leaking the refresh token, link, rename detection, approval archive, new draft after a content change, unlink without a Dropbox delete, backup encrypt/upload/verify/restore, overlapping-job lock, retention, and the split between `mfg.admin` and `mfg.backup`.

The manual backup API test calls kind `verify` with no encryption key and expects HTTP 409. It does not dump a database.

## Remaining security and deployment issues

- Both pending Alembic revisions will apply to production if `hoodoo_api` restarts, because the code is bind-mounted and startup runs migrations.
- The public nginx `client_max_body_size` is still 50 MB. Chunked Dropbox uploads cannot accept a larger browser upload until that limit is raised in an approved nginx change.
- `pg_dump` is not installed in `hoodoo-api:latest`. A database backup cannot succeed until the client tools are added to the image or the host path used by the wrapper.
- `ops/run-hoodoo-backup.sh` points at the live database. Running it, or clicking **Run backup** after the new code is live and the key is configured, will dump production. That is the intended backup, and it should wait for an approved window.
- The operational backup key remains on the VPS so the timers can encrypt. The offline copy is the copy that survives loss of the VPS and loss of Dropbox. Losing both the VPS key and the offline copy makes existing archives unreadable.
- Large linked files are read into memory while their SHA-256 is computed. Upload of new files is chunked. Very large CLO or video links will need a later streaming hash before they are practical.
- Host Python does not have the application dependencies. The timer units use the API image for that reason. Enabling them before the image can see `pg_dump` and the secrets directory will fail closed.
- Settings retention counts shown in the API are summary counts. The delete decision is made by `backend/app/backup/retention.py`, which keeps unverified generations and requires a newer verified generation.
- The disposable test database keeps rows between runs. A second run of the Phase 1 upload test against a dirty schema reports the sample PNG as a duplicate. The reported 12-pass run started from an empty schema.

## Owner actions required

1. Create the two Dropbox apps with the settings and callback URLs in this report.
2. Run `ops/configure-manufacturing-dropbox.sh` in a private terminal.
3. Write the printed backup key on paper or into an offline password store. Confirm it is not in Dropbox and not in Git.
4. Approve a deployment window before any restart, migration, timer install, or nginx edit.
5. After deployment, sign in as the manufacturing owner, connect Hoodoo Manufacturing, choose the existing manufacturing folders, and connect Hoodoo Backups from Settings. The owner account configured by `MFG_OWNER_EMAIL` receives both `mfg_admin` and `mfg_backup` when bootstrap runs. Other shop admins do not.
6. Run one manual backup and one verification before enabling the timers.
7. Install and enable the systemd units only after that verification succeeds.

## Controlled deployment procedure

Do not perform this procedure until it is explicitly approved.

1. Take a manual database dump with `pg_dump` and store it outside Dropbox and outside the web root. This is the rollback copy for the migration itself.
2. Confirm Git status. Leave the unrelated embroidery, screen-print, and 3D files untouched.
3. Add `postgresql-client` to the API image, or install `pg_dump` where `ops/run-hoodoo-backup.sh` can see it. Rebuild the image only when ready to recreate the container.
4. Load `/home/ubuntu/hoodoo-secrets/manufacturing.env` into the API process without committing it. Recreate `hoodoo_api` so startup applies `b7c1a9e04d21` and then `c4e2b8a17d30`.
5. Confirm `alembic_version` is `c4e2b8a17d30`, the shop home page still returns 200, and manufacturing Settings opens for the owner.
6. Connect both Dropbox apps. Select manufacturing roots. Confirm a small file links and an approved version gains a local archive.
7. Run database, website, manufacturing, and verify once. Confirm the three archives share one `HAK-` recovery point and verification passed.
8. Copy the unit files into `/etc/systemd/system/`, then `systemctl enable --now` the timers. Do this only after step 7.
9. If migration or startup fails, restore the pre-change dump into a replacement database and point the previous image back at it. Do not drop the live database to retry.

This implementation stops here. Production is still on Alembic `f9b8ce54fd23`, and `hoodoo_api` is still the process that started on 2026-09-21.
