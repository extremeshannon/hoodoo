# Owner action required

Cursor can keep building without these. They are the decisions only the owner can make.

## From Claude, unchanged

Claude's own note is `Development Status\OWNER_ACTION_REQUIRED.md`. Cursor did not edit it. As of Claude's 22:25 AKST status, three items were waiting:

- Install Forge Monitor with the one-line installer in `Modules\Forge Monitor`.
- Restart Claude Desktop.
- Restart the CLO bridge. Claude reported construction features at 8/9, with the last step waiting on that restart.

Cursor did not run the installer, restart Claude, or restart the bridge.

## From Cursor

- Approve a deploy of `cursor/forge-monitor` before it can be opened on the phone against the live site.
- After that deploy, ask a manufacturing admin to create the agent credential. It is shown once.
- Decide later whether `forge.hoodooak.com` should exist. It is not required for the path `/forge/monitor`.
- Supply VAPID keys only if phone push is wanted. The page works without them.
- Trademark review is still preliminary. Do not treat Hoodoo Forge as registered.

No production password, backup key, or Dropbox token belongs in this folder.
