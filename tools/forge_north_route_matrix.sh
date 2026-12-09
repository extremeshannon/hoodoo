#!/usr/bin/env bash
# HTTP smoke matrix for North UI routes (staff session cookie).
set -euo pipefail
BASE="${1:-http://127.0.0.1:8004}"
EMAIL="${FORGE_SHOOT_EMAIL:-}"
PASS="${FORGE_SHOOT_PASSWORD:-}"
if [[ -z "$EMAIL" || -z "$PASS" ]]; then
  EMAIL=$(docker exec hoodoo_api printenv BOOTSTRAP_STAFF_EMAIL 2>/dev/null || true)
  PASS=$(docker exec hoodoo_api printenv BOOTSTRAP_STAFF_PASSWORD 2>/dev/null || true)
fi
[[ -n "$EMAIL" && -n "$PASS" ]] || { echo "Set FORGE_SHOOT_EMAIL/PASSWORD or run with hoodoo_api"; exit 1; }
COOKIE=$(mktemp)
trap 'rm -f "$COOKIE"' EXIT
curl -sS -c "$COOKIE" -b "$COOKIE" -X POST "$BASE/api/auth/token" \
  -H "Content-Type: application/x-www-form-urlencoded" \
  --data-urlencode "username=$EMAIL" --data-urlencode "password=$PASS" >/dev/null
paths=(
  /forge
  /forge/products
  /forge/products/UPC-100
  /forge/materials
  /forge/orders
  /forge/orders/new
  /forge/orders/HF-10458
  /forge/approvals
  /forge/production
  /forge/inventory
  /forge/purchasing
  /forge/customers
  /forge/customers/C-0017
  /forge/customers/C-0017/branding
  /forge/equipment
  /forge/equipment/maintenance
  /forge/quality
  /forge/quality/defects
  /forge/documents
  /forge/documents/explorer
  /forge/financials
  /forge/financials/quotes
  /forge/monitor
  /forge/monitor/agents
  /forge/command
  /forge/reports
  /forge/reports/builder
)
fail=0
for p in "${paths[@]}"; do
  body=$(mktemp)
  code=$(curl -sS -b "$COOKIE" -o "$body" -w '%{http_code}' "$BASE$p")
  north=0
  grep -q 'forge/north/static' "$body" && north=1
  rm -f "$body"
  if [[ "$code" != "200" ]]; then
    echo "FAIL $code $p"
    fail=1
  elif [[ "$north" != "1" ]]; then
    echo "WARN $code legacy? $p"
  else
    echo "OK   $code $p"
  fi
done
exit "$fail"