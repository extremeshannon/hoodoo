# HOODOO-LAPTOP Windows telemetry installer — published

**Date:** 2026-12-07 UTC  
**Package version:** 1.1.1 (`forge-windows-telemetry`)  
**Agent identity:** `forge-agent-hoodoo-laptop`

## Dropbox location (published)

```text
/Hoodoo Forge/Modules/Forge Monitor/windows-telemetry/
```

**New file:** `Install Forge Telemetry - HOODOO-LAPTOP.cmd`  
**Updated:** `Install-ForgeTelemetry.ps1`, `README_WINDOWS_INSTALL.md`, `MANIFEST.json`  
**Unchanged collector:** `forge_host_telemetry.py` 1.1.0 (hashes in `MANIFEST.json`)

Upload verified from production API container 2026-12-07.

## Owner installation (HOODOO-LAPTOP)

1. Ensure the Windows PC name is exactly **HOODOO-LAPTOP** (`Settings → System → About → Rename this PC`).
2. Forge Command → **Computers** → **HOODOO-LAPTOP** → **Install** or **Rotate credential** — copy the one-time `hfm_…` token (not stored in Dropbox).
3. On the laptop, open the synced folder  
   `Hoodoo Forge\Modules\Forge Monitor\windows-telemetry\`
4. Right-click **`Install Forge Telemetry - HOODOO-LAPTOP.cmd`** → **Run as administrator** → paste token at the hidden prompt.
5. Confirm output includes **Connectivity verified**.
6. Verify in Forge Command → **Infrastructure** / **Computers**: HOODOO-LAPTOP online with CPU/memory/disk telemetry within ~1 minute.

No computer restart is required.

## Safety features (1.1.1)

- Hostname must match `HOODOO-LAPTOP` (prevents BASE/NORTH/LAPTOP mix-ups).
- Refuses install if another `hoodoo-*.token` or foreign `*.state.json` exists.
- Dry-run collector check, then one live heartbeat before finishing.
- Scheduled task auto-restarts on failure; does not alter Cursor/Claude/CLO3D.

## Credential note

Registration exists in production (`forge-agent-hoodoo-laptop`). If the earlier VPS-side token file was not retained, **rotate** in Forge Command and use the new token at install time.

## Repo / publish tooling

- Sources: `tools/forge-host-telemetry/windows/`
- Publish: `tools/forge-host-telemetry/publish_windows_telemetry.py` (Dropbox API via manufacturing connection)