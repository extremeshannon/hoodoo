#!/usr/bin/env python3
"""Forge host telemetry collector (Windows and Linux, Python 3.9+, standard library only).

Posts a forge.monitor.v1 heartbeat carrying a `telemetry` block to the existing Forge Monitor API.
It is the same endpoint, credential and schema used by every other Forge Monitor agent. It does not
open a listening port, run commands from the server, capture screens, or read file contents.

What it measures
  CPU percent, memory, fixed disks, uptime and boot time, NVIDIA GPU (only if nvidia-smi exists),
  whether named applications have a running process, and how the previous shutdown ended.

Honesty rules
  A metric that cannot be read is left out. It is never sent as 0. If no GPU tool exists the
  `gpus` list is empty, which the dashboard shows as "unsupported", not as 0 percent.
  `previous_shutdown` is `clean` only when this collector itself recorded a graceful stop before the
  boot changed, `unexpected` when it was running and the boot changed with no graceful stop, and
  `unknown` when there is no history. On a computer shutdown it announces `shutting_down` or
  `restarting`; a plain stop of this collector announces nothing about the computer.

Credential
  FORGE_AGENT_TOKEN or FORGE_AGENT_TOKEN_FILE (a file outside any git work tree). Never printed.

Examples
  python forge_host_telemetry.py --agent-id forge-agent-hoodoo-base --computer HOODOO-BASE --dry-run --once
  python forge_host_telemetry.py --agent-id forge-agent-hoodoo-forge --computer HOODOO-FORGE --loop \
      --token-file /home/ubuntu/hoodoo-secrets/forge-command/monitor.token --watch docker=dockerd
"""

from __future__ import annotations

import argparse
import json
import os
import platform
import shutil
import signal
import subprocess
import sys
import time
import traceback
import urllib.error
import urllib.request
import uuid
from datetime import datetime, timezone
from pathlib import Path

SCHEMA = "forge.monitor.v1"
TELEMETRY_SCHEMA = "forge.host.telemetry.v1"
DEFAULT_BASE = "https://forge.hoodooak.com/api/v1/forge"
IS_WINDOWS = os.name == "nt"
COLLECTOR_VERSION = "1.1.0"  # 1.1.0: every metric is collected independently; failures are reported per metric
MIN_INTERVAL = 5  # the server limits heartbeats to one per 3 seconds per agent


def utc_now() -> datetime:
    return datetime.now(timezone.utc).replace(microsecond=0)


def iso(value: datetime) -> str:
    return value.strftime("%Y-%m-%dT%H:%M:%SZ")


class Unavailable:
    """Per-metric failures. A metric that cannot be read is named here and left out; it never stops the others."""

    def __init__(self):
        self.reasons = {}
        self.tracebacks = {}

    def note(self, name, reason, exc=None):
        self.reasons[name] = str(reason)[:160]
        if exc is not None:
            self.tracebacks[name] = "".join(traceback.format_exception(type(exc), exc, exc.__traceback__))

    def call(self, name, fn, *args):
        try:
            return fn(*args)
        except Exception as exc:  # noqa: BLE001 - deliberately broad: one metric must never fail the collector
            self.note(name, f"{type(exc).__name__}: {exc}", exc)
            return None


def _run(command, timeout):
    """Run a helper program. Output is decoded leniently: an odd byte in a process or device name is not an error."""
    done = subprocess.run(command, capture_output=True, timeout=timeout)
    done.stdout = (done.stdout or b"").decode("utf-8", "replace")
    done.stderr = (done.stderr or b"").decode("utf-8", "replace")
    return done


# -- Linux ------------------------------------------------------------------------------------------

def _linux_cpu_times():
    with open("/proc/stat", encoding="ascii") as handle:
        parts = handle.readline().split()[1:]
    values = [int(item) for item in parts]
    idle = values[3] + (values[4] if len(values) > 4 else 0)
    return sum(values), idle


def _linux_memory():
    info = {}
    with open("/proc/meminfo", encoding="ascii") as handle:
        for line in handle:
            key, _, rest = line.partition(":")
            info[key] = int(rest.split()[0]) * 1024
    total, available = info.get("MemTotal"), info.get("MemAvailable")
    if not total or available is None:
        return None
    return {"total_bytes": total, "used_bytes": total - available}


