# Deployment status

Forge Monitor is not deployed.

| Item | State |
| --- | --- |
| Development branch | `cursor/forge-monitor` in `/home/ubuntu/projects/hoodoo-p17`, based on `ef2db7b`, with uncommitted Forge Monitor files |
| Production checkout | `/home/ubuntu/projects/hoodoo`, `ef2db7b`, clean, not modified by this work |
| Production database | Not migrated. Still at `ae215337cda0`. Container was not recreated |
| API container | Not recreated for Forge Monitor |
| DNS and nginx | Unchanged. `forge.hoodooak.com` was not added |
| Public storefront | Unchanged and still Hoodoo |
| Live payments | Unchanged |
| Outbound email | Unchanged |
| Tests | 9 passed on disposable Postgres `127.0.0.1:5437` |

The earlier manufacturing handoff deploy is a separate event. Its backup id was `HAK-20261203T124031`. This Forge Monitor work does not have a new backup because nothing was deployed and no production data was changed.

An authorized deploy later would ship this branch, run `f4c2a8e91b06` as part of the existing API startup, and recreate only the API container. It would not recreate the database and would not enable the storefront, payments, or outbound email.
