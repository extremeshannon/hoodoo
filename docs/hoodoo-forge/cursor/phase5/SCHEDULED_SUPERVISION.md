# Scheduled supervision (supported)

**API:** `GET /api/v1/forge/command/supervision` (`forge.scheduled_supervision.v1`)

Documents owner-approved cadences:

| Window | Every | Participant | Action |
| --- | --- | --- | --- |
| `chatgpt_status_poll` | 15 min | ChatGPT | Read status document |
| `claude_queue_checkin` | 15 min | Claude | Read `Queues/claude/` |
| `cursor_bridge_tick` | 1 min | Bridge | Inbox poll |

`supervision_active` is **true** only when operational mode is **ACTIVE** **and** session `dispatch_allowed` is true. While **STANDBY**, windows are metadata only. During owner E2E, ChatGPT status poll and bridge tick windows are enabled when session is running.