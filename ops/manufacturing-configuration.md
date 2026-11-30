# Manufacturing configuration

These files live on the server and are not in git.

| File | Purpose |
|---|---|
| `/home/ubuntu/hoodoo-secrets/manufacturing.env` | Dropbox app key and secret for each app, redirect base, and the paths of the two key files. Mode 600. |
| `/home/ubuntu/hoodoo-secrets/mfg-token.key` | 32-byte key that encrypts Dropbox refresh tokens. Mode 600. |
| `/home/ubuntu/hoodoo-secrets/backup.key` | 32-byte backup recovery key. Mode 600. Keep a second copy on an encrypted USB drive and in a password manager. |
| `/home/ubuntu/hoodoo-secrets/backup-refresh.bin` | Encrypted backup refresh token used before the database tables exist. |
| `/home/ubuntu/hoodoo-secrets/manufacturing-refresh.bin` | Encrypted manufacturing refresh token used before the database tables exist. |
| `/home/ubuntu/hoodoo-mfg-store` | Local copies of approved manufacturing files. Mounted at `/var/lib/hoodoo/mfg`. |

`ops/configure-manufacturing-dropbox.sh` creates the secret directory and asks for the four Dropbox credentials without echoing them. `ops/export-backup-recovery-key.sh` prints the recovery key once in the terminal that runs it.

The API container reads `manufacturing.env`. Nginx on the host allows uploads up to 2048 MB for `www.hoodooak.com`. Backup timers are the `hoodoo-backup-*.timer` units in `ops/systemd`, installed under `/etc/systemd/system`, running as the `ubuntu` user.

A clean checkout does not contain customer files, refresh tokens, or the recovery key. Connecting Dropbox again requires the apps already created in the Dropbox console and the secret files above.
