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


def start_cursor_cli(
    prompt: str,
    *,
    cwd: str,
    agent_bin: str,
    env: dict[str, str],
    model: str,
    timeout_s: int,
) -> subprocess.Popen[str]:
    """Start one headless Grok Build session with a scrubbed environment.

    Authentication is the forge-cursor login session. An XAI_API_KEY is not passed,
    because that path is billed as separate Grok API usage.
    """
    if "XAI_API_KEY" in env or "CURSOR_API_KEY" in env:
        raise RuntimeError("Refusing to start the CLI with an API key in the environment")
    if model != "composer-2.5":
        raise RuntimeError("Refusing a model other than composer-2.5")
    return subprocess.Popen(
        [
            agent_bin,
            "--no-subagents",
            "--no-memory",
            "-p",
            prompt,
            "--model",
            "composer-2.5",
            "--output-format",
            "json",
            "--permission-mode",
            "dontAsk",
            "--sandbox",
            "strict",
            "--cwd",
            cwd,
        ],
        cwd=cwd,
        env=env,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        start_new_session=True,
    )