def _linux_boot_time():
    with open("/proc/stat", encoding="ascii") as handle:
        for line in handle:
            if line.startswith("btime "):
                return datetime.fromtimestamp(int(line.split()[1]), timezone.utc)
    return None


def _linux_uptime():
    with open("/proc/uptime", encoding="ascii") as handle:
        return int(float(handle.read().split()[0]))


def _linux_disks():
    seen, items = set(), []
    with open("/proc/mounts", encoding="utf-8", errors="replace") as handle:
        for line in handle:
            device, mount, fstype = line.split()[:3]
            if fstype not in {"ext4", "ext3", "xfs", "btrfs", "zfs", "f2fs", "ntfs", "vfat"} or device in seen:
                continue
            if mount.startswith(("/boot", "/snap", "/var/lib/docker", "/run")):
                continue
            seen.add(device)
            items.append(_disk(mount, mount))
    return [item for item in items if item]


def _linux_processes():
    names = []
    for pid in os.listdir("/proc"):
        if not pid.isdigit():
            continue
        try:
            with open(f"/proc/{pid}/cmdline", "rb") as handle:
                cmd = handle.read().replace(b"\0", b" ").decode("utf-8", "replace").strip()
            with open(f"/proc/{pid}/comm", encoding="utf-8", errors="replace") as handle:
                comm = handle.read().strip()
        except OSError:
            continue
        names.append((comm.lower(), cmd.lower()))
    return names


# -- Windows (ctypes only) -------------------------------------------------------------------------

def _win_cpu_times():
    import ctypes
    from ctypes import wintypes

    idle, kernel, user = wintypes.FILETIME(), wintypes.FILETIME(), wintypes.FILETIME()
    if not ctypes.windll.kernel32.GetSystemTimes(ctypes.byref(idle), ctypes.byref(kernel), ctypes.byref(user)):
        raise OSError("GetSystemTimes failed")
    to_int = lambda ft: (ft.dwHighDateTime << 32) | ft.dwLowDateTime  # noqa: E731
    total = to_int(kernel) + to_int(user)  # kernel time already includes idle time
    return total, to_int(idle)


def _win_memory():
    import ctypes

    class Status(ctypes.Structure):
        _fields_ = [("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong), ("ullTotalPhys", ctypes.c_ulonglong),
                    ("ullAvailPhys", ctypes.c_ulonglong), ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong),
                    ("ullTotalVirtual", ctypes.c_ulonglong), ("ullAvailVirtual", ctypes.c_ulonglong), ("sullAvailExtendedVirtual", ctypes.c_ulonglong)]

    status = Status()
    status.dwLength = ctypes.sizeof(Status)
    if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)):
        return None
    return {"total_bytes": int(status.ullTotalPhys), "used_bytes": int(status.ullTotalPhys - status.ullAvailPhys)}


