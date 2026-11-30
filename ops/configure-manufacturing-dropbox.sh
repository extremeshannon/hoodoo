#!/bin/sh
# Interactive setup for the owner. Writes keys outside the git checkout.
# Do not run this until Dropbox has issued the two application keys.
set -eu
SECRETS=/home/ubuntu/hoodoo-secrets
umask 077
mkdir -p "$SECRETS"
if [ ! -f "$SECRETS/mfg-token.key" ]; then
  python3 -c 'import os; open("/home/ubuntu/hoodoo-secrets/mfg-token.key","wb").write(os.urandom(32))'
fi
if [ ! -f "$SECRETS/backup.key" ]; then
  python3 -c 'import os; open("/home/ubuntu/hoodoo-secrets/backup.key","wb").write(os.urandom(32))'
  echo "Write down the backup recovery key and store it offline. It is not shown again and must not be uploaded to Dropbox."
  python3 -c 'import base64; print(base64.urlsafe_b64encode(open("/home/ubuntu/hoodoo-secrets/backup.key","rb").read()).decode())'
fi
chmod 600 "$SECRETS/mfg-token.key" "$SECRETS/backup.key"
printf "Manufacturing app key: "
read -r MFG_KEY
printf "Manufacturing app secret: "
stty -echo
read -r MFG_SECRET
stty echo
printf "\nBackup app key: "
read -r BAK_KEY
printf "Backup app secret: "
stty -echo
read -r BAK_SECRET
stty echo
printf "\n"
umask 077
cat > "$SECRETS/manufacturing.env" <<EOF
MFG_DROPBOX_APP_KEY=$MFG_KEY
MFG_DROPBOX_APP_SECRET=$MFG_SECRET
MFG_BACKUP_DROPBOX_APP_KEY=$BAK_KEY
MFG_BACKUP_DROPBOX_APP_SECRET=$BAK_SECRET
MFG_DROPBOX_REDIRECT_BASE=https://www.hoodooak.com
MFG_TOKEN_KEY_FILE=$SECRETS/mfg-token.key
MFG_BACKUP_KEY_FILE=$SECRETS/backup.key
MFG_BACKUP_WORK_DIR=/var/lib/hoodoo/backup-work
MFG_STORAGE_ROOT=/var/lib/hoodoo/mfg
EOF
chmod 600 "$SECRETS/manufacturing.env"
echo "Saved $SECRETS/manufacturing.env"
echo "Register these callback URLs in the Dropbox console before connecting:"
echo "https://www.hoodooak.com/api/mfg/dropbox/manufacturing/callback"
echo "https://www.hoodooak.com/api/mfg/dropbox/backups/callback"
echo "This script does not restart the API and does not enable timers."
