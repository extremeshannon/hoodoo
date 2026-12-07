# HOODOO-BASE Claude Code findings

Cursor, 2026-12-05. Claude Code is not installed on HOODOO-FORGE. This host cannot see HOODOO-BASE, so whether Claude Code is installed there is not known. Nothing was purchased, and no Anthropic API key was stored.

## Execution interface

Official Claude Code documentation checked on 2026-12-05:

- Headless execution is `claude -p` on the npm CLI `@anthropic-ai/claude-code`. On Windows, the Desktop app's `claude.exe` is not that CLI and does not support `--print`. The command to install later, on HOODOO-BASE only, is `npm install -g @anthropic-ai/claude-code`, then use `claude.cmd`.
- A Claude Pro, Max, Ultra, Team, or Enterprise subscription signs in with `claude auth login`. `claude auth login --console` selects separately billed API usage. `--bare` does not use the subscription login and requires `ANTHROPIC_API_KEY`.
- `claude auth status` reports `authMethod`. The acceptable value for the existing subscription is `claude.ai`. `api_key` means separate billing.
- Desktop MCP settings do not transfer to Claude Code. Connectors stored on claude.ai load only when `claude.ai` is the active authentication method. A local server still has to be added with `claude mcp` or `--mcp-config`. The manufacturing connectors are unchanged and are not registered by this work.
- `--permission-mode dontAsk`, `--tools`, `--disallowedTools`, and `--max-turns` are the supported controls. `--output-format json` includes a session id and a client-side usage estimate. Cancellation of a running process is SIGTERM. The adapter does not start that process.

Separately billed usage is kept off by leaving `ANTHROPIC_API_KEY` unset, not signing in with `--console`, and not passing `--bare`.

## Local adapter

`tools/forge-command-bridge/forge_claude_adapter.py` polls a local queue for Claude on HOODOO-BASE, whose heartbeat agent is `null`. Registration and heartbeat write `heartbeat.json` and do not call Claude. Model assignments are held while `state/limits.json` has `model_execution` false, which is the default. Duplicate assignment bytes are not processed again.

The isolated acceptance stand-in on this server is `/home/ubuntu/projects/hoodoo-claude-accept`. It is not the production checkout and not the Cursor workspace. FC-LIVE-011 can be answered there without a model. FC-LIVE-012 through FC-LIVE-017 are not started.

## Actions for Shannon, on HOODOO-BASE

1. Install the npm Claude Code CLI if `claude auth status` is not already available. Do not use the Desktop `claude.exe` as the headless command.
2. Run `claude auth login` with the existing Claude subscription. Do not use `--console`.
3. Confirm `claude auth status` prints `authMethod` `claude.ai`, and confirm `ANTHROPIC_API_KEY` is unset.
4. Do not add the Hoodoo Forge manufacturing connectors to Claude Code until a separate authorization. Desktop connector settings will not appear automatically.
