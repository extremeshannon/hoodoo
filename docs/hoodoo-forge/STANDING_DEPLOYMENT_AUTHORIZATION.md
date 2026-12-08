# Standing owner authorization for routine deployment

Issued by the owner (Shannon) on 2026-12-07; expanded standing development authorization on 2026-12-08.
Effective immediately and until the owner revokes it in writing.

Cursor is authorized to implement, test, commit, push and deploy Hoodoo Forge development changes without
asking for individual deployment approval for each change. A development assignment is not complete until it is
tested, deployed and production-verified (unless explicitly experimental / dev-only). Do not stop after
implementation only to ask whether to commit or deploy. Do not repeatedly request approval for routine work.

Temporary restrictions (for example deferring deploy during ChatGPT E2E preparation) are superseded unless the
owner issues a new written restriction. Coordinate deploy timing so an actively executing acceptance assignment is
not interrupted; do not cancel or duplicate active assignments.

## Covered (routine)

Website and user-interface improvements, mobile interface, backend functionality, API improvements, bug fixes,
Forge Command, Forge Monitor, Forge Watchdog, agent communications, product management functionality,
non-destructive database migrations, security improvements, documentation, and routine API, bridge and runner
service restarts when safe.

## Still requires explicit owner approval

- Physical computer restarts or shutdowns.
- Terminating active AI or manufacturing applications.
- Interrupting active manufacturing work.
- Destructive database operations.
- Permanent deletion of production records or product masters.
- Changes to owner access or security authorization boundaries.
- Purchases and additional paid subscriptions.
- Activating live payment processing.
- Manufacturing production releases.
- Public storefront launch.
- High-risk or irreversible infrastructure changes.

A ChatGPT development grant never authorizes any item in this list. This directive does not grant Cursor
owner privileges: grants, sessions and credentials remain owner actions.

## Mandatory procedure

Use `tools/forge-deploy/deploy.sh <branch>`; it performs these steps and rolls back automatically on failure.

Before: verify production state; check for active assignments that could be interrupted; back up (database dump
and Forge Command state); record the previous production commit; run relevant tests; verify migration
compatibility (non-destructive only); keep a rollback procedure.

After: verify service health; confirm the deployed commit; verify affected production functionality; check for
regressions; update Forge Command status; publish a concise deployment report (`docs/hoodoo-forge/cursor/DEPLOYMENT_STATUS.md`
and the Forge Command status document).

## Completion standard

Development -> Testing -> Commit -> Backup -> Deployment -> Production verification -> Completion report.
Reports must say separately what is implemented, tested, committed, deployed and production-verified. Do not
leave completed routine work undeployed unless a documented technical or safety blocker exists.

## Rollback

Backups are in `/home/ubuntu/hoodoo-backups/<label>/`: `prev-commit`, `db-pre.dump`, `state-pre/`.
Rollback = `git reset --hard <prev-commit>` in the production checkout, recreate `hoodoo_api`, restart
`forge-command-bridge` and `forge-command-runner`. Restore the database dump only for data problems.
