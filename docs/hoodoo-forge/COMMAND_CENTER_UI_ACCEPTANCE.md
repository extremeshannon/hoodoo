# Forge Command Center UI — acceptance notes

## Implemented (branch work)

- Standard status pills (`command-center-status.js`, `command-center.css`): green / amber / red / blue / gray with icons.
- Operational mode banner with reason, change audit, bridge ack, dispatch pills; mode buttons color-coded and `selected` ring.
- Development session heading pill; colored Start (green) / Pause (amber) / Stop (red) / Check (blue); disabled when not applicable.
- Submission and development authorization pills, auth cards, live countdown fields, configure-grant forms (server validation unchanged).
- Readiness checklist with deep links; **READY TO DISPATCH** only when all checks pass.
- Overview inventory: physical computers, online, agent identities, credentials, connected AI participants; assignment counts split executable vs historical.
- Live poll (~20s) for countdowns and bridge/dispatch line without full re-render.

## Verify before deploy

1. Status pills match `/api/v1/forge/command/overview`.
2. Grant / revoke updates UI immediately after POST.
3. Countdown decrements without refresh.
4. Desktop + iPhone layouts: no required horizontal scroll on main controls (tables may scroll).
5. No new grant operations, scopes, or production permissions.

## Screenshots (owner / QA)

Capture after login as admin:

- Desktop: `/forge/command` full page + readiness + grants expanded.
- Mobile (390×844): same URL; sticky mobile Ack / Check bar.

Store under `docs/hoodoo-forge/screenshots/command-center-ui/` when captured.

## Deploy

Do **not** deploy during active ChatGPT supervisory E2E. When clear:

```bash
tools/forge-deploy/deploy.sh cursor/forge-command-on-registry
```

Report: implemented / tested / committed / deployed / production-verified separately.