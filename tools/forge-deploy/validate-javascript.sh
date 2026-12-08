#!/bin/sh
# Syntax-check Forge Command and shared staff frontend scripts. Fails deploy if any file is invalid.
set -eu
ROOT="${1:-$(cd "$(dirname "$0")/../.." && pwd)}"
cd "$ROOT"

if ! command -v node >/dev/null 2>&1; then
  echo "FAIL: node is required for JavaScript syntax validation"
  exit 1
fi

check() {
  file=$1
  if [ ! -f "$file" ]; then
    echo "FAIL: missing $file"
    exit 1
  fi
  echo "check $file"
  node --check "$file" || exit 1
}

for file in "$ROOT"/backend/app/templates/forge/*.js; do
  [ -f "$file" ] || continue
  check "$file"
done

check "$ROOT/js/api.js"

echo "javascript validation ok ($ROOT)"