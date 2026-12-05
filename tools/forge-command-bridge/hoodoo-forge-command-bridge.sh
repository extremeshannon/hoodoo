#!/bin/sh
# Reusable Forge Command bridge launcher.
# Polling stays off until the owner starts a development session in /forge/command.
# This process does not call an AI model.
set -eu
ROOT="$(CDPATH= cd -- "$(dirname "$0")" && pwd)"
if [ -z "${FORGE_COMMAND_TOKEN_FILE:-}" ]; then
  echo "Set FORGE_COMMAND_TOKEN_FILE to the bridge token file. Do not pass the token on the command line." >&2
  exit 1
fi
if [ "${1:-}" = "--vps" ]; then
  exec docker exec -d -w /app hoodoo_api python -m app.forge.bridge_daemon
fi
if [ -z "${FORGE_COMMAND_LOCAL_ROOT:-}" ]; then
  echo "Set FORGE_COMMAND_LOCAL_ROOT to the Dropbox folder Hoodoo Forge/Forge Command." >&2
  exit 1
fi
exec python3 "$ROOT/forge_command_bridge.py" --transport local "$@"
