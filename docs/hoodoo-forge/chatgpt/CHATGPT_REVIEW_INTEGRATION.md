# ChatGPT review integration (Phase 6)

## Schema

`forge.command.review.v1` — see `REVIEW_SCHEMA.json`.

## Examples

- Accept: `EXAMPLE_CHATGPT_REVIEW_ACCEPT.json`
- Revision: `EXAMPLE_CHATGPT_REVIEW_REVISION.json`

## Submit

1. **GitHub:** push JSON to `extremeshannon/hoodoo-forge-command` → `inbox/<review-id>.json`
2. **Dropbox:** `/Hoodoo Forge/Forge Command/Inbox/<review-id>.json`

Requires **active submission grant** including operation `review`. Development session should be **running**; operational mode **ACTIVE** for dispatch-related work elsewhere, but reviews do not launch Cursor.

Formal Phase 5/6 acceptance reviews are submitted by **ChatGPT** (not simulated by Cursor). Example target: `fc-e2e-phase5-accept-01` via `EXAMPLE_CHATGPT_REVIEW_ACCEPT.json`.

## Acknowledgment

- `Acknowledged/<review-id>-ack.json` with `stage: review_applied`
- `Reviews/<review-id>.json` record
- Target assignment lifecycle updated in API/database

## Lifecycle

| Verdict | Transitions |
|---------|-------------|
| `accept` | AWAITING_REVIEW → ACCEPTED → COMPLETED |
| `revision_required` | → REVISION_REQUIRED |
| `reject` | → FAILED |

## Duplicate protection

Same review file SHA ignored by bridge `seen`; same digest or review id rejected by API `lifecycle_meta.chatgpt_reviews`.

## API

`POST /api/v1/forge/command/reviews/ingest` (bridge token) with `{ "envelope": {...}, "digest": "<sha256>" }`.