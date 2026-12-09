#!/bin/sh
# Post-deploy Forge smoke: auth, bounded APIs, JS syntax, staff HTML shell. Fails deploy on timeout/error.
set -eu
BASE="${SMOKE_BASE_URL:-http://127.0.0.1:8004}"
COOKIE=/tmp/forge-smoke-cookies.txt
rm -f "$COOKIE"
fail() { echo "SMOKE FAIL: $*"; exit 1; }

EMAIL=$(docker exec hoodoo_api printenv BOOTSTRAP_STAFF_EMAIL 2>/dev/null || true)
USER_NAME=$(docker exec hoodoo_api printenv BOOTSTRAP_STAFF_USERNAME 2>/dev/null || true)
PASS=$(docker exec hoodoo_api printenv BOOTSTRAP_STAFF_PASSWORD 2>/dev/null || true)
LOGIN_ID="${EMAIL:-$USER_NAME}"
[ -n "$LOGIN_ID" ] && [ -n "$PASS" ] || fail "bootstrap staff credentials unavailable in hoodoo_api container"

command -v node >/dev/null || fail "node required for smoke checks"
command -v curl >/dev/null || fail "curl required"

echo "smoke: login"
TOKEN=$(curl -sS -m 15 -c "$COOKIE" -X POST "$BASE/api/auth/token" \
  -H "Content-Type: application/x-www-form-urlencoded" \
  --data-urlencode "username=$LOGIN_ID" \
  --data-urlencode "password=$PASS" \
  | python3 -c "import json,sys; print(json.load(sys.stdin).get('access_token',''))")
[ -n "$TOKEN" ] || fail "login did not return access_token"

auth_h="Authorization: Bearer $TOKEN"

echo "smoke: auth/me"
curl -sS -m 8 -H "$auth_h" -b "$COOKIE" -c "$COOKIE" "$BASE/api/auth/me" | python3 -c "import json,sys; d=json.load(sys.stdin); assert d.get('email') or d.get('username'), d" || fail "/api/auth/me"

for ep in /api/v1/forge/home /api/mfg/me; do
  code=$(curl -sS -m 12 -o /tmp/smoke.json -w "%{http_code}" -H "$auth_h" -b "$COOKIE" "$BASE$ep")
  [ "$code" = "200" ] || fail "$ep returned $code"
  echo "smoke ok $ep"
done

code=$(curl -sS -m 20 -o /tmp/smoke-overview.json -w "%{http_code}" -H "$auth_h" -b "$COOKIE" "$BASE/api/v1/forge/command/overview")
[ "$code" = "200" ] || fail "overview returned $code"
python3 -c "import json; d=json.load(open('/tmp/smoke-overview.json')); assert 'session' in d and 'notifications' in d"

for path in /forge /forge/products /forge/command; do
  html=$(curl -sS -m 12 -H "$auth_h" -b "$COOKIE" "$BASE$path")
  if echo "$html" | grep -q 'forge/north/static'; then
    echo "$html" | grep -q 'north/static/js/forge.js' || fail "$path missing north/static/js/forge.js"
  else
    echo "$html" | grep -q 'hf-main' || fail "$path missing hf-main"
    echo "$html" | grep -q 'shell.js' || fail "$path missing shell.js"
  fi
  echo "smoke html $path"
done
mon=$(curl -sS -m 12 -H "$auth_h" -b "$COOKIE" "$BASE/forge/monitor")
if echo "$mon" | grep -q 'forge/north/static'; then
  echo "$mon" | grep -q 'north/static/js/forge.js' || fail "/forge/monitor missing north/static/js/forge.js"
else
  echo "$mon" | grep -q 'id="panel"' || fail "/forge/monitor missing panel"
  echo "$mon" | grep -q 'monitor/app.js' || fail "/forge/monitor missing app.js"
fi
echo "smoke html /forge/monitor"

for js in command-center.js command-center-status.js shell.js; do
  curl -sS -m 8 -H "$auth_h" -o "/tmp/smoke-$js" "$BASE/forge/$js"
  node --check "/tmp/smoke-$js" || fail "invalid JS served: $js"
  echo "smoke js $js"
done

LOCKS=$(docker exec hoodoo_db psql -U hoodoo -d hoodoo -tAc "SELECT count(*) FROM pg_stat_activity WHERE datname='hoodoo' AND wait_event_type='Lock';" 2>/dev/null || echo 0)
[ "${LOCKS:-0}" -lt 5 ] || fail "postgres lock waits elevated: $LOCKS"

echo "SMOKE OK"