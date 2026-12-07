"""The host runner's read-only GitHub mirror. Needs git, so it is skipped in images without it."""

from __future__ import annotations

import pytest


def test_runner_mirrors_a_repository_with_commit_provenance(tmp_path, monkeypatch):
    import importlib.util
    import shutil
    import subprocess
    from pathlib import Path

    if not shutil.which("git"):
        pytest.skip("git is not installed in this image")

    def git(*args, cwd):
        subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, env={"GIT_AUTHOR_NAME": "a", "GIT_AUTHOR_EMAIL": "a@x", "GIT_COMMITTER_NAME": "a", "GIT_COMMITTER_EMAIL": "a@x", "PATH": "/usr/bin:/bin:/usr/local/bin", "HOME": str(tmp_path)})

    origin = tmp_path / "origin.git"
    work = tmp_path / "work"
    git("init", "--bare", "-b", "main", str(origin), cwd=tmp_path)
    git("clone", str(origin), str(work), cwd=tmp_path)
    (work / "inbox").mkdir()
    (work / "inbox" / "fc-runner-test-1.json").write_text('{"id": "fc-runner-test-1"}')
    git("add", ".", cwd=work)
    git("commit", "-m", "one", cwd=work)
    git("push", "origin", "HEAD:main", cwd=work)
    spec = importlib.util.spec_from_file_location("runner_under_test", Path(__file__).resolve().parents[2] / "tools/forge-command-bridge/forge_cursor_runner.py")
    runner = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(runner)
    key = tmp_path / "key"
    key.write_text("not used for a local path")
    monkeypatch.setattr(runner, "GITHUB_KEY", key)
    monkeypatch.setattr(runner, "GITHUB_REPO", str(origin))
    monkeypatch.setattr(runner, "MIRROR", tmp_path / "mirror")
    index = runner.sync_github_inbox()
    assert index["error"] is None and index["branch"] == "main"
    info = index["files"]["fc-runner-test-1.json"]
    assert len(info["commit"]) == 40 and info["author"] == "a" and info["blob"] and info["path"] == "inbox/fc-runner-test-1.json"
    monkeypatch.setattr(runner, "GITHUB_KEY", tmp_path / "missing")
    assert runner.sync_github_inbox()["error"] == "deploy key not installed"
