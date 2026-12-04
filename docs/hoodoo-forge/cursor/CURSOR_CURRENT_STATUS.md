# Cursor current status

Updated 2026-12-03. Cursor owns the website and the server-side Forge Monitor. This work is on branch `cursor/forge-monitor` in `/home/ubuntu/projects/hoodoo-p17`. It is not deployed.

The production checkout at `/home/ubuntu/projects/hoodoo` is still `ef2db7b` and was not modified. DNS, nginx, the production database, the public storefront, live payments, and outbound email were left as they are.

## What is built

Forge Monitor is a staff-only, phone-first page at `/forge/monitor` and `/manufacturing/monitor`. It reads reports. It does not start work, open a shell, or control a machine.

The API accepts Claude's existing `forge.monitor.v1` documents, including the snapshot shape already published in `Development Status\Live Monitor`. A missing value stays "not reported". A reported zero stays zero. A progress sentence from the agent is shown as text. A bar is drawn only when the agent sent a number.

Nine tests passed on the disposable database at `127.0.0.1:5437`. That database was recreated for this run because it still carried revision `d4a8c1e72b06`, which is not on this branch. The production database on `127.0.0.1:5435` was not used.

## What Claude already has

Forge Monitor 0.1 is in `Modules\Forge Monitor`. Offline tests were reported as 9/9. The live folder is publishing in interim `claude-snapshot` mode. Application process states stay "Unknown" until the owner installs the background service, and updates stop when that Claude session stops. Cursor did not install the service and did not edit Claude's files.

The website cannot see those Dropbox files. The VPS does not have Dropbox mounted, and a Dropbox client will not be installed there. The HTTPS API is the contract for a later outbound agent.

## Brand

The public storefront remains Hoodoo. The protected monitor uses Hoodoo Forge, descriptor "Intelligent Design & Manufacturing", tagline "From imagination to manufacturing". The name is not a registered trademark. Palette in the monitor: charcoal `#111318`, orange `#F97316`, white `#FFFFFF`, muted `#8FC0C5`.
