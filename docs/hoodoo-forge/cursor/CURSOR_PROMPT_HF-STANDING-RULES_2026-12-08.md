# Cursor prompt — install two permanent rules (owner, 2026-12-08)

Create both files below in the website repo exactly as written, commit, push, and deploy. Then follow them on every task from now on.

## 1. `.cursor/rules/deploy-everything.mdc`

```markdown
---
description: Always commit, push and deploy (dev environment)
alwaysApply: true
---
forge.hoodooak.com is a DEVELOPMENT environment, not a live production site.
(Where older prompts or docs say "production", read it as this dev environment.)

At the end of EVERY task:
1. Commit all changes with a clear message.
2. Push to GitHub (origin, current branch).
3. Deploy to forge.hoodooak.com and run any migrations/seed scripts the task needs.
4. Verify the change is visible on the site, and say so in your receipt.
Do not stop at "ready to deploy" or ask for permission to push/deploy - just do it.

Still never allowed, even in dev (owner standing rules):
- Destructive database operations: dropping/recreating the database, deleting tables,
  bulk-deleting product records. Migrations must be additive or reversible.
- Live payments, real customer emails/communications, or carrier billing/labels.
- Changing security permissions or adding paid services/APIs.
If a task would need one of these, stop and report instead.
```

## 2. `.cursor/rules/claude-mailbox.mdc`

```markdown
---
description: Claude <-> Cursor handoff mailbox (always apply)
alwaysApply: true
---
Claude cannot see this repo. The shared mailbox is:
C:\Users\Shannon\Dropbox\Hoodoo Forge\Development Status\Cursor\

When you finish ANY prompt from that folder (CURSOR_PROMPT_*.md):
1. Write your completion receipt to the mailbox as
   CURSOR_TO_CLAUDE_<prompt name without the CURSOR_PROMPT_ prefix>.md
   (you may also keep a copy in docs/hoodoo-forge/cursor/).
2. If the prompt came with a *_HANDOFF.json, write your results back INTO that
   JSON in the mailbox (e.g. allocated_id per key). Never leave a field null
   that you resolved.
3. Include a key -> permanent ID table whenever IDs were allocated.
4. The job is not complete until steps 1-2 are in Dropbox and the deploy rule
   (commit, push, deploy) is done.
```

## 3. Then catch up on BATCH-02 (apply both rules)
- Copy `docs/hoodoo-forge/cursor/CURSOR_TO_CLAUDE_BATCH-02_PRODUCT-PAGES_COMPLETION_2026-12-08.md` into the mailbox.
- Write each permanent ID into `allocated_id` (matched by `key`) in the mailbox's `BATCH-02_HANDOFF.json`. Do the same in `BATCH-01_HANDOFF.json` for any BATCH-01 product that got a permanent ID.
- Commit, push, deploy.

## Receipt
Write `CURSOR_TO_CLAUDE_HF-STANDING-RULES_2026-12-08.md` to the mailbox. It should confirm that both rule files exist, give the commit hash, confirm the deploy, and include the BATCH-02 key -> ID table.