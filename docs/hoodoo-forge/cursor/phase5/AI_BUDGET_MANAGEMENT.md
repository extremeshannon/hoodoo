# AI budget management

**API:** `GET /api/v1/forge/command/ai-budget` · `POST /api/v1/forge/command/ai-budget/entries` (`mfg.admin`)

- Default monthly budget: **$200.00** (configurable in code constant).
- States: `not_reported`, `ok`, `warning` (≥85%), `over_budget`.
- Entries stored in `forge_ai_usage_entries` for owner-entered or future connector-imported spend.

Overview card exposes compact spend vs budget without enabling assignment dispatch.