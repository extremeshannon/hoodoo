# Phase 5 end-to-end acceptance checklist

**Gate:** Operational mode remains **STANDBY** unless owner sets ACTIVE. Forge Command bridge does not auto-start development.

## Verified in engineering

- [x] Four-computer monitoring accepted (`COMPUTER_MONITORING_REPORT.md`)
- [x] Readiness layers separate connectivity, agents, connectors, execution
- [x] BASE Claude scope; NORTH does not inherit BASE connectors
- [x] Canonical Dropbox backup tree + deploy upload tool + DB registry
- [x] Command APIs: queue, backup-status, supervision, ai-budget, lifecycle, checkpoints
- [x] Mobile Command Center: sticky ack / check-now on narrow viewports
- [x] Machine-readable contract index under `docs/hoodoo-forge/chatgpt/`

## Requires production deploy + owner actions

- [x] Migration `d4a8f1c02e11` applied on production database
- [x] Upload `deploy-20261207T195852` (+ `deploy-20261207T211115`) verified in `forge_deploy_backups`
- [x] Phase 5 reports published to Dropbox
- [ ] **Durable deploy:** commit Phase 5 to `cursor/forge-command-on-registry` and run `deploy.sh` (hot-patch is not persistent)
- [ ] Independent ChatGPT supervisory E2E (owner session + grant + inbox)

## Explicit non-goals (this phase)

- No CLO3D process termination or ACTIVE mode by automation
- No VPS volume expansion or physical restarts via Forge Command