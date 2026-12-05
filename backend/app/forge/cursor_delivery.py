"""One-shot Cursor handoff. The poller never calls a model itself.

An assignment is dispatched only after a Cursor CLI process is started.
Registration in the Forge Command API is not dispatch.
"""

from __future__ import annotations

import os
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path


KEY_PATH = Path(
    os.environ.get(
        "FORGE_COMMAND_CURSOR_API_KEY_FILE",
        "/home/ubuntu/hoodoo-secrets/forge-command/cursor-api.key",
    )
)


@dataclass(frozen=True)
class DeliveryDecision:
    stage: str
    invoke: bool
    reason: str


def decide_delivery(
    *,
    dispatch_allowed: bool,
    assignee_enabled: bool,
    assignee: str,
    already_invoked: bool,
    key_present: bool,
    cli_present: bool,
) -> DeliveryDecision:
    if already_invoked:
        return DeliveryDecision("dispatched", False, "already_invoked")
    if not dispatch_allowed or not assignee_enabled:
        return DeliveryDecision("registered", False, "development_not_running")
    if assignee != "cursor":
        return DeliveryDecision("queued", False, "waiting_for_assignee")
    if not key_present or not cli_present:
        return DeliveryDecision("queued", False, "cursor_invocation_not_enabled")
    return DeliveryDecision("queued", True, "ready")


def cursor_cli_available(explicit: str | None = None) -> bool:
    if explicit:
        return Path(explicit).exists()
    return shutil.which("agent") is not None


def key_available(path: Path | None = None) -> bool:
    target = path or KEY_PATH
    return target.is_file() and target.stat().st_size > 0


def start_cursor_cli(prompt: str, *, cwd: str, key_file: Path, agent_bin: str) -> subprocess.Popen[str]:
    """Start one headless Cursor agent and return without waiting for it to finish."""
    key = key_file.read_text(encoding="utf-8").strip()
    env = os.environ.copy()
    env["CURSOR_API_KEY"] = key
    return subprocess.Popen(
        [agent_bin, "-p", "--output-format", "text", prompt],
        cwd=cwd,
        env=env,
        text=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
