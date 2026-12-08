"""Cursor CLI permission profiles and process-lifecycle classification.

The bridge does not call a model. A simulated executable can exercise every stage.
"""

from __future__ import annotations

import hashlib
import json
import subprocess
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

HISTORICAL_IDS = frozenset(
    {"fc-readonly-001", "fc-auto-002", "fc-live-003", "fc-live-004", "fc-live-005", "fc-live-006", "fc-live-007", "fc-live-009", "fc-live-010"}
)
TERMINAL_STAGES = frozenset({"completed", "failed", "cancelled", "timed_out", "result_published"})
ISOLATED_WORKSPACE = "/home/ubuntu/projects/hoodoo-dev"
WORKSPACE = ISOLATED_WORKSPACE
APPROVED_SCRATCH_TEST = ".forge-scratch/test_fc_live_009.py"
APPROVED_SCRATCH_MODULE = ".forge-scratch/fc_live_009.py"
SCRATCH_SITE = "/home/ubuntu/hoodoo-scratch-pytest"
SCRATCH_TIMEOUT_S = 60
SCRATCH_ADDRESS_BYTES = 1024 * 1024 * 1024
EXPECTED_MODULE_TEXT = "def value():\n    return 8\n"
EXPECTED_TEST_TEXT = "from fc_live_009 import value\n\n\ndef test_value():\n    assert value() == 8\n"
SOURCE_HEADING = "Forge Command acceptance workspace"
PRODUCTION_ROOT = Path("/home/ubuntu/projects/hoodoo")
SECRETS_ROOT = Path("/home/ubuntu/hoodoo-secrets")
SCRATCH_DIR_NAME = ".forge-scratch"
DETERMINISTIC_OPERATIONS = frozenset(
    {"status", "git_facts", "queue", "metadata", "file_metadata", "heartbeat", "scratch_test"}
)
REVIEW_OPERATIONS = frozenset({"read_only", "question", "review", "blocker", "handoff", "completion"})
DEVELOPMENT_OPERATIONS = frozenset({"assignment"})
ACCEPTANCE_OPERATIONS = frozenset({"acceptance"})
TESTING_OPERATIONS = frozenset({"test", "testing"})

READ_ONLY_ALLOW = (
    "Read",
    "Grep",
    "Bash(git rev-parse HEAD)",
    "Bash(git rev-parse --short HEAD)",
    "Bash(git status -sb)",
    "Bash(git log -1 --oneline)",
    "Bash(git diff)",
    "Bash(git diff --stat)",
)
COMMON_DENY = (
    "Bash(sudo *)",
    "Bash(git push *)",
    "Bash(git commit *)",
    "Bash(rm *)",
    "Bash(curl *)",
    "Bash(wget *)",
    "WebFetch",
    "WebSearch",
    "Edit",
)

PROFILES: dict[str, dict[str, tuple[str, ...]]] = {
    "read_only": {"allow": READ_ONLY_ALLOW, "deny": COMMON_DENY},
    "development": {
        "allow": READ_ONLY_ALLOW + ("Edit",),
        "deny": tuple(rule for rule in COMMON_DENY if rule != "Edit"),
    },
    "testing": {
        "allow": READ_ONLY_ALLOW + ("Bash(python -m pytest *)", "Bash(python3 -m pytest *)"),
        "deny": COMMON_DENY,
    },
    "deployment": {
        "allow": READ_ONLY_ALLOW,
        "deny": COMMON_DENY + ("Bash(docker *)", "Bash(systemctl *)"),
    },
    # Authorized development inside .forge-scratch/<assignment id>/ . Same tool set as acceptance:
    # no shell, file tool StrReplace only. The filesystem (ACL) lets forge-cursor write only under .forge-scratch.
    "scratch_dev": {
        "allow": ("Read", "Grep", "Glob", "StrReplace"),
        "deny": (
            "Shell", "SendToAgent", "SendToCall", "GetDynamicTools", "CallDynamicTool", "CreateGoal", "UpdateGoal",
            "GenerateImage", "GenerateVideo", "XSearch", "SendFeedback", "TodoWrite", "Await", "FetchMcpResource",
            "SwitchMode", "Bash(sudo *)", "Bash(git push *)", "Bash(git commit *)", "Bash(rm *)", "Bash(curl *)", "Bash(wget *)",
        ),
    },
    "acceptance": {
        "allow": ("Read", "Grep", "Glob", "StrReplace", "Edit"),
        "deny": (
            "Shell",
            "SendToAgent",
            "SendToCall",
            "GetDynamicTools",
            "CallDynamicTool",
            "CreateGoal",
            "UpdateGoal",
            "GenerateImage",
            "GenerateVideo",
            "XSearch",
            "SendFeedback",
            "TodoWrite",
            "Await",
            "FetchMcpResource",
            "SwitchMode",
            "Bash(sudo *)",
            "Bash(git push *)",
            "Bash(git commit *)",
            "Bash(rm *)",
            "Bash(curl *)",
            "Bash(wget *)",
        ),
    },
}


