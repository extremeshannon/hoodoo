# Scheduled ChatGPT supervision

ChatGPT does not run as a always-on process. Supervision is **pull-based** on documented windows while the owner session is **running** and operational mode is **ACTIVE**.

## Primary read path

`/Hoodoo Forge/Forge Command/Status/forge-command-status.json`

Embedded block `supervision` (`forge.supervision.package.v1`) includes:

- `queue_counts` — active, queued, review, blocked, done
- `assignments_awaiting_review` — keys needing `forge.command.review.v1`
- `notifications` — `forge.command.notifications.v1` items (review required, failures, offline agents, grant expiry, backup, owner decisions, AI budget)
- `recommended_next_assignments` — from `DEVELOPMENT_ROADMAP.json`
- `scheduled` — window definitions and whether each is enabled
- `chatgpt_retrieval` — canonical Dropbox and API paths

## Contract bundle

`/Hoodoo Forge/Forge Command/ChatGPT/`

| File | Purpose |
|------|---------|
| `MACHINE_READABLE_CONTRACTS_INDEX.json` | Index of schemas, examples, APIs |
| `DEVELOPMENT_ROADMAP.json` | Priorities, dependencies, blockers |
| `CHATGPT_REVIEW_INTEGRATION.md` | Review submit and lifecycle |
| `REVIEW_SCHEMA.json` | Review envelope |
| `EXAMPLE_CHATGPT_REVIEW_*.json` | Valid accept / revision samples |

## GitHub mirror

Repository `extremeshannon/hoodoo-forge-command`: assignment and review JSON in `inbox/`; contracts mirrored from Dropbox as published by Cursor.

## Staff API (website session)

Same data via authenticated endpoints listed in `MACHINE_READABLE_CONTRACTS_INDEX.json` (`/supervision`, `/overview`, `/roadmap`, `/queue`).

## Cadence

`supervision.scheduled.windows` includes `chatgpt_status_poll` every **15 minutes** — read the status document; submit inbox assignments or reviews only when `submission_grant` is **active** and includes the requested operation.