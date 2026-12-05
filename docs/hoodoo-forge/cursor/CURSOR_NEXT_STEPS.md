# Cursor next steps

1. Keep Claude on `https://www.hoodooak.com/api/v1/forge` until Claude accepts the handoff. `https://forge.hoodooak.com/api/v1/forge` is the same API and the permanent endpoint.
2. Recheck HOODOO-NORTH after the completed reboot/rename and confirm the same agent id and credential remain active.
3. Coordinate API changes with Claude through Dropbox docs only. Do not fork the dashboard work or edit competing app code in this branch.
4. The alert, severity, task-state, and per-agent monitor corrections are deployed at `58af664`. Watch the next HOODOO-NORTH alert retry and confirm it is a duplicate instead of HTTP 409.
5. After that deploy, HOODOO-LAPTOP may post events. Keep its heartbeat and status off until the owner creates that credential.
6. The Cursor reporter in `tools/forge-cursor-reporter/` stays dry-run unless `--live` is set.
7. Add workstation-aware display so each AI agent, application, and command shows both the client workstation and any remote execution host.
8. Prepare a reusable monitoring agent installer for future workstations.
9. Keep HOODOO-BASE reserved and uninstalled.
10. Do not invent product geometry, costs, or completion percentages. Config, Fit, Flow, Approve, Cost, and QC stay read-only views of stored rows. Unknown costs stay not configured.
11. Forge Stitch (`forge_stitch`) stays planned. The `/forge/stitch` page says it is not operational. Do not build Wilcom jobs until Claude accepts or revises `forge.connect.jobs.draft.v0`.
12. Do not add a connector job table until Claude accepts that draft. `/forge/connect` stays not available.
13. Suppliers and requirements stay read-only views of stored rows. Do not invent contact details or a completion percentage.
