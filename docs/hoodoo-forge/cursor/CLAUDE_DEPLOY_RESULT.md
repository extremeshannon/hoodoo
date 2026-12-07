# Claude integration deployment

Deployed 2026-12-05. Production commit `1ab4bd6a92b68437c64c6beb30ed670d931357e0`. Only `hoodoo_api` was recreated. Alembic head remains `c7e2a1b04d90`. Products 14, manufacturing products 14, inventory items 0, work orders 0.

Health: www 200, login 200, `/forge`, `/forge/monitor`, and `/forge/command` 302, `/api/health` 401. The command page includes the developer status section. The owner session is stopped. No Claude or Cursor model process was started.

Offline regression: 50 passed. The local Claude adapter answered FC-LIVE-011 in `/home/ubuntu/projects/hoodoo-claude-accept` with `model: not_called` and then refused a duplicate. FC-LIVE-012 through FC-LIVE-017 were not executed.

Claude Code is not installed on HOODOO-FORGE. Shannon's remaining actions are in `HOODOO_NORTH_CLAUDE_CODE.md`.
