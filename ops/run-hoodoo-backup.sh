#!/bin/sh
# Run one backup job. The database dump is taken on the host, where Docker can reach hoodoo_db.
set -eu
if [ ! -f /home/ubuntu/hoodoo-secrets/manufacturing.env ]; then
  echo "Run ops/configure-manufacturing-dropbox.sh first" >&2
  exit 1
fi
kind="${1:-}"
work=/var/lib/hoodoo/backup-work
mkdir -p "$work"
prepared=""
if [ "$kind" = "database" ]; then
  docker exec hoodoo_db pg_dump -U hoodoo -Fc hoodoo > "$work/prepared-database.dump"
  prepared="-e MFG_PREPARED_DATABASE_DUMP=$work/prepared-database.dump"
fi
if [ -z "${HOODOO_DB_PASSWORD:-}" ]; then
  HOODOO_DB_PASSWORD=$(grep '^HOODOO_DB_PASSWORD=' /home/ubuntu/hoodoo-secrets/manufacturing.env | cut -d= -f2-)
fi
# shellcheck disable=SC2086
exec docker run --rm --network host \
  -v /home/ubuntu/projects/hoodoo:/repo \
  -v /home/ubuntu/hoodoo-secrets:/home/ubuntu/hoodoo-secrets:ro \
  -v /home/ubuntu/hoodoo-mfg-store:/var/lib/hoodoo/mfg:ro \
  -v "$work:$work" \
  -v /etc/nginx/sites-available/hoodooak.com:/nginx/hoodooak.com:ro \
  --env-file /home/ubuntu/hoodoo-secrets/manufacturing.env \
  -e REPO_ROOT=/repo \
  -e DATABASE_URL=postgresql+psycopg://hoodoo:${HOODOO_DB_PASSWORD}@127.0.0.1:5435/hoodoo \
  -e MFG_STORAGE_ROOT=/var/lib/hoodoo/mfg \
  -e MFG_BACKUP_WORK_DIR="$work" \
  -e MFG_NGINX_CONFIG=/nginx/hoodooak.com \
  $prepared \
  -w /repo/backend \
  hoodoo-api:latest python -m app.backup.cli "$@"
