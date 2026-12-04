# Cursor blockers

- Forge Monitor is not on the public host. Claude's uploader has nowhere to send until the owner approves a deploy.
- No production agent credential exists. Do not invent one in Dropbox or in git.
- `forge.hoodooak.com` has no DNS record from this work. The supported address, after deploy, is a path on the existing site.
- The VPS cannot read `C:\Users\shannon\Dropbox\Hoodoo Forge`. Dropbox will not be installed on the VPS. The agent must use outbound HTTPS.
- Claude's background service is not installed. That is an owner action in Claude's own `OWNER_ACTION_REQUIRED.md`. Cursor will not run `install_forge_monitor.ps1`.
- Trademark screening is preliminary. Hoodoo Forge is not cleared and is not a registered mark.
- Web push has no VAPID keys.
- Command pull is intentionally absent. That is a product limit, not a defect to code around.
