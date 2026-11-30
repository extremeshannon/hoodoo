# Backup and disaster recovery

Written 30 November 2026. The recovery key is not in this file.

## Where the key is

The key file is outside git at `/home/ubuntu/hoodoo-secrets/backup.key`. Mode 600. Fingerprint `1b2154d6bc1182a6`. Offline copies are still unconfirmed. To make a copy, the owner runs `ops/export-backup-recovery-key.sh`, stores the printed line in a password manager and on an encrypted USB, then clears the terminal. Do not commit the line.

## Verified generation

`HAK-20261130T123812` has verified database, website, configuration, and manufacturing archives. That is the complete recovery point from the Phase 6–10 deploy.

`HAK-20261130T124956` has a succeeded database archive only. It is not a complete generation. Do not use it as the only rollback copy.

## Restore outline

1. Download the encrypted database archive for a verified generation with the backup Dropbox app.
2. Decrypt it on the server with the recovery key. Do not leave the plaintext dump in `/tmp` or in the API container.
3. Restore into a new Postgres container. Do not restore over `hoodoo_db`.
4. Point a replacement API at that database only after the owner agrees.
5. Confirm Alembic, the 17 shop products, and the shop inventory sum before serving traffic.

## What a backup does not include

The recovery key. Live Stripe or carrier credentials, because none are configured. Uncommitted embroidery, screen-print, and 3D files are in the website archive only if that archive was taken after those files existed. The verified generation `HAK-20261130T123812` was taken before phases 11–15 and includes the production tree as it was at that time.

## Rollback of phases 11–15

Those migrations are not on production. Rollback today is to leave the running API and `hoodoo_db` alone. After a future deploy, use the pre-deploy verified generation. Do not downgrade the populated database.
