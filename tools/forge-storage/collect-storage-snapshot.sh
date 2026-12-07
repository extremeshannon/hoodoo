#!/bin/sh
# Host-side VPS storage snapshot for Forge Command. Run from cron/systemd (no secrets).
set -u
OUT="${MFG_STORAGE_ROOT:-/home/ubuntu/hoodoo-mfg-store}/forge-command/storage-snapshot.json"
TMP="${OUT}.tmp"
mkdir -p "$(dirname "$OUT")"
df -B1 --output=size,used,avail,pcent,target / 2>/dev/null | tail -1 | awk '
{
  gsub("%","",$4);
  printf "{\"root_disk\":{\"total_bytes\":%s,\"used_bytes\":%s,\"available_bytes\":%s,\"used_percent\":%s,\"mount\":\"%s\"}}\n", $1,$2,$3,$4,$5
}' > "$TMP.partial" || exit 1
du_bytes() { du -sb "$1" 2>/dev/null | awk '{print $1}'; }
BACKUPS=$(du_bytes /home/ubuntu/hoodoo-backups)
MFG=$(du_bytes /home/ubuntu/hoodoo-mfg-store)
DOCKER=$(du_bytes /var/lib/docker 2>/dev/null)
JOURNAL=$(du_bytes /var/log/journal 2>/dev/null)
python3 - <<PY
import json, time
from pathlib import Path
disk = json.loads(Path("$TMP.partial").read_text())
pct = float(disk["root_disk"]["used_percent"])
warnings = []
for name, bound in [("advisory",70),("warning",80),("critical",90),("emergency",95)]:
    if pct >= bound:
        warnings.append({"code": f"disk_{name}", "used_percent": pct, "threshold": bound})
def b(v):
    return int(v) if v and str(v).isdigit() else None
payload = {
    "schema": "forge.storage.v1",
    "state": "reported",
    "collected_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
    "root_disk": disk["root_disk"],
    "consumers": {
        "hoodoo_backups_bytes": b("$BACKUPS"),
        "mfg_store_bytes": b("$MFG"),
        "docker_bytes": b("$DOCKER"),
        "journal_bytes": b("$JOURNAL"),
    },
    "warnings": warnings,
    "thresholds": {"advisory": 70, "warning": 80, "critical": 90, "emergency": 95},
}
Path("$TMP").write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n")
PY
mv "$TMP" "$OUT"
chmod 644 "$OUT"