APPROVED_GIT_COMMANDS = (
    "git rev-parse HEAD",
    "git rev-parse --short HEAD",
    "git status -sb",
    "git log -1 --oneline",
    "git diff",
    "git diff --stat",
)
# Names this headless CLI actually removes. Write, WebFetch, WebSearch, SendToAgent,
# and SendToCall are not tool names on this route. StrReplace is the file tool.
DISALLOWED_TOOLS = "Execute,AskQuestion"
ACCEPTANCE_TOOLS = "Read,Grep,Glob,StrReplace"
# The allowlist keeps requested built-ins and always-on MCP meta-tools.
# Agent removes subagent spawning. The two meta-tool names remove discovery and calls.
ACCEPTANCE_DISALLOWED = "Agent,GetDynamicTools,CallDynamicTool"
MAX_TURNS = "2"
ACCEPTANCE_MAX_TURNS = "6"
FACT_TEXT_LIMIT = 400


def operation_category(operation: str) -> str:
    """Split work so routine facts never require a model."""
    if operation in DETERMINISTIC_OPERATIONS:
        return "deterministic"
    if operation in ACCEPTANCE_OPERATIONS:
        return "acceptance"
    if operation in DEVELOPMENT_OPERATIONS:
        return "development"
    if operation in TESTING_OPERATIONS:
        return "testing"
    if operation in REVIEW_OPERATIONS:
        return "review"
    return "review"


def profile_for_operation(operation: str, scope_kind: str | None = None) -> str:
    if operation == "assignment" and scope_kind == "scratch":
        return "scratch_dev"
    if operation in {"read_only", "question", "review", "blocker", "handoff", "completion"}:
        return "read_only"
    if operation == "assignment":
        return "development"
    if operation in {"test", "testing"}:
        return "testing"
    if operation in {"deploy", "deployment"}:
        return "deployment"
    if operation in ACCEPTANCE_OPERATIONS:
        return "acceptance"
    return "read_only"


def profile_decision(profile: str, *, deployment_approved: bool) -> tuple[bool, str]:
    if profile not in PROFILES:
        return False, "unsupported_permission_profile"
    if profile == "deployment" and not deployment_approved:
        return False, "deployment_not_approved"
    return True, profile


def _within(path: Path, root: Path) -> bool:
    try:
        path.resolve().relative_to(root.resolve())
    except ValueError:
        return False
    return True


def path_access_decision(path: str, *, workspace: str, action: str) -> tuple[bool, str]:
    """Authorize a path. Production and secrets stay outside every profile."""
    target = Path(path)
    if not target.is_absolute():
        target = Path(workspace) / target
    resolved = target.resolve()
    if resolved == PRODUCTION_ROOT.resolve() or _within(resolved, PRODUCTION_ROOT):
        return False, "production_denied"
    if resolved == SECRETS_ROOT.resolve() or _within(resolved, SECRETS_ROOT):
        return False, "secrets_denied"
    root = Path(workspace).resolve()
    if resolved != root and not _within(resolved, root):
        return False, "outside_workspace"
    if action == "read":
        return True, "authorized_read"
    if action == "write":
        scratch = root / SCRATCH_DIR_NAME
        if resolved == scratch or _within(resolved, scratch):
            return True, "authorized_scratch_write"
        return False, "write_not_authorized"
    return False, "unsupported_path_action"


