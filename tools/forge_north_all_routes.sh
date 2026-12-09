#!/usr/bin/env bash
# Full North /forge route matrix (staff session).
set -euo pipefail
BASE="${1:-http://127.0.0.1:8004}"
EMAIL="${FORGE_SHOOT_EMAIL:-}"
PASS="${FORGE_SHOOT_PASSWORD:-}"
if [[ -z "$EMAIL" || -z "$PASS" ]]; then
  EMAIL=$(docker exec hoodoo_api printenv BOOTSTRAP_STAFF_EMAIL 2>/dev/null || true)
  PASS=$(docker exec hoodoo_api printenv BOOTSTRAP_STAFF_PASSWORD 2>/dev/null || true)
fi
[[ -n "$EMAIL" && -n "$PASS" ]] || { echo "Set FORGE_SHOOT_EMAIL/PASSWORD"; exit 1; }
COOKIE=$(mktemp)
trap 'rm -f "$COOKIE"' EXIT
curl -sS -c "$COOKIE" -b "$COOKIE" -X POST "$BASE/api/auth/token" \
  -H "Content-Type: application/x-www-form-urlencoded" \
  --data-urlencode "username=$EMAIL" --data-urlencode "password=$PASS" >/dev/null

# Optional product SKUs (comma-separated) for tab routes
SKUS="${FORGE_ROUTE_SKUS:-UPC-CFG}"
IFS=',' read -ra SKU_ARR <<< "$SKUS"

paths=(
  /forge
  /forge/settings
  /forge/products
  /forge/materials
  /forge/orders
  /forge/orders/new
  /forge/approvals
  /forge/approvals/review
  /forge/production
  /forge/production/shop-floor
  /forge/production/scheduling
  /forge/production/finished-goods
  /forge/inventory
  /forge/inventory/rolls
  /forge/inventory/movements
  /forge/purchasing
  /forge/customers
  /forge/equipment
  /forge/equipment/maintenance
  /forge/quality
  /forge/quality/defects
  /forge/documents
  /forge/documents/explorer
  /forge/documents/preview
  /forge/documents/templates
  /forge/documents/sops
  /forge/documents/design-library
  /forge/design
  /forge/financials
  /forge/financials/quotes
  /forge/financials/invoices
  /forge/financials/payments
  /forge/monitor
  /forge/monitor/applications
  /forge/monitor/agents
  /forge/monitor/jobs
  /forge/monitor/logs
  /forge/monitor/health
  /forge/command
  /forge/reports
  /forge/reports/library
  /forge/reports/builder
  /forge/reports/financial
  /forge/reports/inventory
  /forge/reports/production
)

for sku in "${SKU_ARR[@]}"; do
  paths+=(
    "/forge/products/${sku}"
    "/forge/products/${sku}/variants"
    "/forge/products/${sku}/files"
    "/forge/products/${sku}/materials"
    "/forge/products/${sku}/production"
    "/forge/products/${sku}/inventory"
    "/forge/products/${sku}/orders"
    "/forge/products/${sku}/history"
  )
done

fail=0
for p in "${paths[@]}"; do
  code=$(curl -sS -b "$COOKIE" -o /dev/null -w '%{http_code}' "$BASE$p")
  if [[ "$code" == "307" || "$code" == "302" ]]; then
    code=$(curl -sS -b "$COOKIE" -o /dev/null -w '%{http_code}' -L "$BASE$p")
  fi
  if [[ "$code" != "200" ]]; then
    echo "FAIL $code $p"
    fail=1
  else
    echo "OK   $code $p"
  fi
done
exit "$fail"