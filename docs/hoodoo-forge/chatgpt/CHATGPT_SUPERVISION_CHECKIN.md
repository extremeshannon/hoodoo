# ChatGPT supervisory check-in

Authorized pull-based supervision between `chatgpt_status_poll` windows (15 minutes).

## Submit

1. **Dropbox:** `/Hoodoo Forge/Forge Command/Inbox/{checkin-id}.json`
2. **GitHub:** `extremeshannon/hoodoo-forge-command` → `inbox/{checkin-id}.json`

Schema `forge.command.supervision_checkin.v1` or compact `forge.command.heartbeat.v1` with `"id": "chatgpt"`.

Does not dispatch assignments. Does not require development grant; **submission grant** optional (read-only check-ins are allowed when session is running).

## Acknowledgment

- `Acknowledged/{checkin-id}-ack.json` → `stage: supervision_checkin`
- `Queues/chatgpt/heartbeat.json` updated (latest check-in)
- Command Center shows **Last ChatGPT supervisory check-in**

## Examples

- `EXAMPLE_CHATGPT_SUPERVISION_CHECKIN.json`
- `EXAMPLE_CHATGPT_HEARTBEAT.json` (heartbeat form)