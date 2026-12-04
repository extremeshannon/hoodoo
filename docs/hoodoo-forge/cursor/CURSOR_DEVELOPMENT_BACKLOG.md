# Cursor development backlog

Updated 2026-12-04 after the workstation assignment corrections.

1. Done in this branch, pending deploy: one alert row per agent and id. The same message from status notifications and `POST /alerts` is a duplicate retry. A different message remains HTTP 409.
2. Done in this branch, pending deploy: every alert severity is counted. High maps to critical, warning stays warning, and other reported severities such as normal map to info.
3. Done in this branch, pending deploy: `current_task` has a timestamp and is current, last known, idle, or unknown. An old task stays last known when a newer agent reports.
4. Unchanged and still enforced: heartbeat 3 s, status 10 s, screenshot 2 s, and events, tests, milestones, owner actions, and alerts 1 s per agent per type.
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
