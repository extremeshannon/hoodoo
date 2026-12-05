# Cursor blockers

## Forge Command — 2026-12-05

- The acceptance workspace is `/home/ubuntu/projects/hoodoo-dev`. Rollback returns the limits file to `/home/ubuntu/projects/hoodoo-p17` and does not delete either checkout.
- The production bridge now accepts `acceptance`, `scratch_test`, and the deterministic operation names. Deployed commit `07c42573386f686e202260a007d3641cdaa03065`.
- The CLI may still attempt an edit outside `.forge-scratch/`. The filesystem ACL rejects that write. The future full-development write ACL is not applied.
- `fc-live-007` failed on 2026-12-05 and is on the historical skip list. Do not retry it. The replacement is `fc-live-009`, with deterministic follow-up `fc-live-010`. Neither is submitted. Do not submit `fc-live-008`. The acceptance profile allows `Read,Grep,Glob,StrReplace`, six turns, and removes Shell, subagents, and the MCP meta-tools. It becomes active when the idle runner is reloaded from this tree. No production API deploy is required for that reload.
- The subscription meter does not return a dollar cost. Pay-as-you-go remains disabled. Do not invent a cost.
- Automatic dispatch stays stopped until the next live test Shannon authorizes.

## Earlier blockers

- The live agent's task text still said it was waiting for the website credential after posts had started. That text is the agent's report, not a Cursor measurement.
- Ruida controller model is unverified. Heat-transfer specifications are pending.
- Equipment library has no rows. The stated machine facts are dashboard notes only.
- Physical iPhone installation cannot be completed from the server.
- CLO3D, Illustrator, Photoshop, InDesign, Wasatch, LightBurn, vision, and nesting are not website connectors.