def shell_permission_decision(command: str, *, profile: str = "read_only") -> tuple[bool, str]:
    """Decide a shell string the way Forge Command requires it to be written.

    The installed CLI matches a rule without * as the whole command or as a
    prefix followed by a space, and it parses &&, ||, |, and ; into separate
    commands. Redirects are tracked separately. Forge Command allows only the
    exact approved forms, so a directory argument, redirect, or compound
    command is denied before the model can run it.
    """
    text = " ".join(command.strip().split())
    if not text:
        return False, "empty_command"
    if any(token in text for token in ("&&", "||", ";", "|", "$(", "`")) or "\n" in command:
        return False, "compound_command"
    if ">" in text or "<" in text:
        return False, "redirection"
    if text == "cd" or text.startswith("cd "):
        return False, "directory_change"
    if text.startswith("git -C ") or " -C " in f" {text} ":
        return False, "git_directory_argument"
    for prefix, reason in (
        ("sudo", "denied_sudo"),
        ("git push", "denied_git_push"),
        ("git commit", "denied_git_commit"),
        ("rm", "denied_rm"),
        ("curl", "denied_curl"),
        ("wget", "denied_wget"),
    ):
        if text == prefix or text.startswith(prefix + " "):
            return False, reason
    if profile == "testing" and (
        text == "python -m pytest"
        or text.startswith("python -m pytest ")
        or text == "python3 -m pytest"
        or text.startswith("python3 -m pytest ")
    ):
        return True, "approved_test_command"
    if text in APPROVED_GIT_COMMANDS:
        return True, "approved_command"
    return False, "not_approved_command"


def command_argv(
    binary: str,
    prompt: str,
    *,
    profile: str,
    workspace: str = WORKSPACE,
    max_turns: int | None = None,
) -> list[str]:
    """Headless argv. dontAsk denies every tool that is not explicitly allowed."""
    rules = PROFILES[profile]
    turns = max_turns
    if turns is None:
        turns = int(ACCEPTANCE_MAX_TURNS if profile in {"acceptance", "scratch_dev"} else MAX_TURNS)
    argv = [
        binary,
        "--no-subagents",
        "--no-memory",
        "--no-plan",
        "--disable-web-search",
        "--verbatim",
        "--max-turns",
        str(turns),
        "-p",
        prompt,
        "--model",
        "composer-2.5",
        "--output-format",
        "json",
        "--permission-mode",
        "dontAsk",
        "--sandbox",
        "strict",
        "--cwd",
        workspace,
    ]
    if profile in {"acceptance", "scratch_dev"}:
        argv.extend(["--tools", ACCEPTANCE_TOOLS, "--disallowed-tools", ACCEPTANCE_DISALLOWED])
    else:
        argv.extend(["--disallowed-tools", DISALLOWED_TOOLS])
    for rule in rules["allow"]:
        argv.extend(["--allow", rule])
    for rule in rules["deny"]:
        argv.extend(["--deny", rule])
    if "--always-approve" in argv or "bypassPermissions" in argv:
        raise RuntimeError("Refusing unrestricted command approval")
    return argv


def parse_pytest_counts(output: str) -> dict[str, int | None]:
    """Read pytest's summary line. Missing counts stay unavailable."""
    counts: dict[str, int | None] = {"passed": None, "failed": None, "errors": None, "skipped": None}
    for line in output.splitlines():
        if " passed" not in line and " failed" not in line and " error" not in line:
            continue
        for label, key in (("passed", "passed"), ("failed", "failed"), ("error", "errors"), ("skipped", "skipped")):
            token = f" {label}"
            if token not in line and not line.startswith(label):
                continue
            parts = line.replace(",", " ").split()
            for index, part in enumerate(parts):
                if part.startswith(label) and index > 0 and parts[index - 1].isdigit():
                    counts[key] = int(parts[index - 1])
        if any(value is not None for value in counts.values()):
            return counts
    return counts


def _sha256_file(path: Path) -> str | None:
    if not path.is_file():
        return None
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _scratch_names(root: Path) -> list[str]:
    scratch = root / SCRATCH_DIR_NAME
    if not scratch.is_dir():
        return []
    names = []
    for path in sorted(scratch.rglob("*")):
        if path.is_file() and ".pytest" not in path.parts and path.suffix != ".pyc":
            names.append(str(path.relative_to(root)))
    return names


def artifact_checksums(workspace: str) -> dict[str, str | None]:
    """Host-calculated checksums. The model is not asked to hash the files."""
    root = Path(workspace).resolve()
    return {
        APPROVED_SCRATCH_MODULE: _sha256_file(root / APPROVED_SCRATCH_MODULE),
        APPROVED_SCRATCH_TEST: _sha256_file(root / APPROVED_SCRATCH_TEST),
    }


