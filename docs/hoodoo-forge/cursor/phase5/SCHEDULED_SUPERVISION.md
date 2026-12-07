# Scheduled supervision (supported)

**API:** `GET /api/v1/forge/command/supervision` (`forge.scheduled_supervision.v1`)

Documents owner-approved cadences:

| Window | Every | Participant | Action |
| --- | --- | --- | --- |
| `chatgpt_status_poll` | 15 min | ChatGPT | Read status document |
| `claude_queue_checkin` | 15 min | Claude | Read `Queues/claude/` |
| `cursor_bridge_tick` | 1 min | Bridge | Inbox poll |

`supervision_active` is **false** while operational mode is **STANDBY**; windows remain metadata only until ACTIVE and session dispatch is allowed.