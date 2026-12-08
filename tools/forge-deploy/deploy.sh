#!/bin/sh
# Routine Hoodoo Forge deployment with backup, health checks and automatic rollback.
# usage: tools/forge-deploy/deploy.sh <branch> [--dev-repo ../hoodoo-p17]
set -u
BRANCH="${1:?branch}"
PROD=/home/ubuntu/projects/hoodoo
DEV="${DEV_REPO:-/home/ubuntu/projects/hoodoo-p17}"
LABEL="deploy-$(date -u +%Y%m%dT%H%M%S)"
B=/home/ubuntu/hoodoo-backups/$LABEL
LOG=/var/lib/hoodoo/mfg/forge-command
cd "$PROD" || exit 2
PREV=$(git rev-parse HEAD)
fail() { echo "FAIL: $*"; exit 1; }

# 1-2. production state and active assignments
[ -z "$(git status --porcelain)" ] || fail "production checkout is dirty"
docker exec -i hoodoo_api python - <<'PY' || fail "an assignment is running; not deploying now"
import json, glob, sys
bad = []
for f in glob.glob("/var/lib/hoodoo/mfg/forge-command/cursor-runs/*.json"):
    if json.load(open(f)).get("stage") not in ("completed", "failed", "timed_out", "cancelled", "startup_failed", "refused"):
        bad.append(f)
sys.exit(1 if bad else 0)
PY
# 3-4. backups and previous commit
mkdir -p "$B"
docker exec hoodoo_db sh -c 'pg_dump -U "${POSTGRES_USER:-hoodoo}" -Fc "${POSTGRES_DB:-hoodoo}"' > "$B/db-pre.dump" || fail "database backup failed"
[ -s "$B/db-pre.dump" ] || fail "empty database backup"
docker cp hoodoo_api:$LOG "$B/state-pre" || fail "state backup failed"
echo "$PREV" > "$B/prev-commit"; cp backend/app/BUILD_COMMIT "$B/prev-BUILD_COMMIT"
# 6. migration compatibility: report any alembic change in the range
git fetch -q "$DEV" "$BRANCH" || fail "fetch"
if git diff --name-only HEAD FETCH_HEAD | grep -q 'alembic/versions'; then
  echo "NOTE: migrations in range; reviewed as non-destructive before deploy is required"
  git diff HEAD FETCH_HEAD -- backend/alembic/versions | grep -iE '^\+.*(drop_table|drop_column|DROP TABLE|DROP COLUMN|TRUNCATE|DELETE FROM)' && fail "destructive migration needs owner approval"
fi

rollback() {
  echo "ROLLING BACK to $PREV"
  git reset -q --hard "$PREV"
  cp "$B/prev-BUILD_COMMIT" backend/app/BUILD_COMMIT
  docker compose up -d --no-deps --force-recreate api 2>&1 | tail -1
  sudo systemctl restart forge-command-bridge forge-command-runner || true
  fail "deployment rolled back; backups in $B"
}

VALIDATE_JS="$DEV/tools/forge-deploy/validate-javascript.sh"
[ -x "$VALIDATE_JS" ] || VALIDATE_JS="$(dirname "$0")/validate-javascript.sh"
[ -x "$VALIDATE_JS" ] && "$VALIDATE_JS" "$DEV" || fail "javascript syntax validation failed (pre-deploy)"

START=$(date -u +%Y-%m-%dT%H:%M:%S)
git merge -q --ff-only FETCH_HEAD || fail "not a fast-forward"
"$VALIDATE_JS" "$PROD" || fail "javascript syntax validation failed (merged tree)"
NEW=$(git rev-parse HEAD)
printf '%s %s\n' "$NEW" "$(date -u +%Y-%m-%dT%H:%M:%SZ)" > backend/app/BUILD_COMMIT
docker compose up -d --no-deps --force-recreate api 2>&1 | tail -1
[ -f /tmp/dbx/fetch.py ] && docker cp /tmp/dbx/fetch.py hoodoo_api:/tmp/fetch.py
sudo systemctl restart forge-command-bridge forge-command-runner || true

