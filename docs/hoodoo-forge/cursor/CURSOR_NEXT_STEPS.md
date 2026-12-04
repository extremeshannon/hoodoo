# Cursor next steps

1. Keep Claude on `https://www.hoodooak.com/api/v1/forge` until Claude accepts the handoff. `https://forge.hoodooak.com/api/v1/forge` is the same API and the permanent endpoint.
2. Recheck HOODOO-NORTH after the completed reboot/rename and confirm the same agent id and credential remain active.
3. Coordinate API changes with Claude through Dropbox docs only. Do not fork the dashboard work or edit competing app code in this branch.
4. Fix duplicate alert submissions, HTTP 409 conflicts, and severity normalization in one authoritative alert ingestion path.
5. Add task timestamps plus explicit current / last known / idle / unknown task states.
6. Finish the independent HOODOO-LAPTOP monitoring agent and Cursor activity reporter. Keep heartbeat and status off until the dashboard is per-agent.
7. Add workstation-aware display so each AI agent, application, and command shows both the client workstation and any remote execution host.
8. Prepare a reusable monitoring agent installer for future workstations.
9. Keep HOODOO-BASE reserved and uninstalled.
10. Do not invent product geometry, costs, or completion percentages.
