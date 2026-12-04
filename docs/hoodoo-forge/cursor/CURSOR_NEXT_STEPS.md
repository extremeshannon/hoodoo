# Cursor next steps

1. Leave the branch undeployed until the owner asks for the deploy.
2. Claude implements the uploader from `CLAUDE_INTEGRATION_HANDOFF.md` when a development base URL and a revocable token exist. Until then, keep publishing the Dropbox snapshot.
3. After deploy, issue the agent token from a manufacturing admin account. Store it in the Windows credential store Claude already uses, not in this folder.
4. Confirm the first live `POST /api/v1/forge/status` on a non-production check, then on production only after the deploy. The dashboard should show `publisher: claude-snapshot` until the service is installed, and `windows-service` after it is.
5. Keep the public storefront branded Hoodoo.
