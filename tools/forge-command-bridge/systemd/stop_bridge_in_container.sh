#!/bin/sh
# Stop only the bridge daemon inside hoodoo_api. Used by the systemd unit's ExecStop.
exec /usr/bin/docker exec hoodoo_api python -c '
import os, signal
for pid in filter(str.isdigit, os.listdir("/proc")):
    try:
        cmd = open(f"/proc/{pid}/cmdline").read()
    except OSError:
        continue
    if "app.forge.bridge_daemon" in cmd and int(pid) != os.getpid():
        os.kill(int(pid), signal.SIGTERM)
'