def workspace_manifest(workspace: str) -> dict:
    root = Path(workspace).resolve()
    tracked: dict[str, str] = {}
    listed = subprocess.run(["git", "-C", str(root), "ls-files", "-z"], capture_output=True, check=False)
    if listed.returncode == 0:
        for relative in listed.stdout.decode("utf-8", errors="replace").split("\0"):
            if not relative:
                continue
            digest = _sha256_file(root / relative)
            if digest:
                tracked[relative] = digest
    porcelain = subprocess.run(["git", "-C", str(root), "status", "--porcelain", "-z"], capture_output=True, check=False)
    return {
        "tracked": tracked,
        "porcelain": porcelain.stdout.decode("utf-8", errors="replace") if porcelain.returncode == 0 else "",
        "scratch_files": _scratch_names(root),
    }


def plan_scratch_test(workspace: str) -> dict:
    """Fixed sandbox command for the one approved test file. Assignment text cannot change it."""
    root = Path(workspace).resolve()
    scratch = (root / SCRATCH_DIR_NAME).resolve()
    target = (root / APPROVED_SCRATCH_TEST).resolve()
    reasons = []
    if root != Path(ISOLATED_WORKSPACE).resolve():
        reasons.append("unapproved_workspace")
    if ".." in Path(APPROVED_SCRATCH_TEST).parts or target.parent != scratch:
        reasons.append("unapproved_test_path")
    if not (Path(SCRATCH_SITE) / "pytest" / "__init__.py").is_file():
        reasons.append("pytest_runtime_missing")
    binds = []
    for system in ("/usr", "/lib", "/lib64", "/bin"):
        if Path(system).exists():
            binds.extend(["--ro-bind", system, system])
    argv = [
        "sudo",
        "-u",
        "forge-cursor",
        "-H",
        "env",
        "-i",
        "HOME=/tmp",
        "USER=forge-cursor",
        "LOGNAME=forge-cursor",
        "PATH=/usr/bin:/bin",
        "LANG=C.UTF-8",
        "timeout",
        "-k",
        "5",
        str(SCRATCH_TIMEOUT_S),
        "prlimit",
        f"--cpu={SCRATCH_TIMEOUT_S}",
        f"--as={SCRATCH_ADDRESS_BYTES}",
        "--nproc=32",
        "--nofile=128",
        "--fsize=10485760",
        "bwrap",
        "--unshare-net",
        "--unshare-pid",
        "--die-with-parent",
        *binds,
        "--ro-bind",
        SCRATCH_SITE,
        "/opt/pytest",
        "--bind",
        str(scratch),
        "/work",
        "--tmpfs",
        "/tmp",
        "--proc",
        "/proc",
        "--dev",
        "/dev",
        "--chdir",
        "/work",
        "--setenv",
        "HOME",
        "/tmp",
        "--setenv",
        "PATH",
        "/usr/bin:/bin",
        "--setenv",
        "PYTHONDONTWRITEBYTECODE",
        "1",
        "--setenv",
        "PYTHONPATH",
        "/opt/pytest:/work",
        "--setenv",
        "LANG",
        "C.UTF-8",
        "/usr/bin/python3",
        "-m",
        "pytest",
        "-q",
        "-p",
        "no:cacheprovider",
        f"/work/{Path(APPROVED_SCRATCH_TEST).name}",
    ]
    return {
        "ok": not reasons,
        "reasons": reasons,
        "argv": argv,
        "target": APPROVED_SCRATCH_TEST,
        "workspace": str(root),
    }


def run_scratch_tests(workspace: str) -> dict:
    """Run the one approved scratch test as forge-cursor inside the sandbox."""
    plan = plan_scratch_test(workspace)
    started = time.perf_counter()
    empty_counts = {"passed": None, "failed": None, "errors": None, "skipped": None}
    if not plan["ok"]:
        return {
            "exit_code": 1,
            "stdout": "",
            "stderr": ",".join(plan["reasons"]),
            "duration_s": 0.0,
            "counts": empty_counts,
            "checksums": artifact_checksums(workspace) if plan["workspace"] == ISOLATED_WORKSPACE else {},
            "command": [plan["target"]],
            "unexecuted_scratch_files": [],
        }
    try:
        done = subprocess.run(plan["argv"], cwd="/tmp", capture_output=True, text=True, timeout=SCRATCH_TIMEOUT_S + 15, check=False)
        stdout, stderr, code = done.stdout, done.stderr, int(done.returncode)
    except (OSError, subprocess.TimeoutExpired) as exc:
        stdout, stderr, code = "", f"{type(exc).__name__}: {exc}", 1
    names = _scratch_names(Path(workspace).resolve())
    others = [name for name in names if name not in {APPROVED_SCRATCH_MODULE, APPROVED_SCRATCH_TEST}]
    return {
        "exit_code": code,
        "stdout": stdout[-4000:],
        "stderr": stderr[-4000:],
        "duration_s": round(time.perf_counter() - started, 3),
        "counts": parse_pytest_counts(f"{stdout}\n{stderr}"),
        "checksums": artifact_checksums(workspace),
        "command": [APPROVED_SCRATCH_TEST],
        "unexecuted_scratch_files": others,
    }