def _win_uptime():
    import ctypes

    ctypes.windll.kernel32.GetTickCount64.restype = ctypes.c_ulonglong
    return int(ctypes.windll.kernel32.GetTickCount64() // 1000)


def _win_disks():
    import ctypes

    mask = ctypes.windll.kernel32.GetLogicalDrives()
    items = []
    for index in range(26):
        if mask & (1 << index):
            root = f"{chr(65 + index)}:\\"
            if ctypes.windll.kernel32.GetDriveTypeW(root) == 3:  # fixed disks only
                items.append(_disk(root, root.rstrip("\\")))
    return [item for item in items if item]


def _win_processes():
    out = _run(["tasklist", "/FO", "CSV", "/NH"], 20).stdout
    names = []
    for line in out.splitlines():
        parts = line.strip('"').split('","')
        if parts and parts[0]:
            names.append((parts[0].lower(), parts[0].lower()))
    return names


# -- shared -----------------------------------------------------------------------------------------

def _disk(path, label):
    try:
        usage = shutil.disk_usage(path)
    except OSError:
        return None
    if not usage.total:
        return None
    return {"mount": label, "total_bytes": int(usage.total), "used_bytes": int(usage.used)}


def _gpus():
    """Return a list (possibly empty) when probing completed, or None if it could not be done."""
    exe = shutil.which("nvidia-smi")
    if not exe:
        return []
    try:
        done = _run([exe, "--query-gpu=name,utilization.gpu,memory.used,memory.total,temperature.gpu", "--format=csv,noheader,nounits"], 10)
    except (OSError, subprocess.SubprocessError):
        return None
    if done.returncode != 0:
        raise OSError("nvidia-smi exited %s: %s" % (done.returncode, done.stderr.strip()[:100]))
    out = done.stdout
    gpus = []
    for line in out.strip().splitlines():
        parts = [item.strip() for item in line.split(",")]
        if len(parts) < 5:
            continue
        gpu = {"name": parts[0]}
        for key, value, scale in (("percent", parts[1], 1), ("memory_used_bytes", parts[2], 1048576), ("memory_total_bytes", parts[3], 1048576), ("temperature_c", parts[4], 1)):
            try:
                gpu[key] = float(value) * scale if key != "percent" and key != "temperature_c" else float(value)
            except ValueError:
                pass  # "[N/A]" is left out, never zero
        gpus.append(gpu)
    return gpus


class Sampler:
    def __init__(self):
        self.previous = None

    def cpu(self):
        try:
            current = _win_cpu_times() if IS_WINDOWS else _linux_cpu_times()
        except (OSError, ValueError, AttributeError):
            return None
        previous, self.previous = self.previous, current
        if previous is None:
            time.sleep(1.0)
            previous, current = current, (_win_cpu_times() if IS_WINDOWS else _linux_cpu_times())
            self.previous = current
        total, idle = current[0] - previous[0], current[1] - previous[1]
        if total <= 0:
            return None
        percent = round(max(0.0, min(100.0, (total - idle) * 100.0 / total)), 1)
        return {"percent": percent, "cores": os.cpu_count()}


def watch_state(watches):
    if not watches:
        return None
    names = _win_processes() if IS_WINDOWS else _linux_processes()
    result = []
    for label, needle in watches:
        needle = needle.lower()
        hits = sum(1 for comm, cmd in names if needle in comm or (not IS_WINDOWS and needle in cmd))
        result.append({"name": label, "running": hits > 0, "process_count": hits})
    return result


def pending_system_action():
    """'restarting' or 'shutting_down' only when the operating system says a reboot or power-off is under way."""
    if IS_WINDOWS:
        return None
    try:
        out = _run(["systemctl", "list-jobs", "--no-legend"], 5).stdout.lower()
    except (OSError, subprocess.SubprocessError):
        return None
    if "reboot.target" in out or "kexec.target" in out:
        return "restarting"
    if "poweroff.target" in out or "halt.target" in out:
        return "shutting_down"
    return None


def windows_previous_shutdown() -> str:
    """Windows logs Event 41 (Kernel-Power) or 6008 (unexpected shutdown) at the next boot."""
    query = "*[System[(EventID=41 or EventID=6008) and TimeCreated[timediff(@SystemTime) <= 1200000]]]"
    try:
        out = _run(["wevtutil", "qe", "System", f"/q:{query}", "/c:1", "/f:text"], 30)
    except (OSError, subprocess.SubprocessError):
        return "unknown"
    if out.returncode != 0:
        return "unknown"
    return "unexpected" if out.stdout.strip() else "clean"


class History:
    """A tiny local file: the boot time seen last and whether this collector stopped gracefully."""

    def __init__(self, path: Path):
        self.path = path
        self.data = {}
        try:
            self.data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            pass

    def verdict(self, boot: datetime | None) -> str:
        if boot is None or "boot" not in self.data:
            return "unknown"
        if abs(datetime.fromisoformat(self.data["boot"]).timestamp() - boot.timestamp()) <= 120:
            return self.data.get("verdict", "unknown")  # the boot did not change
        if IS_WINDOWS:
            return windows_previous_shutdown()
        return "clean" if self.data.get("graceful") else "unexpected"

    def save(self, boot: datetime | None, verdict: str, graceful: bool) -> None:
        if boot is None:
            return
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self.path.write_text(json.dumps({"boot": boot.isoformat(), "verdict": verdict, "graceful": graceful}), encoding="utf-8")
        except OSError:
            pass


def _os_info():
    return {"family": "windows" if IS_WINDOWS else "linux", "name": platform.system(), "version": platform.version()[:80]}


def build_telemetry(sampler: Sampler, watches, verdict: str, lifecycle: str, unavailable: Unavailable | None = None) -> dict:
    """Each metric is read on its own. A failure is recorded under `unavailable` with the reason and the rest is sent."""
    u = unavailable or Unavailable()
    uptime = u.call("uptime", _win_uptime if IS_WINDOWS else _linux_uptime)
    boot = None
    if uptime is not None and IS_WINDOWS:
        boot = datetime.fromtimestamp(time.time() - uptime, timezone.utc).replace(microsecond=0)
    elif not IS_WINDOWS:
        boot = u.call("boot_time", _linux_boot_time)
    memory = u.call("memory", _win_memory if IS_WINDOWS else _linux_memory)
    disks = u.call("disks", _win_disks if IS_WINDOWS else _linux_disks)
    cpu = u.call("cpu", sampler.cpu)
    gpus = u.call("gpus", _gpus)
    apps = u.call("applications", watch_state, watches)
    for name, value in (("uptime", uptime), ("memory", memory), ("cpu", cpu), ("disks", disks)):
        if not value and name not in u.reasons:
            u.note(name, "the operating system did not return a value")
    if gpus is None and "gpus" not in u.reasons:
        u.note("gpus", "GPU probe could not be completed")
    tel = {
        "schema": TELEMETRY_SCHEMA,
        "collected_at_utc": iso(utc_now()),
        "os": u.call("os", _os_info) or {"family": "windows" if IS_WINDOWS else "linux"},
        "lifecycle": lifecycle,
        "previous_shutdown": verdict,
        "collector": {"version": COLLECTOR_VERSION},
    }
    if boot is not None:
        tel["boot_time_utc"] = iso(boot)
    if uptime is not None:
        tel["uptime_s"] = uptime
    if cpu:
        tel["cpu"] = cpu
    if memory:
        tel["memory"] = memory
    if disks:
        tel["disks"] = disks
    if gpus is not None:
        tel["gpus"] = gpus
    if apps is not None:
        tel["applications"] = apps
    if u.reasons:
        tel["unavailable"] = dict(sorted(u.reasons.items()))
    return tel


def diagnose(args, watches) -> int:
    """Print everything needed to debug a computer: versions, each metric's value or full traceback. Sends nothing."""
    print(f"forge_host_telemetry {COLLECTOR_VERSION}")
    print("python", sys.version.replace("\n", " "), "| executable", sys.executable)
    print("platform", platform.platform(), "| machine", platform.machine(), "| computer", os.environ.get("COMPUTERNAME", platform.node()))
    print("stdout encoding", getattr(sys.stdout, "encoding", None), "| filesystem encoding", sys.getfilesystemencoding())
    u = Unavailable()
    sampler = Sampler()
    checks = [("uptime", _win_uptime if IS_WINDOWS else _linux_uptime), ("memory", _win_memory if IS_WINDOWS else _linux_memory),
              ("disks", _win_disks if IS_WINDOWS else _linux_disks), ("cpu", sampler.cpu), ("gpus", _gpus)]
    if watches:
        checks.append(("applications", lambda: watch_state(watches)))
    if IS_WINDOWS:
        checks.append(("previous_shutdown", windows_previous_shutdown))
    for name, fn in checks:
        value = u.call(name, fn)
        if name in u.tracebacks:
            print(f"--- {name}: FAILED ({u.reasons[name]})")
            print(u.tracebacks[name])
        else:
            print(f"--- {name}: ok -> {json.dumps(value, default=str)[:300]}")
    tel = build_telemetry(Sampler(), watches, "unknown", "running")
    print("--- assembled telemetry keys:", ", ".join(sorted(tel)))
    print("--- unavailable:", json.dumps(tel.get("unavailable", {})))
    return 0


def post(base: str, token: str, body: dict) -> tuple[int, str]:
    request = urllib.request.Request(f"{base}/agents/heartbeat", data=json.dumps(body).encode(), method="POST")
    request.add_header("Content-Type", "application/json")
    request.add_header("Authorization", "Bearer " + token)
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            return response.status, ""
    except urllib.error.HTTPError as exc:
        return exc.code, exc.headers.get("Retry-After", "")
    except (urllib.error.URLError, OSError):
        return 0, ""


def load_token(args) -> str:
    token = os.environ.get("FORGE_AGENT_TOKEN", "")
    path = args.token_file or os.environ.get("FORGE_AGENT_TOKEN_FILE")
    if not token and path:
        token = Path(path).read_text(encoding="utf-8-sig").strip()
    return token


def main(argv) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--agent-id", required=True)
    p.add_argument("--computer", required=True)
    p.add_argument("--base-url", default=os.environ.get("FORGE_BASE_URL", DEFAULT_BASE))
    p.add_argument("--token-file")
    p.add_argument("--interval", type=int, default=30)
    p.add_argument("--watch", action="append", default=[], metavar="LABEL=PROCESS", help="report whether a process exists; repeatable")
    p.add_argument("--state-file", default=str(Path.home() / ".forge-host-telemetry" / f"{os.environ.get('COMPUTERNAME', 'host')}.json"))
    p.add_argument("--dry-run", action="store_true", help="print the heartbeat (no token needed) and send nothing")
    p.add_argument("--diagnose", action="store_true", help="print each metric's result or full traceback and exit; sends nothing")
    p.add_argument("--once", action="store_true")
    p.add_argument("--loop", action="store_true")
    args = p.parse_args(argv)
    watches = []
    for item in args.watch:
        label, _, needle = item.partition("=")
        watches.append((label.strip(), (needle or label).strip()))
    try:
        sys.stdout.reconfigure(errors="replace")
        sys.stderr.reconfigure(errors="replace")
    except (AttributeError, ValueError):
        pass
    if args.diagnose:
        return diagnose(args, watches)
    token = "" if args.dry_run else load_token(args)
    if not args.dry_run and not token:
        print("No credential. Set FORGE_AGENT_TOKEN or --token-file.", file=sys.stderr)
        return 2
    interval = max(MIN_INTERVAL, args.interval)
    instance, counter = uuid.uuid4().hex[:12], 0
    started = time.time()
    sampler, history = Sampler(), History(Path(args.state_file))
    stopping = {"flag": False}

    def on_term(*_):
        stopping["flag"] = True

    signal.signal(signal.SIGTERM, on_term)
    signal.signal(signal.SIGINT, on_term)
    verdict_cache = {"value": None}
    while True:
        counter += 1
        lifecycle = "running"
        if stopping["flag"]:
            lifecycle = pending_system_action() or "running"
        u = Unavailable()
        tel = build_telemetry(sampler, watches, "unknown", lifecycle, u)
        try:
            boot = datetime.fromisoformat(tel["boot_time_utc"].replace("Z", "+00:00")) if tel.get("boot_time_utc") else None
        except ValueError:
            boot = None
        if verdict_cache["value"] is None:
            verdict_cache["value"] = u.call("previous_shutdown", history.verdict, boot) or "unknown"
        tel["previous_shutdown"] = verdict_cache["value"]
        if "previous_shutdown" in u.reasons:
            tel.setdefault("unavailable", {})["previous_shutdown"] = u.reasons["previous_shutdown"]
        history.save(boot, verdict_cache["value"], graceful=False)
        body = {
            "schema_version": SCHEMA,
            "agent_id": args.agent_id,
            "computer": args.computer,
            "revision": f"{instance}-{counter:06d}",
            "ts_utc": iso(utc_now()),
            "uptime_s": round(time.time() - started, 1),
            "monitor_pid": os.getpid(),
            "publish_every_s": interval,
            "offline_if_older_than_s": interval * 4,
            "telemetry": tel,
        }
        if args.dry_run:
            print(json.dumps(body, indent=2))
        else:
            code, retry = post(args.base_url, token, body)
            if code not in (200, 201, 202):
                print(f"{iso(utc_now())} heartbeat not accepted (status {code})", file=sys.stderr)
                if code == 429 and retry.isdigit():
                    time.sleep(min(int(retry), 60))
        if stopping["flag"]:
            # Only a stop during an OS shutdown or reboot counts as graceful; a plain collector restart does not.
            history.save(boot, verdict_cache["value"], graceful=lifecycle != "running")
            return 0
        if args.once or not args.loop:
            return 0
        slept = 0
        while slept < interval and not stopping["flag"]:
            time.sleep(1)
            slept += 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
