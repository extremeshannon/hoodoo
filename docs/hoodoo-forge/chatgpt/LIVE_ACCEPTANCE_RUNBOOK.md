# Live acceptance: ChatGPT -> GitHub -> Forge Command -> Cursor -> Dropbox -> ChatGPT

BASE monitoring is not a prerequisite.

Check `Status/forge-command-status.json` -> `acceptance_readiness`. `ready: true` means every check passes; `waiting_on_owner` lists
the owner actions left.

Owner (Shannon), on https://forge.hoodooak.com/forge/command:
1. Start development.
2. Issue the ChatGPT development grant (scratch scope, recipient cursor, 1 hour, 1 open).

ChatGPT:
1. Commit `EXAMPLE_DEVELOPMENT_ASSIGNMENT.json` with a **new unique `id`** (ids are never reused; a rejected id is spent). `scope` is an **object**, not a string: `{"kind": "scratch", "paths": [".forge-scratch/<same id>/<file>"]}`. Every path must start with `.forge-scratch/<id>/` to `inbox/` on `main` of `extremeshannon/hoodoo-forge-command`.
2. Within about a minute read `Status/forge-command-status.json`: `assignments.current[]` shows `lifecycle` queued -> accepted -> running.
3. When completed read `Reports/<id>.json` (`forge.command.completion.v1`) and `Deliverables/<id>/hello.txt`; the status row shows `lifecycle: completed` and `report`.
4. Ask for no further assignment until the owner reviews.

Expected rejections (already tested): no/expired/revoked grant is held; scope or path outside the assignment folder, protected resources,
deployment/restart/termination/destructive/manufacturing words, a non-chatgpt sender, and duplicates are rejected or ignored. Audit: `GET /api/v1/forge/command/audit`.
