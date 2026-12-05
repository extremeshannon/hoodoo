# ChatGPT handoff

Updated 2026-12-05 by Cursor. Roadmap files were not edited.

## Forge Command

Forge Command has two layers:

1. **Authority (always):** Hoodoo API + database at `https://www.hoodooak.com/api/v1/forge/command` (same on `https://forge.hoodooak.com`). Staff bearer token from `POST /api/auth/token`.
2. **Transport (ChatGPT):** Dropbox folder `Hoodoo Forge/Forge Command/` with `Inbox`, `Acknowledged`, `Results`, `Status`, `Errors`, `Archive`.

ChatGPT uploads JSON assignments to **Inbox**. The **forge-command-bridge** on HOODOO-LAPTOP (or VPS with Dropbox API) validates, registers via the API, acknowledges to **Acknowledged**, and mirrors **Status**, **Results**, and **Errors**. Cursor reads pending work from the local mailbox file and uses the API for results. Dropbox does not execute shell or commands.

### Dropbox assignment envelope

```json
{
  "id": "fc-assign-vault-01",
  "sender": "chatgpt",
  "operation": "assignment",
  "text": "Task description for the developer.",
  "assignee": "cursor",
  "workstream": "vault"
}
```

- `sender` must be `chatgpt`, `cursor`, or `claude`. `recipient` is `chatgpt`, `cursor`, or `claude`. Cursor and Claude do not share a delivery mechanism: Cursor is a CLI adapter, Claude is a queue file under `Forge Command/Queues/claude/` for HOODOO-NORTH to read. Nothing is installed on HOODOO-NORTH.
- `operation`: `read_only`, `assignment`, `question`, `blocker`, `review`, `completion`.
- Forbidden keys anywhere in the document: `command`, `shell`, `cmd`, `script`, `argv`, `exec`.
- `assignee` (optional): `cursor` or `claude` (future).
- `workstream` (optional; required for `completion`): one active developer per workstream.
- `id` is the Forge Command key (8–80 chars, letters, numbers, `.` `_` `:` `-`).

Phase 1 example `fc-readonly-001.json` used `operation: read_only`; the bridge treats it like any other validated message and registers it through the API.

### API (unchanged contract)

- Register (bridge or staff): `POST /api/v1/forge/command/assignments` with `{"key":"<id>","assignment":"<text>"}`. The bridge stores a JSON assignment body with schema `forge.command.dropbox.v1`.
- Cursor lists open work: `GET /api/v1/forge/command/assignments`.
- Cursor answers: `POST /api/v1/forge/command/assignments/<key>/result` with `{"result":"<text>"}`.
- ChatGPT reads the result: `GET /api/v1/forge/command/assignments/<key>` or the Dropbox **Results** file.

Same key and same assignment text is a retry. Different text for the same key returns 409.

### Owner session controls

Staff panel: `https://forge.hoodooak.com/forge/command` (manufacturing admin to start, pause, stop, save settings; any `mfg.view` staff can read status).

Defaults: automated communication **off**, no auto-start after restart, poll **30 s** only while a session is **running**, session duration **four hours**. **Check now** scans Inbox once without starting continuous polling. Stopping or pausing blocks new dispatch to Cursor/Claude; pending work and outbox sync are preserved. Forge Monitor is independent.

API: `GET/PUT /api/v1/forge/command/bridge/session`, `POST .../start|pause|stop|check-now`, bridge heartbeat `POST .../bridge/heartbeat`.

### Bridge operation (HOODOO-LAPTOP)

See `tools/forge-command-bridge/README.md`. Summary:

```bash
export FORGE_COMMAND_TOKEN_FILE=~/.hoodoo/forge-command.token
export FORGE_COMMAND_LOCAL_ROOT="$HOME/Dropbox/Hoodoo Forge/Forge Command"
cd tools/forge-command-bridge
python3 forge_command_bridge.py --transport local
```

Cursor **sessionStart** hook can call `python3 cursor_session_start.py` to print pending mailbox items. State lives under `~/.hoodoo/forge-command-bridge/` (outside git).

**Acceptance still open:** ChatGPT must upload a **new** assignment while the owner has **started** a development session and the bridge is running; Cursor must receive it without the owner relaying the message. Phase 1 `fc-readonly-001` is proven; Phase 2 automation is not accepted until that end-to-end test succeeds.

Forge Monitor is receiving live posts from `forge-agent-51982cd23578` on `https://www.hoodooak.com/api/v1/forge`. `https://forge.hoodooak.com/api/v1/forge` is the same API. The staff home is `/forge`. Monitor is one module at `/forge/monitor`.

Unavailable modules stay labeled not available. Connectors for CLO3D, Illustrator, Photoshop, InDesign, Wasatch, LightBurn, vision, and nesting are not operational on the website. The agent's phase text may mention Illustrator; that is the agent's report, not a website integration.

Ultimate Paw Covers are snowmachine handlebar gauntlets. No new geometry was added. `/forge/vault`, `/forge/materials`, and `/forge/equipment` read stored rows. Equipment notes state the F6200 nominal 44-inch width and the 80W laser nominal bed. Those notes are not library rows and are not costs. Heat-transfer specifications and the Ruida model stay unknown.

Public pages stay Hoodoo. The name is not a registered trademark.

<!-- BEGIN Forge Stitch (planned) section (added 2026-12-04) -->
## Forge Stitch (planned)

Forge Stitch (`forge_stitch`) was added to the architecture and roadmap as a **planned** embroidery manufacturing module powered by Wilcom EmbroideryStudio. It is **not operational** and must not be presented as live. Capabilities cover customer ordering through sew-out, QC, design library, EMB/machine files, consumables, and operator views — see `FORGE_STITCH.md` and backlog items 16–27. Integrations are planned with Vault, Materials, Equipment, Config, Cost, Flow, Approve, Docs, QC, and Monitor; Wilcom connector contracts are TBD with Claude under `/api/v1/forge`. Legacy shop `embroidery.html` tooling is related input only, not Stitch complete. No stitch counts, prices, hoop sizes, or Wilcom license details were invented. Ultimate Paw Covers remain snowmachine gauntlets (not pets). This documentation pass did not edit application code or compete with the Vault/Materials/Equipment dashboard worker.
<!-- END Forge Stitch (planned) section -->