#!/bin/sh
# Browser acceptance: rendered Forge pages, no permanent loading placeholder, no SyntaxError.
set -eu
BASE="${SMOKE_BASE_URL:-http://127.0.0.1:8004}"
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
TEST_DIR="$ROOT/backend/tests"
COOKIE=/tmp/forge-browser-cookies.txt
rm -f "$COOKIE"
fail() { echo "BROWSER SMOKE FAIL: $*"; exit 1; }

EMAIL=$(docker exec hoodoo_api printenv BOOTSTRAP_STAFF_EMAIL 2>/dev/null || true)
USER_NAME=$(docker exec hoodoo_api printenv BOOTSTRAP_STAFF_USERNAME 2>/dev/null || true)
PASS=$(docker exec hoodoo_api printenv BOOTSTRAP_STAFF_PASSWORD 2>/dev/null || true)
LOGIN_ID="${EMAIL:-$USER_NAME}"
[ -n "$LOGIN_ID" ] && [ -n "$PASS" ] || fail "bootstrap staff credentials unavailable"

command -v npm >/dev/null || fail "npm required for browser smoke"
command -v node >/dev/null || fail "node required"

TOKEN=$(curl -sS -m 15 -c "$COOKIE" -X POST "$BASE/api/auth/token" \
  -H "Content-Type: application/x-www-form-urlencoded" \
  --data-urlencode "username=$LOGIN_ID" \
  --data-urlencode "password=$PASS" \
  | python3 -c "import json,sys; print(json.load(sys.stdin).get('access_token',''))")
[ -n "$TOKEN" ] || fail "login failed"

if [ ! -d "$TEST_DIR/node_modules/playwright" ]; then
  echo "browser smoke: installing playwright (first run)"
  (cd "$TEST_DIR" && npm install --no-audit --no-fund 2>&1 | tail -3)
  (cd "$TEST_DIR" && npx playwright install chromium 2>&1 | tail -3)
fi

export FORGE_SMOKE_BASE="$BASE"
export FORGE_SMOKE_LOGIN="$LOGIN_ID"
export FORGE_SMOKE_PASSWORD="$PASS"
export FORGE_SMOKE_LOAD_MS="${FORGE_SMOKE_LOAD_MS:-25000}"
node "$TEST_DIR/forge_command.browser.cjs"