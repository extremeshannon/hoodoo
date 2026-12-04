# Cursor development backlog

Updated 2026-12-04 after the workstation assignment corrections.

1. Deployed at `58af664`: one alert row per agent and id. The same message from status notifications and `POST /alerts` is a duplicate retry. A different message remains HTTP 409.
2. Deployed at `58af664`: every alert severity is counted. High maps to critical, warning stays warning, and other reported severities such as normal map to info.
3. Deployed at `58af664`: `current_task` has a timestamp and is current, last known, idle, or unknown. An old task stays last known when a newer agent reports.
4. Unchanged and still enforced: heartbeat 3 s, status 10 s, screenshot 2 s, and events, tests, milestones, owner actions, and alerts 1 s per agent per type.
5. Verify recovery after a full Windows reboot and hostname change on HOODOO-NORTH. Preserve the existing agent identity and credential.
6. Keep the permanent HOODOO-NORTH agent identity `forge-agent-51982cd23578` and its credential. Do not rotate or replace them for hostname changes.
7. Complete the independent HOODOO-LAPTOP monitoring agent and Cursor activity reporter without posting heartbeat or status until the dashboard is per-agent.
8. Display where each AI agent, application, and command is running, distinguishing the workstation hosting the AI client from the server executing remote commands.
9. Prepare a reusable monitoring agent installer for future workstation additions.
10. Keep HOODOO-BASE reserved with no monitoring software installed yet.
11. Coordinate API changes with Claude through Dropbox docs only. Do not create competing workers or edit the dashboard worker's application code in this branch.
12. The equipment page reads stored library rows and keeps the stated printer and laser facts as notes. Do not insert those notes as rows unless the owner asks. Ruida model and heat-transfer specs stay unknown.
13. Forge Vault reads the existing product and file records at `/forge/vault`. Do not add a second filing system. Materials reads stored rows at `/forge/materials`. Missing cost and stock stay unknown.
14. Config, Fit, Flow, Approve, Cost, and QC read stored rows. Forge Connect is a not-available page plus draft `forge.connect.jobs.draft.v0`. No job table. Forge Stitch stays planned at `/forge/stitch`. Stored patterns are readable at `/forge/patterns` and are not approved there.
15. A physical iPhone install of the monitor was not done from the server.

<!-- BEGIN Forge Stitch (planned) section (added 2026-12-04) -->
## Forge Stitch (planned) — implementation tasks

Status: documented only. Not operational. Plan: `FORGE_STITCH.md`. Do not invent stitch counts, prices, hoop sizes, thread brands, or Wilcom license details. Do not compete with the active Vault/Materials/Equipment dashboard work.

16. Register Forge Stitch (`forge_stitch`) as a planned module in architecture/registry docs; keep UI labeled not available until real records exist.
17. Define customer embroidery ordering for customer-supplied garments and Hoodoo-supplied products (standalone service or additional operation on apparel, skydiving suits, Ultimate Paw Covers, other goods).
18. Add artwork upload, garment placement, embroidery dimensions, thread color selection, quantity, and personalization roster flows (schemas TBD).
19. Add digitizing charges and configurable stitch-based pricing hooks once the owner supplies values; wire through Cost/Config when those modules have real records.
20. Build customer approval sheets with revision-bound approvals (Approve integration).
21. Build embroidery design library with customer ownership and access controls; store native EMB masters and machine-specific derivatives in Vault (no second vault).
22. Add embroidery machine and hoop profiles via Equipment; track thread, backing, topping, needle, and consumable inventory via Materials.
23. Produce embroidery production tech packs (Docs); first-piece sew-out inspection and production release/QC (QC/Flow).
24. Support repeat orders that reuse previously approved embroidery designs.
25. Deliver digital operator views suitable for iPad use.
26. Draft versioned Wilcom connector job contracts with Claude under `/api/v1/forge`; reuse forge agent auth patterns; no production credentials in Dropbox or Git.
27. Evaluate legacy `embroidery.html` / staff decoration tooling later as input only — it does not complete Forge Stitch.
<!-- END Forge Stitch (planned) section -->
