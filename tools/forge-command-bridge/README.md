# Forge Command bridge

Deterministic Dropbox transport for Forge Command Phase 2. ChatGPT writes JSON to Dropbox; this service validates, registers through `POST /api/v1/forge/command/assignments`, and mirrors progress back to Dropbox. The Hoodoo API and database remain authoritative.

## Recommended layout (HOODOO-LAPTOP)

Dropbox sync folder:

`...\Dropbox\Hoodoo Forge\Forge Command\` with subfolders `Inbox`, `Acknowledged`, `Results`, `Status`, `Errors`, `Archive`.

## Credentials (outside git)

| Variable | Purpose |
|----------|---------|
| `FORGE_COMMAND_TOKEN_FILE` | Staff bearer token for Forge Command API |
| `FORGE_COMMAND_LOCAL_ROOT` | Path to the `Forge Command` Dropbox folder |
| `FORGE_COMMAND_STATE_DIR` | Optional; default `~/.hoodoo/forge-command-bridge` |

For `dropbox-api` transport (VPS or no local sync):

| Variable | Purpose |
|----------|---------|
| `FORGE_COMMAND_DROPBOX_APP_KEY` | Dropbox app key |
| `FORGE_COMMAND_DROPBOX_APP_SECRET` | Dropbox app secret |
| `FORGE_COMMAND_DROPBOX_REFRESH_TOKEN_FILE` | Refresh token file |

## Owner session controls

Automated Inbox polling is **off** until the owner starts a development session. The bridge polls `GET /api/v1/forge/command/bridge/session`; it does not call an AI model.

* Staff control panel: `https://forge.hoodooak.com/forge/command` (manufacturing admin required to start, pause, stop, or save settings).
* **Start development** — enables polling until the configured duration (default four hours).
* **Pause** / **Stop** — stops Inbox polling and new dispatch; outbox sync and pending mailbox state are preserved.
* **Check now** — one Inbox scan without starting a continuous session.
* Separate enable switches for ChatGPT, Cursor, and Claude.
* After a bridge or workstation restart, polling does not resume until the owner starts again.

## Run (local transport)

```bash
cd tools/forge-command-bridge
export FORGE_COMMAND_TOKEN_FILE=~/.hoodoo/forge-command.token
export FORGE_COMMAND_LOCAL_ROOT="$HOME/Dropbox/Hoodoo Forge/Forge Command"
python3 forge_command_bridge.py --transport local
```

Poll interval comes from the owner session (default 30 seconds) while a session is running. When stopped, the bridge still heartbeats about every 60 seconds without scanning Inbox.

One-shot poll:

```bash
python3 forge_command_bridge.py --transport local --once
```

Dry-run (no API writes):

```bash
python3 forge_command_bridge.py --transport local --once --dry-run
```

## Cursor sessionStart hook

Point a hook at `cursor_session_start.py` so new Cursor sessions see pending mailbox items. The bridge keeps `mailbox.json` updated; pending work is preserved when Cursor is closed.

Optional availability flag: creating `cursor-available` in the state dir (the sessionStart helper does this when pending work exists).

## Posting results from Cursor

Write `~/.hoodoo/forge-command-bridge/outbox/<key>.json`:

```json
{"key":"fc-assign-vault-01","result":"Done. Evidence: ..."}
```

The bridge posts to the API and publishes `Results/<key>.json` on Dropbox. You can also call `POST /api/v1/forge/command/assignments/<key>/result` directly; the bridge will sync results to Dropbox.

## Assignment JSON (ChatGPT → Inbox)

```json
{
  "id": "fc-assign-vault-01",
  "sender": "chatgpt",
  "operation": "assignment",
  "text": "Describe the task.",
  "assignee": "cursor",
  "workstream": "vault"
}
```

Forbidden keys: `command`, `shell`, `cmd`, `script`, `argv`, `exec`. Operations: `read_only`, `assignment`, `question`, `blocker`, `review`, `completion`.

## Optional systemd (owner approval)

```ini
[Unit]
Description=Forge Command Dropbox bridge
After=network-online.target

[Service]
Type=simple
WorkingDirectory=/path/to/hoodoo-p17/tools/forge-command-bridge
Environment=FORGE_COMMAND_TOKEN_FILE=/home/USER/.hoodoo/forge-command.token
Environment=FORGE_COMMAND_LOCAL_ROOT=/home/USER/Dropbox/Hoodoo Forge/Forge Command
ExecStart=/usr/bin/python3 forge_command_bridge.py --transport local
Restart=on-failure

[Install]
WantedBy=default.target
```