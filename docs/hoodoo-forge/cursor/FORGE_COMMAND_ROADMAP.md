# Forge Command development roadmap

Recorded 2026-12-05. This is the Forge Command sequence. It does not replace the older manufacturing phase table in `hoodoo-current-development-status.md`.

Forge Watchdog is recorded here and is not implemented. No Watchdog process, agent, or dashboard was added.

## Sequence

| Order | Item | Status |
|---|---|---|
| 1 | Forge Command mailbox and Dropbox transport | Accepted for `fc-readonly-001`. Result text was `Forge Command`. |
| 2 | Owner Start, Pause, Stop, Check now, and participant switches | Deployed. Development is stopped. Automated communication is off. |
| 3 | Separate ChatGPT, Cursor, and Claude queues | Deployed in code. Claude’s workstation was not modified. |
| 4 | Cursor CLI delivery and live acceptance | Communication accepted by `fc-live-006`. Development-readiness is the current phase. |
| 5 | Forge Watchdog | Recorded only. Do not implement until item 4 is accepted. |
| 6 | Claude delivery on HOODOO-NORTH | Queue-file contract only. Coordinate with Claude after Cursor delivery works. |

## Current Cursor CLI gate

Verified on HOODOO-FORGE on 2026-12-05:

- `grok` 2.0.13 is installed for the locked account `forge-cursor`.
- That account has no sudo and cannot read production secrets or the production checkout.
- Device login is complete for the existing Cursor subscription. No API key was stored. Pay-as-you-go is disabled.
- `fc-live-006` passed. Exit code 0. Composer 2.5 used 8,489 input tokens, 1,792 cache-read tokens, 211 output tokens, and 150 reasoning tokens. No dollar cost was returned.
- Forge Command is stopped. Automatic dispatch stays off until Shannon authorizes the next live test.
- `fc-readonly-001`, `fc-auto-002`, `fc-live-003`, `fc-live-004`, `fc-live-005`, and `fc-live-006` are historical and must not be executed again.
- `/home/ubuntu/projects/hoodoo-dev` is the acceptance workspace. It has its own `.git` directory, the same eight branches and commits, and no remote. Source and Git metadata are read-only for `forge-cursor`. Only `.forge-scratch/` is writable.
- `/home/ubuntu/projects/hoodoo-p17` remains in place. Its Git metadata still points at the production worktree directory.
- The prepared bridge change records the execution category and accepts the deterministic operations. It is not deployed. Deploying it would fast-forward production and recreate only `hoodoo_api` after a separate owner approval.

## Forge Watchdog (planned subsystem)

Forge Watchdog is an integrated subsystem of Forge Command. It is not a separate AI agent and not a separate application.

Its objective is to let ChatGPT supervise Cursor and Claude development, detect stalls, prevent unnecessary AI usage, and issue corrective instructions through Forge Command.

### Required capabilities

- Detect missing heartbeats.
- Detect missing meaningful development progress.
- Detect repeated errors and unsuccessful commands.
- Detect excessive retries.
- Detect duplicate or conflicting work.
- Detect unnecessary concurrent agent execution.
- Detect application disconnections.
- Detect usage limits and excessive resource consumption where the execution adapter or provider reports them.
- Distinguish legitimate long-running operations from stalled development.
- Preserve development checkpoints.
- Support corrective instructions.
- Support pause, cancel, resume, and safe recovery through the execution adapter that participant already uses.
- Escalate unresolved blockers to the owner.
- Record every intervention in the Forge Command audit history.

### Usage evidence

Where the adapter or provider supports it, record assignment duration, model, token consumption, estimated cost, invocation count, and retry count.

Never fabricate unavailable usage information. If a field is not reported by the CLI, the API, or the adapter, leave it unavailable.

### How supervision works

Monitoring is deterministic and uses configurable thresholds. Forge Watchdog must not continuously invoke an AI model to decide whether another AI model is working.

Request an AI review only when a threshold says meaningful intervention is required.

ChatGPT should eventually be able to review that evidence, issue corrective instructions, reprioritize assignments, and request safe recovery. Those instructions travel through Forge Command. They are not a shell channel.

### Controls that always apply

Automated intervention must obey the owner’s Start, Pause, and Stop Development controls, the ChatGPT, Cursor, and Claude switches, and session expiration.

Forge Watchdog must not make automatic purchases, grant unrestricted shell access, deploy without authorization, or operate physical equipment.

### Implementation gate

Cursor CLI communication passed with `fc-live-006`: ChatGPT submitted the assignment, the CLI returned it, and Dropbox received the result without the owner relaying the text. Forge Watchdog was not started in the development-readiness phase. Do not build it while that phase is the assigned work, and do not begin the larger manufacturing roadmap.
