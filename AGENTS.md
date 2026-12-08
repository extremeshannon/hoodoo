# Hoodoo Forge agent notes

**Standing development authorization** (owner, 2026-12-08): implement, test, commit, push, and deploy approved
Hoodoo Forge work using the standard procedure without per-change owner approval. Complete assignments through
production verification. See `docs/hoodoo-forge/STANDING_DEPLOYMENT_AUTHORIZATION.md`.

**Deploy:** `tools/forge-deploy/deploy.sh <branch>` from the production checkout (`/home/ubuntu/projects/hoodoo`).

**Not autonomous:** physical computer restarts, paid capacity/subscriptions, destructive DB ops, expanding security
permissions, Forge Command operational mode changes, or bypassing grant/mode enforcement (see standing doc §5–6).