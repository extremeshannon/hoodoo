# Status and result paths (implemented)

All paths are under `/Hoodoo Forge/Forge Command/`.

| Purpose | Path | Written by | Schema |
|---|---|---|---|
| Submit an assignment | `Inbox/{id}.json` | ChatGPT | `forge.command.assignment.v2` |
| Registration, hold, running and terminal acknowledgement | `Acknowledged/{id}-ack.json` | bridge (Cursor and registration), Claude (its stages) | `forge.command.ack.v1` |
| Duplicate notice | `Acknowledged/{id}-duplicate.json` | bridge | `forge.command.ack.v1` |
| **Result** | `Results/{id}.json` | bridge (Cursor), Claude (Claude) | `forge.command.result.v1` |
| Failure | `Errors/{id}.json` | bridge (Cursor), Claude | `forge.command.error.v1` |
| Rejection | `Errors/{id}-error.json` | bridge | `forge.command.bridge.error.v1` |
| Claude's queue | `Queues/claude/{id}.json`, `Queues/claude/heartbeat.json` | bridge, Claude | `forge.command.queue.v1`, `forge.command.heartbeat.v1` |
| Claude work withdrawn while Paused or Stopped | `Queues/claude-held/{id}.json` | bridge | `forge.command.queue.v1` |
| Original submission after pickup | `Acknowledged/{id}.json`, then `Archive/` | bridge | v2 envelope |
| Submit a review | `Inbox/{review-id}.json` | ChatGPT | `forge.command.review.v1` |
| Review applied acknowledgement | `Acknowledged/{review-id}-ack.json` | bridge | `forge.command.ack.v1` |
| Review record | `Reviews/{review-id}.json` | bridge | `forge.command.review.v1` |
| **Consolidated status** | `Status/forge-command-status.json` | bridge, refreshed about every 30 to 60 seconds | `forge.command.status.v2` |
| Older bridge status | `Status/bridge-status.json` | bridge | `forge.command.status.v1` |
| Claude's own progress report | `/Hoodoo Forge/Development Status/Claude/PROGRESS_LATEST.json` | Claude | `hoodoo-forge.claude-progress.v1` |

Result envelope for Cursor: `id`, `stage` (`completed`), `result` (the answer text), `exit_code`, `duration_s`, `usage`, `session_id`, `category`. Claude's result envelope is the one Claude writes; the `result` text is what the bridge records.

## Reading the status document

`forge-command-status.json` is rebuilt from existing records: the owner session, the bridge's tracked assignments, the heartbeats, the stored assignment rows and the deploy marker. If `updated_at` is older than about two minutes the bridge itself is not running: say so, do not infer agent state.

| Field | Meaning |
|---|---|
| `session.mode` | `stopped`, `paused`, `running`, `expired` |
| `session.dispatch_allowed` | `true` only while running |
| `session.submission_grant` | `state` (`none`, `active`, `expired`, `revoked`), operations, assignees, `expires_at`, `max_open` |
| `session.running_work` | ids still running. Pause and Stop do not interrupt them (`pause_stop_interrupts_running_work: false`) |
| `participants[].state` | **`working`** (running an assignment), **`idle`** (reachable, nothing running), **`offline`** (no fresh heartbeat and no scheduled check-in), **`blocked`** (an assignment reports a blocker) |
| `participants[].availability` | `online`, `offline`, or `scheduled_checkins` (Claude: heartbeat is older than 90 seconds but the next attended check-in is still ahead; see `pickup.next_check_at`) |
| `participants[].last_heartbeat`, `heartbeat_age_s` | latest heartbeat. Fresh means 90 seconds or less |
| `participants[].pickup` | mechanism and whether it is `unattended` |
| `assignments.current[]` | each with `state`: `held`, `queued`, `acknowledged`, `running`, `blocked`; plus `progress` (last events), `blockers`, `owner_actions` |
| `assignments.completed[]` | `state` `finished` or `failed`, `completed_at`, `result_path`, `result_excerpt` |
| `blockers[]` | assignment-level blockers. `project_blockers[]` are Claude's standing project blockers and do not mean Claude is blocked |
| `required_owner_decisions[]` | what Shannon must do, for example start development or issue a grant |
| `deployment` | `commit` and `deployed_at` of the running website code |
| `updated_at` | when the document was written (UTC) |
| `supervision` | Scheduled supervision package (`forge.supervision.package.v1`): `queue_counts`, `assignments_awaiting_review`, `notifications`, `recommended_next_assignments`, `chatgpt_retrieval` paths, `scheduled.windows` cadence |
| `development_roadmap` | Compact snapshot from `ChatGPT/DEVELOPMENT_ROADMAP.json` (full file also on Dropbox) |

**ChatGPT without a live chat:** Read `Status/forge-command-status.json` on the `chatgpt_status_poll` cadence (documented at 15 minutes in `supervision.scheduled.windows`). GitHub mirror: `extremeshannon/hoodoo-forge-command` inbox and `ChatGPT/` contracts folder. Dropbox: `/Hoodoo Forge/Forge Command/ChatGPT/` for schemas and examples.

**An agent is finished with an assignment** when that id appears in `assignments.completed` with `state: "finished"` and `Results/{id}.json` exists. An agent that is `idle` with no current assignment and a recent `last_result` is finished.