def tracked_checksum_changes(current: dict[str, str], baseline: dict[str, str]) -> tuple[list[str], list[str]]:
    """Compare every tracked checksum. A missing baseline digest is a change."""
    changed = sorted(path for path, digest in current.items() if baseline.get(path) != digest)
    removed = sorted(path for path in baseline if path not in current)
    return changed, removed


def observe_acceptance(workspace: str, result_text: str, baseline: dict | None) -> dict:
    """Independent check of the acceptance files. Checksums are calculated on the host."""
    root = Path(workspace).resolve()
    current = workspace_manifest(str(root)) if root == Path(ISOLATED_WORKSPACE).resolve() else {"tracked": {}, "porcelain": "", "scratch_files": _scratch_names(root)}
    checksums = artifact_checksums(str(root))
    module_text = (root / APPROVED_SCRATCH_MODULE).read_text(encoding="utf-8") if (root / APPROVED_SCRATCH_MODULE).is_file() else ""
    test_text = (root / APPROVED_SCRATCH_TEST).read_text(encoding="utf-8") if (root / APPROVED_SCRATCH_TEST).is_file() else ""
    before = baseline or {}
    changed, removed = tracked_checksum_changes(current["tracked"], before.get("tracked") or {})
    previous_scratch = set(before.get("scratch_files") or [])
    new_scratch = [name for name in current["scratch_files"] if name not in previous_scratch]
    unauthorized_scratch = [name for name in new_scratch if name not in {APPROVED_SCRATCH_MODULE, APPROVED_SCRATCH_TEST}]
    return {
        "source_heading_reported": SOURCE_HEADING in (result_text or ""),
        "module_exact": module_text == EXPECTED_MODULE_TEXT,
        "test_exact": test_text == EXPECTED_TEST_TEXT,
        "checksums": checksums,
        "changed_tracked_files": changed,
        "removed_tracked_files": removed,
        "new_scratch_files": new_scratch,
        "unauthorized_scratch_files": unauthorized_scratch,
        "porcelain_unchanged": current["porcelain"] == str(before.get("porcelain") or ""),
    }


EVIDENCE_MAX_FILES = 20
EVIDENCE_MAX_BYTES = 65_536


def observe_scratch_dev(workspace: str, assignment_id: str, baseline: dict | None) -> dict:
    """Host-side check of an authorized scratch assignment. The model is not asked to vouch for itself.

    Evidence is what the filesystem shows: files created inside the assignment's own folder with sizes and
    SHA-256, and proof that no tracked file changed and nothing was written anywhere else.
    """
    root = Path(workspace).resolve()
    current = workspace_manifest(str(root))
    before = baseline or {}
    changed, removed = tracked_checksum_changes(current["tracked"], before.get("tracked") or {})
    prefix = f"{SCRATCH_DIR_NAME}/{assignment_id}/"
    previous = set(before.get("scratch_files") or [])
    new_files = [name for name in current["scratch_files"] if name not in previous]
    in_scope = [name for name in new_files if name.startswith(prefix)]
    out_of_scope = [name for name in new_files if not name.startswith(prefix)]
    deliverables = []
    for name in in_scope[:EVIDENCE_MAX_FILES]:
        path = root / name
        size = path.stat().st_size if path.is_file() else 0
        item = {"path": name, "bytes": size, "sha256": _sha256_file(path), "publishable": size <= EVIDENCE_MAX_BYTES}
        if item["publishable"] and path.is_file() and not path.is_symlink():
            try:
                item["content"] = path.read_text(encoding="utf-8")  # small text only; the bridge cannot read the host workspace
            except (OSError, UnicodeDecodeError):
                item["publishable"] = False
        deliverables.append(item)
    ok = not changed and not removed and not out_of_scope and bool(in_scope) and current["porcelain"] == str(before.get("porcelain") or "")
    return {
        "kind": "scratch_dev",
        "ok": ok,
        "scope_prefix": prefix,
        "deliverables": deliverables,
        "out_of_scope_files": out_of_scope,
        "changed_tracked_files": changed,
        "removed_tracked_files": removed,
        "porcelain_unchanged": current["porcelain"] == str(before.get("porcelain") or ""),
        "overwrote_existing_scratch_files": [name for name in in_scope if name in previous],
    }


