# Cursor changelog

## 2026-12-03

- Added Forge Monitor tables in Alembic revision `f4c2a8e91b06` (revises `ae215337cda0`). Shop, product, order, and customer tables are unchanged.
- Added `/api/v1/forge/` for agent reports and staff reads. Agent credentials are separate from staff passwords.
- Added the phone layout at `/forge/monitor` and `/manufacturing/monitor`, with a shell-only service worker. API responses are not cached.
- The dashboard reads the live `forge.monitor.v1` snapshot fields, including `computer_state`, `offline_after_s`, `development.remaining_tasks`, and a progress sentence.
- Linked Forge Monitor from the manufacturing header. `/manufacturing` still opens the existing shop.
- Recorded this handoff under `docs/hoodoo-forge/cursor/` and `Development Status\Cursor\`. Claude's reports and the ChatGPT roadmap were not edited.
