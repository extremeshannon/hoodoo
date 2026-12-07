"""The host collector must report each unreadable metric individually and keep sending the rest."""

from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
from pathlib import Path

import pytest

PATH = Path(__file__).resolve().parents[2] / "tools" / "forge-host-telemetry" / "forge_host_telemetry.py"


@pytest.fixture()
def fht():
    spec = importlib.util.spec_from_file_location("fht_under_test", PATH)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def boom(exc):
    def raiser(*a, **k):
        raise exc
    return raiser


def test_each_failing_metric_is_reported_individually_and_the_rest_is_kept(fht, monkeypatch):
    monkeypatch.setattr(fht, "IS_WINDOWS", True)
    monkeypatch.setattr(fht, "_win_uptime", lambda: 3600)
    monkeypatch.setattr(fht, "_win_memory", boom(OSError("GlobalMemoryStatusEx refused")))
    monkeypatch.setattr(fht, "_win_disks", lambda: [{"mount": "C:", "total_bytes": 100, "used_bytes": 50}])
    monkeypatch.setattr(fht, "_win_cpu_times", boom(AttributeError("windll")))
    monkeypatch.setattr(fht, "_gpus", boom(UnicodeDecodeError("cp1252", b"\x81", 0, 1, "undefined")))
    monkeypatch.setattr(fht, "_win_processes", boom(UnicodeDecodeError("cp1252", b"\x8f", 0, 1, "undefined")))
    sampler = fht.Sampler()
    tel = fht.build_telemetry(sampler, [("Claude", "claude.exe")], "unknown", "running")
    assert tel["uptime_s"] == 3600 and tel["disks"][0]["mount"] == "C:" and "boot_time_utc" in tel
    assert "memory" not in tel and "cpu" not in tel and "gpus" not in tel and "applications" not in tel
    reasons = tel["unavailable"]
    assert set(reasons) == {"memory", "cpu", "gpus", "applications"}
    assert "OSError" in reasons["memory"] and "UnicodeDecodeError" in reasons["gpus"] and "UnicodeDecodeError" in reasons["applications"]
    json.dumps(tel)


def test_nothing_failing_means_no_unavailable_block(fht):
    tel = fht.build_telemetry(fht.Sampler(), [], "unknown", "running")
    assert "unavailable" not in tel and tel["collector"]["version"] == fht.COLLECTOR_VERSION


def test_helper_output_with_undecodable_bytes_is_not_an_error(fht):
    done = fht._run([sys.executable, "-c", "import sys; sys.stdout.buffer.write(b'ok \\xff\\x81 end')"], 10)
    assert done.stdout.startswith("ok ") and done.stdout.endswith(" end")


def test_diagnose_prints_failures_with_tracebacks_and_exits_zero(fht, monkeypatch, capsys):
    monkeypatch.setattr(fht, "_linux_memory", boom(ValueError("bad meminfo")))
    assert fht.diagnose(None, []) == 0
    out = capsys.readouterr().out
    assert "--- memory: FAILED" in out and "Traceback" in out and "bad meminfo" in out and "--- unavailable:" in out


def test_dry_run_exits_zero_even_when_metrics_fail(monkeypatch, tmp_path):
    code = (
        "import importlib.util,sys;"
        f"s=importlib.util.spec_from_file_location('f',{str(PATH)!r});m=importlib.util.module_from_spec(s);s.loader.exec_module(m);"
        "m._linux_memory=lambda:(_ for _ in ()).throw(OSError('no meminfo'));m._gpus=lambda:(_ for _ in ()).throw(RuntimeError('nvidia'));"
        "sys.exit(m.main(['--agent-id','a1x','--computer','T','--dry-run','--once','--state-file',%r]))" % str(tmp_path / "s.json")
    )
    done = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=60)
    assert done.returncode == 0, done.stderr
    body = json.loads(done.stdout)
    assert set(body["telemetry"]["unavailable"]) >= {"memory", "gpus"} and "cpu" in body["telemetry"]


def test_server_reports_unavailable_metrics_individually():
    from app.forge.infrastructure import hardware_view

    tel = {"cpu": {"percent": 10, "cores": 4}, "disks": [{"mount": "C:", "total_bytes": 100, "used_bytes": 10}],
           "unavailable": {"memory": "OSError: refused", "gpus": "RuntimeError: nvidia-smi"}, "collector": {"version": "1.1.0"}}
    view = hardware_view(tel, None, True)
    assert view["state"] == "partial" and view["cpu"]["state"] == "reported" and view["memory"]["state"] == "not_reported"
    assert "OSError" in view["memory"]["note"] and view["unavailable"]["gpus"].startswith("RuntimeError") and view["collector_version"] == "1.1.0"