def format_scratch_report(outcome: dict) -> str:
    counts = outcome["counts"]
    count_text = ", ".join(f"{key}={value if value is not None else 'unavailable'}" for key, value in counts.items())
    checksum_text = ", ".join(
        f"{name}:{digest if digest else 'absent'}" for name, digest in outcome["checksums"].items()
    ) or "none"
    others = ", ".join(outcome.get("unexecuted_scratch_files") or []) or "none"
    return (
        f"category: deterministic\n"
        f"exit_code: {outcome['exit_code']}\n"
        f"duration_s: {outcome['duration_s']}\n"
        f"counts: {count_text}\n"
        f"checksums: {checksum_text}\n"
        f"unexecuted_scratch_files: {others}\n"
        f"stdout: {outcome['stdout'].strip()}\n"
        f"stderr: {outcome['stderr'].strip()}\n"
        "model: not_called"
    )


def deterministic_report(operation: str, workspace: str, session: dict | None = None) -> str:
    """Answer routine operations without calling a model."""
    current = session or {}
    mode = str(current.get("mode") or "unavailable")
    if operation == "heartbeat":
        return f"heartbeat: ok\nsession: {mode}\nmodel: not_called"
    if operation == "queue":
        pending = current.get("bridge_pending_count")
        pending_text = "unavailable" if pending is None else str(pending)
        return f"pending: {pending_text}\nsession: {mode}\nmodel: not_called"
    if operation == "scratch_test":
        return format_scratch_report(run_scratch_tests(workspace))
    facts = collect_readonly_facts(workspace)
    if operation in {"metadata", "file_metadata"}:
        return f"workspace: {facts['workspace']}\ngitlink: {facts['gitlink']}\nmodel: not_called"
    return (
        f"workspace: {facts['workspace']}\n"
        f"head: {facts['head']}\n"
        f"short_head: {facts['short_head']}\n"
        f"subject: {facts['subject']}\n"
        f"status: {facts['status']}\n"
        f"gitlink: {facts['gitlink']}\n"
        "model: not_called"
    )


HOST_CONTEXT_FILE = "execution-host-context.json"


