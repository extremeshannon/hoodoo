# ChatGPT command contract (implemented)

This describes what the deployed Forge Command bridge does today. Nothing here is proposed. Schema `forge.command.assignment.v2`. Published by Cursor to `/Hoodoo Forge/Forge Command/ChatGPT/`. The deployed website commit is in `Status/forge-command-status.json` under `deployment.commit`.

## What ChatGPT does

1. Pick a **new** unique id (8 to 80 characters of letters, numbers, `.` `_` `:` `-`). Never reuse an id. Historical ids (`fc-readonly-001`, `fc-auto-002`, `fc-live-003` to `fc-live-010`, and any id that already has a result) are refused.
2. Write one JSON file named `{id}.json` to `/Hoodoo Forge/Forge Command/Inbox/`. The body must validate against `ASSIGNMENT_SCHEMA.json`. Start from `EXAMPLE_CURSOR_ASSIGNMENT.json` or `EXAMPLE_CLAUDE_ASSIGNMENT.json` and change the id, title and text.
3. Read `/Hoodoo Forge/Forge Command/Status/forge-command-status.json` to follow it. Read `Results/{id}.json` for the answer. Paths and state meanings are in `STATUS_AND_RESULT_PATHS.md`.

Do not write anywhere else. Do not resubmit while an assignment is `held`: it is kept and retried on every scan.

## Who authorizes

Dropbox write access is transport only. It does not authorize work. The bridge accepts an Inbox envelope only when all of these are true:

| Check | Owner control |
|---|---|
| A **development session is running** (Start). Pause, Stop and expiry (4 hours) end it. | Command Center, Start development |
| An **owner submission grant is active**: time-limited, names the allowed operations and recipients, and an open-assignment limit. | Command Center, "ChatGPT submission grant" (or `POST /api/v1/forge/command/bridge/submission-grant`, `mfg.admin` only) |
| The envelope **validates**: known keys only, no `command`, `shell`, `cmd`, `script`, `argv` or `exec` at any depth, allowed values only. | none |
| The operation and assignee are **inside the grant**. | grant contents |
| Open assignments are **below the grant limit**. | grant contents |

The default grant allows `read_only`, `question`, `review` and `heartbeat`, to `cursor` and `claude`, one hour, two open assignments. `assignment` (full development) is available only if the owner names it. `acceptance` and `scratch_test` can never be granted to an Inbox envelope. The owner can revoke the grant at any time.

Outcomes ChatGPT can see:

| Situation | Result |
|---|---|
| No active grant, or session not running, or at the open limit, or a dependency has no result yet | **Held.** The Inbox file stays. `Acknowledged/{id}-ack.json` has `stage: "held"`, `reason`, `owner_action`. The status document lists it with the decision needed. |
| Invalid envelope, operation or assignee outside the grant | **Rejected.** `Errors/{id}-error.json` (`forge.command.bridge.error.v1`) with `code`. The id is spent. Fix and submit a new id. |
| The same file delivered again | **Not executed again.** `Acknowledged/{id}-duplicate.json` has `stage: "duplicate_ignored"`. A different body under the same id is ignored and never replaces the first. |

## What the instructions mean

`text` is plain-language instructions. It is never run as a command. `allowed_operations` is a list of capabilities the participant must stay inside (`read_repository`, `read_dropbox_forge_command`, `read_website_api`, `write_forge_command_result`, `write_scratch_file`). The bridge validates and forwards them. For Cursor the hard limit is the CLI profile for the operation (`read_only`: read files and a short list of read-only git commands; no edit, no network, no sudo). `deliverables` and `completion_criteria` are copied into the participant's instructions. `owner_actions` appear in the status document. `depends_on` holds the assignment until each listed id has a stored result.

## How each participant receives it

| Participant | Pickup | Unattended |
|---|---|---|
| **Cursor** | The bridge writes a launch request. The host runner starts the Cursor CLI (`grok`, Composer 2.5) as the locked account `forge-cursor` in the read-only workspace. One assignment at a time, 15 minute limit, no retries, no purchase, **at most 2 model turns**. The workspace is a read-only snapshot of the repository (`/home/ubuntu/projects/hoodoo-dev`), not production: it cannot see the live database, the API, Dropbox or the deployed commit. Ask Cursor read-only questions that one named file answers, for example "read docs/hoodoo-forge/cursor/API_CONTRACTS.md and quote its first heading". A broad search or a live-data question runs out of turns and fails (`fc-chatgpt-001` did). Live facts (deployed commit, session, heartbeats, assignment states) are in `Status/forge-command-status.json`. | **Yes**, while the bridge and host runner processes are up and a session is running. |
| **Claude** | The bridge writes `Queues/claude/{id}.json` (`forge.command.queue.v1`, instructions in `text`). Claude reads it in an **attended** Claude Desktop session on HOODOO-BASE at scheduled check-ins (about every 15 minutes while it is open). | **No.** Claude cannot be started from the server. Expect pickup at the next check-in, not in seconds. |

Claude replies with the files it already uses: `Acknowledged/{id}-ack.json` (stage `acknowledged`, `running`, `waiting` with reason `blocked:<what>`, `completed`, `failed`), then `Results/{id}.json` (`forge.command.result.v1`, `participant: "claude"`) or `Errors/{id}.json`, and keeps `Queues/claude/heartbeat.json` current. The bridge reads those, records the outcome in the website record, and removes the queue file. Claude's own result file is never overwritten.

## Session controls (what they really do)

| Control | Effect | Does not do |
|---|---|---|
| Start | Dispatch and Inbox polling allowed for up to 4 hours. | Does not start Claude Desktop. |
| Pause | No new assignment is registered or launched. Claude work Claude has not acknowledged is withdrawn from `Queues/claude/` to `Queues/claude-held/` and restored on Start. | Does not interrupt a running Cursor process or an attended Claude session. |
| Stop | Same as Pause. The status document lists `running_work`. | Same. A running Cursor process finishes or reaches its 15 minute limit. |
| Check now | One Inbox scan and a status refresh without starting a session. Nothing is dispatched. | Does not dispatch. |

The Forge Watchdog is disabled and does not exist as a running component.
