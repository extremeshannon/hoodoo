"""Post one labeled demonstration snapshot to a local Forge Monitor API.

This is not a live machine report. The document sets demonstration to true.
The script refuses any host other than localhost unless FORGE_ALLOW_REMOTE=1.
It reads FORGE_AGENT_TOKEN from the environment and does not print that token.

Example, against a development server that is not the production checkout:

  FORGE_BASE_URL=http://127.0.0.1:8099 FORGE_AGENT_TOKEN=hfm_... \
    python backend/scripts/forge_monitor_sim.py
"""

from __future__ import annotations

import hashlib
import json
import os
import sys
import urllib.error
import urllib.request
from datetime import UTC, datetime
from urllib.parse import urlparse


def _stamp() -> str:
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def main() -> int:
    base = os.environ.get("FORGE_BASE_URL", "http://127.0.0.1:8099").rstrip("/")
    token = os.environ.get("FORGE_AGENT_TOKEN", "")
    host = (urlparse(base).hostname or "").lower()
    if host not in {"127.0.0.1", "localhost"} and os.environ.get("FORGE_ALLOW_REMOTE") != "1":
        print("Refusing a non-local Forge Monitor URL. Set FORGE_ALLOW_REMOTE=1 to override.", file=sys.stderr)
        return 2
    if not token.startswith("hfm_"):
        print("Set FORGE_AGENT_TOKEN to an agent credential. The token is not printed.", file=sys.stderr)
        return 2
    now = _stamp()
    status = {
        "schema_version": "forge.monitor.v1",
        "agent_id": os.environ.get("FORGE_AGENT_ID", "local-demo"),
        "session_id": "demo-session",
        "revision": "demo-" + hashlib.sha256(now.encode()).hexdigest()[:8] + "-1",
        "generated_at": now,
        "generated_at_utc": now,
        "publisher": "claude-snapshot",
        "demonstration": True,
        "development": {
            "session": "demo-session",
            "phase": "Demonstration",
            "milestone": "Layout preview",
            "task": "Show the phone layout with labeled sample data",
            "plan": ["Replace this snapshot with a real agent report"],
            "tests": {"passed": 1, "failed": 0, "running": 0},
        },
        "operation": {
            "application": "Demonstration",
            "summary": "Sample operation for the phone layout",
            "detail": "Not a live CLO3D session",
            "progress": None,
        },
        "progress": None,
        "applications": [
            {"id": "demo", "name": "Demonstration", "module": "forge.monitor", "state": "sample", "detail": "Not a live process"}
        ],
        "owner_actions": [],
        "notifications": [],
        "warnings": [],
        "errors": [],
    }
    payload = json.dumps(status).encode()
    request = urllib.request.Request(
        base + "/api/v1/forge/status",
        data=payload,
        headers={"Authorization": "Bearer " + token, "Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=15) as response:
            print(response.status, "demonstration snapshot accepted")
    except urllib.error.HTTPError as exc:
        print(exc.code, exc.read().decode()[:500], file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
