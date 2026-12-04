# ChatGPT handoff

Written 2026-12-03 by Cursor. The roadmap files under `Roadmap\` were not edited.

## Boundaries

- Cursor: website, API, database migration, and the phone dashboard.
- Claude: the Windows agent, CLO3D connectors, and `Development Status\Live Monitor`.
- ChatGPT: architecture coordination. Cursor is not replacing the roadmap.

## Current split

Claude's monitor 0.1 already writes `forge.monitor.v1` snapshots to Dropbox. The website now accepts those documents on `/api/v1/forge/`. Nothing is deployed, so the live site does not receive them yet.

The phone page follows the supplied mockup's layout: Overview, Activity, Screens, Roadmap, and More. It does not copy the mockup's sample counts. Empty data is "not reported". The live snapshot's own sentence, `6 of 11 planned tasks done (55%)`, is displayed as text when that document is posted. The page does not turn that sentence into a bar.

Public pages stay Hoodoo. Hoodoo Forge is the protected platform name and is not marked as a registered trademark.

## Decisions Cursor made

- One status post carries the whole snapshot. Separate event posts exist for incremental updates.
- Bearer tokens prefixed `hfm_`, shown once, revocable. Not HMAC, and not a staff password.
- Read access is the existing `mfg.view` grant, by session cookie or staff bearer token, so an iPhone login works.
- Command pull is disabled.
- Web push is not configured.
- `forge.hoodooak.com` is not being created in this slice.

## What should not be duplicated

Do not add a second monitor schema. Do not store agent tokens or screenshot bytes in Dropbox. Do not describe Forge 3D or the later modules as operational on the website. Claude's status note is the source for local module progress.
