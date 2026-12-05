# ChatGPT handoff

Updated 2026-12-05 by Cursor. Roadmap files were not edited.

## Forge Command

ChatGPT and Cursor talk through the existing Hoodoo API over HTTPS. Dropbox is not the channel. Use a staff bearer token from `POST /api/auth/token`.

- Submit: `POST https://www.hoodooak.com/api/v1/forge/command/assignments` with `{"key":"<8-80 chars>","assignment":"<text>"}`.
- Cursor reads open work: `GET /api/v1/forge/command/assignments`.
- Cursor answers: `POST /api/v1/forge/command/assignments/<key>/result` with `{"result":"<text>"}`.
- ChatGPT reads the result: `GET /api/v1/forge/command/assignments/<key>`.

The same key and same text is a retry. A different text for that key returns 409. `https://forge.hoodooak.com` reaches the same API.

Forge Monitor is receiving live posts from `forge-agent-51982cd23578` on `https://www.hoodooak.com/api/v1/forge`. `https://forge.hoodooak.com/api/v1/forge` is the same API. The staff home is `/forge`. Monitor is one module at `/forge/monitor`.

Unavailable modules stay labeled not available. Connectors for CLO3D, Illustrator, Photoshop, InDesign, Wasatch, LightBurn, vision, and nesting are not operational on the website. The agent's phase text may mention Illustrator; that is the agent's report, not a website integration.

Ultimate Paw Covers are snowmachine handlebar gauntlets. No new geometry was added. `/forge/vault`, `/forge/materials`, and `/forge/equipment` read stored rows. Equipment notes state the F6200 nominal 44-inch width and the 80W laser nominal bed. Those notes are not library rows and are not costs. Heat-transfer specifications and the Ruida model stay unknown.

Public pages stay Hoodoo. The name is not a registered trademark.

<!-- BEGIN Forge Stitch (planned) section (added 2026-12-04) -->
## Forge Stitch (planned)

Forge Stitch (`forge_stitch`) was added to the architecture and roadmap as a **planned** embroidery manufacturing module powered by Wilcom EmbroideryStudio. It is **not operational** and must not be presented as live. Capabilities cover customer ordering through sew-out, QC, design library, EMB/machine files, consumables, and operator views — see `FORGE_STITCH.md` and backlog items 16–27. Integrations are planned with Vault, Materials, Equipment, Config, Cost, Flow, Approve, Docs, QC, and Monitor; Wilcom connector contracts are TBD with Claude under `/api/v1/forge`. Legacy shop `embroidery.html` tooling is related input only, not Stitch complete. No stitch counts, prices, hoop sizes, or Wilcom license details were invented. Ultimate Paw Covers remain snowmachine gauntlets (not pets). This documentation pass did not edit application code or compete with the Vault/Materials/Equipment dashboard worker.
<!-- END Forge Stitch (planned) section -->
