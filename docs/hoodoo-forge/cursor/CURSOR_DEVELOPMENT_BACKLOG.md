# Cursor development backlog

Updated 2026-12-04 after the workstation assignment corrections.

1. Fix duplicate alert submissions and HTTP 409 conflicts. Keep one authoritative alert ingestion path and preserve idempotent retries.
2. Correct alert severity normalization and dashboard totals so every alert is counted.
3. Correct stale current-task reporting with a task timestamp and explicit current, last known, idle, and unknown states.
4. Keep the actual API rate limits documented and enforced in the shared contract: heartbeat 3 s, status 10 s, screenshot 2 s, and events 1 s per agent per type.
5. Verify recovery after a full Windows reboot and hostname change on HOODOO-NORTH. Preserve the existing agent identity and credential.
6. Keep the permanent HOODOO-NORTH agent identity `forge-agent-51982cd23578` and its credential. Do not rotate or replace them for hostname changes.
7. Complete the independent HOODOO-LAPTOP monitoring agent and Cursor activity reporter without posting heartbeat or status until the dashboard is per-agent.
8. Display where each AI agent, application, and command is running, distinguishing the workstation hosting the AI client from the server executing remote commands.
9. Prepare a reusable monitoring agent installer for future workstation additions.
10. Keep HOODOO-BASE reserved with no monitoring software installed yet.
11. Coordinate API changes with Claude through Dropbox docs only. Do not create competing workers or edit the dashboard worker's application code in this branch.
12. Enter the stated printer and laser facts into the equipment library only when the owner wants those rows. Ruida model and heat-transfer specs stay unknown.
13. Keep Vault on the existing product and file pages. Do not add a second filing system.
14. Forge Config, Fit, Flow, Connect, Approve, Cost, and QC stay unavailable until real records support them.
15. A physical iPhone install of the monitor was not done from the server.
