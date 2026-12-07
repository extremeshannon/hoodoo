# Deployment status

## 2026-12-07 deployment report (standing authorization in force)

Previous production commit `11bc63e`. Deployed `32eb56c` (includes `c8392d9` Windows telemetry package, `40bf711` computer registration controls, and the standing-authorization record plus `tools/forge-deploy/deploy.sh`). Authorization: `docs/hoodoo-forge/STANDING_DEPLOYMENT_AUTHORIZATION.md`.

| Item | Implemented | Tested | Committed | Deployed | Production-verified |
| --- | --- | --- | --- | --- | --- |
| Development grant (FC-03) and dispatch pipeline | yes | yes (26 tests) | yes | yes | grant endpoint answers 401 signed out; panel present in served page; live Cursor round trip pending owner grant |
| Computer registration controls (register, generate, rotate, revoke, verify, instructions) | yes | yes | yes | yes | endpoints answer 401 signed out; panel present in served page; owner-signed-in click-through pending |
| Windows telemetry package in Dropbox `/Hoodoo Forge/Modules/Forge Monitor/windows-telemetry/` | yes | server side yes; PowerShell not run on Windows | yes | published | install on NORTH and BASE pending owner credentials |
| Status document | yes | yes | yes | yes | shows commit `32eb56c`, development grant, agent availability, audit |

Backups: `/home/ubuntu/hoodoo-backups/deploy-20261207T071459/` (database dump, Forge Command state, previous commit). No migration. No assignment was running. Bridge reported one transient `URLError` while the API restarted and recovered on the next tick. Full test suite 173 passed before deploy.

Rollback: `git reset --hard 11bc63e` in the production checkout, recreate `hoodoo_api`, restart `forge-command-bridge` and `forge-command-runner`.

---

Updated 2026-12-04.

Forge Monitor, the credential page, the staff home, and the library pages through Connect, patterns, suppliers, requirements, and planned Stitch are in the production checkout at `1b78b23`. Connect has no jobs and no write route. They do not change the www storefront. No nginx or DNS edit. No new migration. Storefront off, live payments off, email sink. `hoodoo_api` was recreated for the supplier and requirement pages. `hoodoo_db` was not. Signed-out `/forge/connect`, `/forge/suppliers`, and `/forge/requirements` redirect to login.

`hoodoo_db` start time remains 2026-09-04T06:04:38Z. Alembic head `f4c2a8e91b06`.

Agent `forge-agent-51982cd23578` is active. Its token is not in this file.
