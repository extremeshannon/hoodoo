# Forge host telemetry

One small standard-library collector for Windows and Linux. It posts the existing `forge.monitor.v1`
heartbeat with a `telemetry` block (CPU, memory, fixed disks, uptime and boot time, NVIDIA GPU when
`nvidia-smi` exists, watched application processes, previous-shutdown verdict). The server derives
restarts, unexpected shutdowns and stopped applications by comparing consecutive heartbeats.

Unreadable metrics are omitted, never sent as zero. No listening port, no remote commands, no screenshots.

- Linux: `forge-host-telemetry.service` (HOODOO-FORGE, installed).
- Windows: `install-windows.ps1` registers a boot-time scheduled task (HOODOO-BASE, HOODOO-NORTH).
  Needs a per-computer credential from the Agents page (shown once, owner action).
- Check without sending: `python forge_host_telemetry.py --agent-id X --computer Y --dry-run --once`.
