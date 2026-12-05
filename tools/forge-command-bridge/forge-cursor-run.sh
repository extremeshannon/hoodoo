#!/bin/sh
# Host-side Cursor CLI runner. Not enabled. Forge Command must set enabled=true
# in the limits file, and the owner must already have completed device login.
# This script does not read or pass XAI_API_KEY or application secrets.
set -eu
LIMITS="${FORGE_COMMAND_CURSOR_LIMITS_FILE:-/home/ubuntu/hoodoo-secrets/forge-command/cursor-cli.json}"
if [ ! -f "$LIMITS" ]; then
  echo "Cursor CLI limits file is missing; execution stays off." >&2
  exit 1
fi
python3 - "$LIMITS" <<'PY'
import json, sys
data = json.load(open(sys.argv[1], encoding="utf-8"))
if data.get("enabled") is not True:
    raise SystemExit("Cursor CLI execution is disabled.")
if data.get("auto_purchase"):
    raise SystemExit("Refusing automatic usage purchase.")
PY
echo "Runner checks passed. Automatic execution is still not started by this script." >&2
exit 0
