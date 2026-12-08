# Claude coordination (HF-APP-TSH-001)

Forge Apparel Engineering on **HOODOO-BASE** is led by Claude. Forge Command supervises; it does not interrupt apparel milestones with unrelated acceptance tests.

## Assignment delivery

1. Owner or ChatGPT submits `forge.command.assignment.v2` with assignee/recipient **claude**.
2. Bridge registers the assignment and writes `Queues/claude/{id}.json` when dispatch is allowed.
3. Claude picks up from Dropbox queue on scheduled check-ins (`claude_queue_checkin`, 15 minutes).

## Acknowledgment and progress

- Claude writes staged ack files under `Acknowledged/` (bridge tracks `claude_ack_rev`).
- Standing progress: `/Hoodoo Forge/Development Status/Claude/PROGRESS_LATEST.json` (`hoodoo-forge.claude-progress.v1`).
- Queue heartbeat: `Queues/claude/heartbeat.json`.

## Results and errors

- Success: `Results/{id}.json` via bridge ingest from Claude's Dropbox folder layout (see `STATUS_AND_RESULT_PATHS.md`).
- Failure: `Errors/{id}.json`.

## Large deliverables (checkpoints)

Manufacturing checkpoints use **checkpoint inbox** on BASE (not Claude chat uploads):

- Issue (staff API): `POST /api/v1/forge/command/checkpoints/issue`
- Folder: `/Hoodoo Forge/Development Status/Claude/Checkpoints/Inbox/{checkpoint-id}/`
- Complete: `POST /api/v1/forge/command/checkpoints/complete` with manifest after Desktop sync.

## Machine-readable coordination record

`HF_APP_TSH_001_COORDINATION.json` — workstreams, queue categories, rules.

## Supervision

Read `Status/forge-command-status.json` → `participants` (claude), `project_blockers`, and `supervision` package. Claude `availability` may be `scheduled_checkins` when heartbeat is stale but the next check-in is still ahead.