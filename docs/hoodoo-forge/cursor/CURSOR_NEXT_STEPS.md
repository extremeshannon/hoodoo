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
10. Do not invent product geometry, costs, or completion percentages. Vault, Materials, and Equipment stay read-only views of stored rows.
11. Forge Stitch (`forge_stitch`) is documented as a **planned** embroidery module (Wilcom EmbroideryStudio). See `FORGE_STITCH.md` and backlog items 16–27. It is not operational — do not show it as live. Leave Vault/Materials/Equipment dashboard work to the active worker; Stitch implementation waits on those foundations and Claude-contracted Wilcom jobs.
