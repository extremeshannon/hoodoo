#!/usr/bin/env python3
"""Emit pending Forge Command work for a Cursor sessionStart hook.

Reads ~/.hoodoo/forge-command-bridge/mailbox.json (or FORGE_COMMAND_STATE_DIR).
Does not run shell or execute Dropbox payloads. Stdlib only.
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

from state_store import default_state_dir, mailbox_path


def main() -> int:
    state_dir = Path(os.environ.get("FORGE_COMMAND_STATE_DIR", str(default_state_dir()))).expanduser()
    path = mailbox_path(state_dir)
    if not path.exists():
        print("No Forge Command mailbox file yet.", file=sys.stderr)
        return 0
    data = json.loads(path.read_text(encoding="utf-8"))
    pending = list(data.get("pending") or [])
    if not pending:
        return 0
    lines = ["Forge Command pending assignments (API is authoritative):"]
    for item in pending:
        lines.append(
            f"- {item.get('key')}: [{item.get('operation')}] "
            f"assignee={item.get('assignee')} workstream={item.get('workstream')}\n"
            f"  {item.get('text')}"
        )
    print("\n".join(lines))
    flag = state_dir / "cursor-available"
    flag.parent.mkdir(parents=True, exist_ok=True)
    flag.write_text("1\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())