# health: API answers, bridge ticks, services active
ok=0
for i in 1 2 3 4 5 6 7 8 9 10 11 12; do
  sleep 10
  code=$(curl -s -o /dev/null -w '%{http_code}' http://127.0.0.1:8004/api/v1/forge/command/status-document)
  if [ "$code" = 401 ] && systemctl is-active --quiet forge-command-bridge && systemctl is-active --quiet forge-command-runner \
     && docker exec hoodoo_api tail -n 5 $LOG/bridge.log | grep 'tick status=' | awk -v s="$START" '$1 > s {f=1} END {exit !f}'; then ok=1; break; fi
done
[ "$ok" = 1 ] || rollback
SMOKE="$(dirname "$0")/smoke-forge.sh"
[ -x "$SMOKE" ] && "$SMOKE" || fail "production smoke checks failed"
BROWSER_SMOKE="$(dirname "$0")/smoke-forge-browser.sh"
[ -x "$BROWSER_SMOKE" ] && "$BROWSER_SMOKE" || fail "browser smoke checks failed"
for jsfile in command-center.js command-center-status.js shell.js infrastructure.js; do
  docker cp "hoodoo_api:/app/app/templates/forge/$jsfile" "/tmp/forge-verify-$jsfile" || rollback
  node --check "/tmp/forge-verify-$jsfile" || fail "running container serves invalid JavaScript: $jsfile"
done
HEADSHA=$(git rev-parse HEAD)
# release consistency: git HEAD == BUILD_COMMIT file == the file the running container sees == published status document
FILE_SHA=$(cut -d' ' -f1 backend/app/BUILD_COMMIT)
RUN_SHA=$(docker exec hoodoo_api cut -d' ' -f1 /app/app/BUILD_COMMIT 2>/dev/null)
[ "$HEADSHA" = "$FILE_SHA" ] && [ "$HEADSHA" = "$RUN_SHA" ] || { echo "WARN: release mismatch head=$HEADSHA file=$FILE_SHA running=$RUN_SHA"; RC=3; }
PUB=""
for i in 1 2 3 4 5 6; do
  PUB=$(docker exec -w /app -e PYTHONPATH=/app hoodoo_api python /tmp/fetch.py get "/Hoodoo Forge/Forge Command/Status/forge-command-status.json" 2>/dev/null | python3 -c "import json,sys;d=json.load(sys.stdin);print(d['deployment']['commit'], d['updated_at'])" 2>/dev/null)
  [ "${PUB%% *}" = "$HEADSHA" ] && break
  sleep 10
done
[ "${PUB%% *}" = "$HEADSHA" ] || { echo "WARN: published status commit '${PUB%% *}' != running $HEADSHA"; RC=3; }
# fresh heartbeats after the restart: the Cursor/bridge heartbeat and the VPS monitor agent
HB=$(docker exec -i hoodoo_api python - "$START" <<'PY'
import json, sys
from datetime import datetime, timezone
start = datetime.fromisoformat(sys.argv[1]).replace(tzinfo=timezone.utc)
out = []
try:
    d = json.load(open("/var/lib/hoodoo/mfg/forge-command/cursor-heartbeat.json"))
    t = datetime.fromisoformat(str(d.get("at") or d.get("updated") or "").replace("Z", "+00:00"))
    out.append("bridge:" + ("fresh" if t >= start else "stale"))
except Exception:
    out.append("bridge:unknown")
from app.database import SessionLocal
import app.models
from app.forge.models import ForgeAgent
db = SessionLocal()
a = db.query(ForgeAgent).filter(ForgeAgent.agent_id == "forge-agent-hoodoo-forge").first()
t = a.last_seen_at if a else None
if t is not None and t.tzinfo is None:
    t = t.replace(tzinfo=timezone.utc)
out.append("vps-monitor:" + ("fresh" if t and t >= start else "stale"))
print(" ".join(out))
PY
)
echo "heartbeats: $HB"
case "$HB" in *stale*|*unknown*) echo "WARN: a heartbeat is not fresh yet"; RC=3;; esac
echo "deployed $HEADSHA previous $PREV backups $B"
exit ${RC:-0}
