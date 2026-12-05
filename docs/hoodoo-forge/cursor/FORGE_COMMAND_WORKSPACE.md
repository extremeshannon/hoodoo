# Forge Command acceptance workspace

Updated 2026-12-05 by Cursor. This is the controlled acceptance profile. It is not the future full-development permission set.

## Checkout

The next controlled acceptance test uses `/home/ubuntu/projects/hoodoo-dev`.

- Git metadata is an independent directory, `.git`. `rev-parse --git-dir` prints `.git`.
- HEAD is `ad8ef4d8bd72b05ded2daed5f2c8504ff9afcdc6`.
- All eight branches match `/home/ubuntu/projects/hoodoo` commit for commit: `cursor/accounts-revoke-and-lock-admin`, `cursor/forge-monitor`, `cursor/phase-16`, `cursor/phase-17`, `cursor/phases-11-15`, `cursor/phases-6-10`, `cursor/staff-only-shop-and-configurator`, and `main`.
- `main` has 15 commits and `cursor/forge-monitor` has 147 commits in both the production history and this checkout.
- There is no remote.
- `/home/ubuntu/projects/hoodoo-p17` remains in place. Its `.git` file still points at the production worktree metadata. It is not deleted or replaced.

## Files accounted for

The isolated checkout was copied from the p17 working tree, excluding Git metadata. Both trees have the same uncommitted development edits. The only extra ignored path in the isolated checkout is `.forge-scratch/`. A name scan of the isolated checkout found the application module `backend/app/mfg/secrets.py` and no copied credential files.

## Acceptance filesystem boundary

`forge-cursor` can read the development source and Git metadata. Only `.forge-scratch/` is writable by that account. The kernel ACL enforces this. The model instruction is additional, not the enforcement.

The future full-development profile would allow source edits in this checkout after a separate owner decision. That ACL is not applied.

Production `/home/ubuntu/projects/hoodoo` and `/home/ubuntu/hoodoo-secrets` remain inaccessible to `forge-cursor`.

## Rollback

1. Confirm Forge Command is stopped and no `forge-cursor` process is running.
2. Set `workspace` in `/home/ubuntu/hoodoo-secrets/forge-command/cursor-cli.json` back to `/home/ubuntu/projects/hoodoo-p17`.
3. Restart only the idle host runner so it reads that file.
4. Leave both checkouts on disk. Do not delete either tree.
5. Do not change the production checkout, the API container, or nginx.

The acceptance ACL on `hoodoo-dev` can stay in place during rollback. Restoring write access on the source is a separate decision and is not part of returning the pointer to p17.

## Prepared deployment, not executed

Production remains `ad8ef4d8bd72b05ded2daed5f2c8504ff9afcdc6`. No deployment commit has been created. The prepared change is the Forge Command working tree only. Ignored cache files are excluded. There is no Alembic migration. The database head is `c7e2a1b04d90`.

A later approved deployment would commit the listed Forge Command files, fast-forward `/home/ubuntu/projects/hoodoo` to that commit, and recreate only `hoodoo_api`. The limits file is outside git. Its workspace is already `/home/ubuntu/projects/hoodoo-dev`.

Rollback of that future deploy: fast-forward is not reversible by another fast-forward. Reset the production checkout to `ad8ef4d8bd72b05ded2daed5f2c8504ff9afcdc6` only with Shannon's approval, recreate `hoodoo_api` from that tree, and leave both development checkouts in place. To return the acceptance pointer without touching production, set the limits workspace back to `/home/ubuntu/projects/hoodoo-p17` and restart only the idle runner. The database backup for this preparation is generation `HAK-20261204T204854`.
