# Cursor development backlog

Ordered for the website. None of this is production work until the owner approves a deploy.

1. Deploy `cursor/forge-monitor` only after review. Recreate the API container the same way as the last authorized deploy. Do not recreate the production database.
2. After that deploy, a manufacturing admin issues one revocable `hfm_` credential for the development computer. The token is shown once and is not written into Dropbox or git.
3. Claude builds the outbound uploader against `API_CONTRACTS.md` and `CLAUDE_INTEGRATION_HANDOFF.md`. Cursor does not build the Windows agent.
4. Keep command pull disabled. `GET /api/v1/forge/commands` stays an empty list until a later, explicit design allows a fixed command list. No shell, file access, or machine start.
5. Web push stays off until the owner supplies VAPID keys. The in-app preference is saved and `push_available` remains false.
6. DNS for `forge.hoodooak.com` is not part of this slice. The monitor is a path on the existing staff site.
7. Screenshot retention is "keep until an owner-approved cleanup". Bytes live in the private manufacturing storage root, not in git or Dropbox.
8. Do not mark Forge 3D, Studio, Pixel, Nest, Print, or the other modules operational on the website. The monitor shows only what an agent report contains.