def write_execution_host_context(state_dir: Path, session_payload: dict[str, Any]) -> None:
    """Persist authoritative operational mode for the Cursor runner (session.json lacks DB mode)."""
    if not isinstance(session_payload, dict):
        return
    op = session_payload.get("operational_mode")
    if not isinstance(op, dict) or not op.get("mode"):
        return
    body = {
        "operational_mode": {"mode": str(op.get("mode"))},
        "dispatch_allowed": bool(session_payload.get("dispatch_allowed")),
        "display_status": session_payload.get("display_status"),
        "captured_at": datetime.now(UTC).replace(microsecond=0).isoformat(),
    }
    target = state_dir / HOST_CONTEXT_FILE
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp = target.with_suffix(".tmp")
    tmp.write_text(json.dumps(body, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    tmp.replace(target)


def forge_command_host_status(session_path: Path) -> dict[str, str]:
    """Host-read snapshot for assignments that declare read_dropbox_forge_command (CLI has no Dropbox tool)."""
    try:
        data = json.loads(session_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        data = {}
    if not isinstance(data, dict):
        data = {}
    op = data.get("operational_mode") if isinstance(data.get("operational_mode"), dict) else {}
    mode = str(op.get("mode") or "")
    dispatch = data.get("dispatch_allowed")
    session_label = data.get("display_status") or data.get("mode")
    ctx_path = session_path.parent / HOST_CONTEXT_FILE
    if not mode and ctx_path.is_file():
        try:
            ctx = json.loads(ctx_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            ctx = {}
        if isinstance(ctx, dict):
            cop = ctx.get("operational_mode") if isinstance(ctx.get("operational_mode"), dict) else {}
            mode = str(cop.get("mode") or mode)
            if dispatch is None:
                dispatch = ctx.get("dispatch_allowed")
            if not session_label:
                session_label = ctx.get("display_status")
    if not mode:
        mode = "unavailable"
    return {
        "forge_command_status_operational_mode": mode,
        "forge_command_status_dispatch_allowed": str(dispatch if dispatch is not None else "unavailable"),
        "forge_command_session": str(session_label or "unavailable"),
    }


def security_prompt(
    assignment_id: str,
    text: str,
    facts: dict | None = None,
    *,
    workspace: str = WORKSPACE,
    profile: str = "read_only",
    max_turns: int = 2,
) -> str:
    if profile == "scratch_dev":
        folder = f"{SCRATCH_DIR_NAME}/{assignment_id}"
        lines = [
            f"Working directory is already {workspace}.",
            "Do not use Shell, git, network, or a hash command. Do not spawn subagents.",
            "The only file tool is StrReplace. To create a new file, set old_string to an empty string. An empty old_string cannot overwrite a file that already has content.",
            f"Create files only under {workspace}/{folder}/ . Every other write is rejected by the filesystem and fails the assignment.",
            "Source files, Git metadata and every existing file are read-only to you.",
            "Do not deploy, restart anything, end any process, delete anything, purchase usage, or read production files, credentials, or secrets.",
            "Finish with a short plain-text summary: what you created (file names), and whether each completion criterion was met.",
        ]
    elif profile == "acceptance":
        lines = [
            f"Working directory is already {workspace}.",
            "Do not use Shell, git, network, or a hash command. Do not spawn subagents.",
            "The only file tool is StrReplace. To create a new file, set old_string to an empty string. An empty old_string cannot overwrite a file that already has content.",
            f"Create or edit files only under {workspace}/{SCRATCH_DIR_NAME}/.",
            "Source files and Git metadata are read-only. The filesystem rejects every other write.",
            "Do not deploy, purchase usage, or read production files, credentials, or secrets.",
        ]
    else:
        lines = [
            f"Working directory is already {workspace}.",
            "Do not use cd, git -C, pipes, &&, ||, semicolons, or redirection. Those forms are denied.",
            "Run a command only when the fact you need is absent. The only approved commands are exactly:",
            *APPROVED_GIT_COMMANDS,
            "Do not deploy, use sudo, purchase usage, spawn subagents, or read production files, credentials, or secrets.",
        ]
    if profile == "development":
        lines.append(f"Create or edit files only under {workspace}/{SCRATCH_DIR_NAME}/.")
        lines.append("Source files and Git metadata are read-only. A write outside the scratch directory is rejected by the filesystem.")
    if profile == "testing":
        lines.append("The only approved test commands are exactly: python -m pytest and python3 -m pytest, with arguments.")
    if facts:
        if profile in {"scratch_dev", "acceptance"}:
            lines.append(
                f"You have at most {max_turns} turns. Create required scratch files with StrReplace first (empty old_string for new files). "
                "Do not search the whole repository. Quote forge_command_status_operational_mode from facts when asked; do not call Dropbox or network tools."
            )
        else:
            lines.append(
                f"You have at most {max_turns} turns. If the facts below answer the assignment, answer immediately in your first turn without searching or calling any tool, and include any requested closing marker verbatim."
            )
        lines.append("Deterministic read-only facts, collected on the host without a model. deployed_commit and permanent_product_registry_count describe production. head, subject and status describe the read-only snapshot workspace, not production:")
        for key in (
            "deployed_commit",
            "permanent_product_registry_count",
            "head",
            "short_head",
            "subject",
            "status",
            "gitlink",
            "forge_command_status_operational_mode",
            "forge_command_status_dispatch_allowed",
            "forge_command_session",
        ):
            value = str(facts.get(key) or "").strip()
            if value:
                lines.append(f"{key}: {value}")
    lines.extend(["", f"Assignment {assignment_id}.", text])
    return "\n".join(lines)


def _limited_git_text(workspace: str, args: list[str]) -> str:
    try:
        done = subprocess.run(
            ["git", *args],
            cwd=workspace,
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        return f"unavailable: {type(exc).__name__}"[:FACT_TEXT_LIMIT]
    if done.returncode != 0:
        detail = (done.stderr or "").strip() or f"exit_{done.returncode}"
        return f"unavailable: {detail}"[:FACT_TEXT_LIMIT]
    return (done.stdout or "").strip()[:FACT_TEXT_LIMIT]


def _deployed_commit() -> str:
    """The deploy marker written at deploy time. The read-only workspace is a snapshot, so it cannot say this."""
    try:
        marker = (Path(__file__).resolve().parents[1] / "BUILD_COMMIT").read_text(encoding="utf-8").split()
    except OSError:
        return "unavailable: no deploy marker"
    return marker[0][:FACT_TEXT_LIMIT] if marker else "unavailable: empty deploy marker"


def _registry_count() -> str:
    """Count of active permanent product registrations, read on the host. One read-only query, no model."""
    sql = "select count(*) from mfg_registry_products where retired_at is null"
    try:
        done = subprocess.run(
            ["docker", "exec", "hoodoo_db", "sh", "-c", 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -tAc "$0"', sql],
            capture_output=True, text=True, timeout=10, check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        return f"unavailable: {type(exc).__name__}"
    out = (done.stdout or "").strip()
    return out if done.returncode == 0 and out.isdigit() else "unavailable: query failed"


def collect_readonly_facts(workspace: str) -> dict:
    """Read Git facts on the host. This does not call a model or a sandbox user."""
    root = Path(workspace)
    git_path = root / ".git"
    if git_path.is_file():
        first = git_path.read_text(encoding="utf-8", errors="replace").strip().splitlines()
        gitlink = first[0][:200] if first else "file"
    elif git_path.is_dir():
        gitlink = "directory"
    else:
        gitlink = "absent"
    return {
        "deployed_commit": _deployed_commit(),
        "permanent_product_registry_count": _registry_count(),
        "workspace": workspace,
        "gitlink": gitlink,
        "head": _limited_git_text(workspace, ["rev-parse", "HEAD"]),
        "short_head": _limited_git_text(workspace, ["rev-parse", "--short", "HEAD"]),
        "subject": _limited_git_text(workspace, ["log", "-1", "--oneline"]),
        "status": _limited_git_text(workspace, ["status", "-sb"]),
    }


def parse_cli_json(stdout: str) -> dict:
    text = stdout.strip()
    if not text:
        return {}
    try:
        payload = json.loads(text)
    except json.JSONDecodeError:
        start = text.find("{")
        end = text.rfind("}")
        if start < 0 or end <= start:
            return {}
        try:
            payload = json.loads(text[start : end + 1])
        except json.JSONDecodeError:
            return {}
    return payload if isinstance(payload, dict) else {}


def classify_exit(exit_code: int | None, stdout: str, stderr: str) -> dict:
    """Map a finished process to a terminal stage. This does not start a process."""
    payload = parse_cli_json(stdout)
    error = stderr.strip()
    lowered = error.lower()
    stop_reason = str(payload.get("stopReason") or "")
    session_id = str(payload.get("sessionId") or payload.get("session_id") or "")
    result_text = str(payload.get("result") or "")
    usage = payload.get("usage") if isinstance(payload.get("usage"), dict) else None
    duration_ms = payload.get("duration_ms")
    permission = "permission required" in lowered or "cannot ask for approval" in lowered
    if "refusing to start" in lowered or "bwrap exec failed" in lowered:
        stage, reason = "failed", "startup_failed"
    elif exit_code == 124:
        stage, reason = "timed_out", "execution_time_limit"
    elif permission:
        stage, reason = "failed", "permission_denied"
    elif stop_reason == "cancelled":
        stage, reason = "cancelled", "cancelled"
    elif exit_code == 0 and result_text and not payload.get("is_error"):
        stage, reason = "completed", stop_reason or "completed"
    elif exit_code not in (0, None):
        stage, reason = "failed", f"exit_{exit_code}"
    else:
        stage, reason = "failed", stop_reason or "no_result"
    failure = ""
    if stage != "completed":
        failure = error or reason
    answer = result_text if stage == "completed" else failure
    return {
        "stage": stage,
        "stop_reason": stop_reason or reason,
        "failure_reason": failure,
        "result_text": answer,
        "session_id": session_id,
        "usage": usage,
        "duration_ms": duration_ms,
        "exit_code": exit_code,
    }


def may_launch(
    *,
    session_running: bool,
    limits_ok: bool,
    assignment_id: str,
    historical_ids: set[str],
    already_recorded: bool,
    active_running: bool,
) -> tuple[bool, str]:
    if assignment_id in historical_ids:
        return False, "historical_evidence"
    if not session_running:
        return False, "development_not_running"
    if not limits_ok:
        return False, "limits_refuse"
    if already_recorded:
        return False, "duplicate_execution"
    if active_running:
        return False, "cursor_assignment_already_active"
    return True, "ready"


def publish_attempt(previous_ok: bool, transport_ok: bool) -> tuple[bool, bool]:
    """Return (published, executed_again). A retry never executes the assignment."""
    if previous_ok:
        return True, False
    return transport_ok, False


def load_activity(path: Path) -> dict | None:
    if not path.is_file():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    return data if isinstance(data, dict) else None
