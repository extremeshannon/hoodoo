# Forge Cursor reporter

Standalone, standard-library Python. Reports Cursor activity metadata for HOODOO-LAPTOP to Forge Monitor. Plan: `docs/hoodoo-forge/cursor/HOODOO_LAPTOP_PLAN.md`.

- Dry-run by default. `--live` is required to send anything.
- Credential only from `FORGE_AGENT_TOKEN` or the file named by `FORGE_AGENT_TOKEN_FILE` (outside git, mode 600). The token is never printed.
- Default agent id `forge-agent-hoodoo-laptop`. Hoodoo Base ids are refused.
- Default channels are `events,tests`. Heartbeat and status still need `--allow-status-takeover` until this build is deployed and the owner creates the laptop credential. The primary card stays on HOODOO-NORTH.
- Sends branch, task sentence, test counts, last commit SHA, and UTC times. No code, files, diffs, or secrets.

```
python forge_cursor_reporter.py --repo /path/to/repo --task "Build the Forge dashboard" \
  --test-result-file /path/to/last_test.json
```

`last_test.json` looks like `{"passed": 29, "failed": 0, "ts_utc": "2026-12-04T22:00:00Z"}`.
