# Website architecture

Hoodoo Forge Monitor sits on the existing FastAPI application. It does not replace the storefront or the manufacturing shop.

## Pages

- `GET /forge/monitor` and `GET /manufacturing/monitor` serve the same phone page. Both are staff-only, the same gate as `/manufacturing`.
- The manufacturing header links to Forge Monitor. The shop navigation is otherwise unchanged.
- A manifest and a service worker live under `/forge/monitor/`. The worker caches that shell only and never caches `/api/`.
- The public homepage is still Hoodoo Alaska.

## Reads and writes

- Agents authenticate with `Authorization: Bearer hfm_...` and may only post reports.
- Staff read with the existing session cookie or a staff access token, plus `mfg.view`.
- Resolving an owner action and issuing a token require `mfg.admin`.
- `GET /api/v1/forge/commands` is agent-only and returns no work.

## Data

Reports are stored in `forge_` tables. Screenshot bytes go to the private manufacturing storage root under `forge-monitor/`, with a server-chosen name. The dashboard's latest view is the newest status document plus events, screenshots, and a staff resolution overlay.

Connection state is derived from the age of `generated_at_utc` against `offline_after_s`. The agent's `computer_state` is shown beside that, because an interim `claude-snapshot` can say the computer was online and still be an old file.

## Brand

Monitor colors are charcoal `#111318`, orange `#F97316`, white, and muted `#8FC0C5`. The wordmark is text. No registered-mark symbol is used. Module names on the dashboard come from the agent report, using the logical ids in `Modules\MODULE_REGISTRY.md` when the agent sends them. Those ids do not change existing MCP names.
