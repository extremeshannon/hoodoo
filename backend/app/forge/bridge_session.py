"""Owner-controlled Forge Command development sessions. No AI usage."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any, Literal

SessionMode = Literal["stopped", "paused", "running", "expired"]

DEFAULT_POLL_INTERVAL_S = 30
DEFAULT_SESSION_DURATION_S = 4 * 3600


NEVER_AUTHORIZED = ("production_deployment", "computer_restart", "application_termination", "destructive_operation", "manufacturing_release")


@dataclass
class DevelopmentSession:
    """Bridge session persisted on the server; bridge polls this, never an LLM."""

    schema: str = "forge.command.session.v1"
    mode: SessionMode = "stopped"
    automated_communication: bool = False
    poll_interval_s: int = DEFAULT_POLL_INTERVAL_S
    session_duration_s: int = DEFAULT_SESSION_DURATION_S
    enable_chatgpt: bool = True
    enable_cursor: bool = True
    enable_claude: bool = True
    started_at: str | None = None
    expires_at: str | None = None
    check_now_pending: bool = False
    stop_reason: str = ""
    bridge_last_seen_at: str | None = None
    bridge_pending_count: int = 0
    updated_at: str = ""
    submission_grant: dict[str, Any] | None = None
    development_grant: dict[str, Any] | None = None

    @classmethod
    def defaults(cls) -> DevelopmentSession:
        return cls(updated_at=_iso_now())

    @classmethod
    def from_dict(cls, data: dict[str, Any] | None) -> DevelopmentSession:
        if not data:
            return cls.defaults()
        mode = data.get("mode") or "stopped"
        if mode not in ("stopped", "paused", "running", "expired"):
            mode = "stopped"
        return cls(
            schema=str(data.get("schema") or "forge.command.session.v1"),
            mode=mode,  # type: ignore[arg-type]
            automated_communication=bool(data.get("automated_communication")),
            poll_interval_s=max(5, int(data.get("poll_interval_s") or DEFAULT_POLL_INTERVAL_S)),
            session_duration_s=max(60, int(data.get("session_duration_s") or DEFAULT_SESSION_DURATION_S)),
            enable_chatgpt=bool(data.get("enable_chatgpt", True)),
            enable_cursor=bool(data.get("enable_cursor", True)),
            enable_claude=bool(data.get("enable_claude", True)),
            started_at=data.get("started_at"),
            expires_at=data.get("expires_at"),
            check_now_pending=bool(data.get("check_now_pending")),
            stop_reason=str(data.get("stop_reason") or ""),
            bridge_last_seen_at=data.get("bridge_last_seen_at"),
            bridge_pending_count=int(data.get("bridge_pending_count") or 0),
            updated_at=str(data.get("updated_at") or _iso_now()),
            submission_grant=data.get("submission_grant_record") if isinstance(data.get("submission_grant_record"), dict) else None,
            development_grant=data.get("development_grant_record") if isinstance(data.get("development_grant_record"), dict) else None,
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema": self.schema,
            "mode": self.mode,
            "automated_communication": self.automated_communication,
            "poll_interval_s": self.poll_interval_s,
            "session_duration_s": self.session_duration_s,
            "enable_chatgpt": self.enable_chatgpt,
            "enable_cursor": self.enable_cursor,
            "enable_claude": self.enable_claude,
            "started_at": self.started_at,
            "expires_at": self.expires_at,
            "check_now_pending": self.check_now_pending,
            "stop_reason": self.stop_reason,
            "bridge_last_seen_at": self.bridge_last_seen_at,
            "bridge_pending_count": self.bridge_pending_count,
            "updated_at": self.updated_at,
            "display_status": self.display_status(),
            "poll_inbox_allowed": self.poll_inbox_allowed(),
            "dispatch_allowed": self.dispatch_allowed(),
            "submission_grant": self.grant_view(),
            "submission_grant_record": self.submission_grant,
            "development_grant": self.development_grant_view(),
            "development_grant_record": self.development_grant,
        }

    # -- Development submission grant ---------------------------------------------
    # Separate from the read-only grant. It never widens that grant and the read-only grant never
    # widens it. It authorizes only narrowly scoped development work, never deployment, restarts,
    # termination, destructive operations or manufacturing release.

    def grant_development(
        self,
        *,
        scopes: list[str],
        assignees: list[str],
        duration_s: int,
        max_open: int,
        granted_by: str,
        now: datetime | None = None,
    ) -> None:
        current = now or datetime.now(UTC)
        self.development_grant = {
            "scopes": sorted(set(scopes)),
            "assignees": sorted(set(assignees)),
            "max_open": int(max_open),
            "granted_by": granted_by,
            "granted_at": _iso_now(current),
            "expires_at": _iso_now(current + timedelta(seconds=int(duration_s))),
            "revoked_at": None,
        }
        self.updated_at = _iso_now(current)

    def revoke_development_grant(self, now: datetime | None = None) -> None:
        if self.development_grant:
            self.development_grant = {**self.development_grant, "revoked_at": _iso_now(now)}
        self.updated_at = _iso_now(now)

    def development_grant_active(self, now: datetime | None = None) -> bool:
        grant = self.development_grant
        if not grant or grant.get("revoked_at"):
            return False
        expires = self._parse_ts(grant.get("expires_at"))
        return bool(expires and (now or datetime.now(UTC)) < expires)

    def development_grant_view(self) -> dict[str, Any]:
        grant = self.development_grant or {}
        active = self.development_grant_active()
        state = "none"
        if grant:
            state = "active" if active else ("revoked" if grant.get("revoked_at") else "expired")
        return {
            "state": state,
            "active": active,
            "scopes": grant.get("scopes") or [],
            "assignees": grant.get("assignees") or [],
            "max_open": grant.get("max_open"),
            "granted_by": grant.get("granted_by"),
            "granted_at": grant.get("granted_at"),
            "expires_at": grant.get("expires_at"),
            "revoked_at": grant.get("revoked_at"),
            "never_authorizes": list(NEVER_AUTHORIZED),
        }

    # -- Dropbox submission grant -------------------------------------------------
    # Write access to the Dropbox Inbox is transport only. An envelope is accepted
    # only inside an owner-issued, time-limited grant that names the operations and
    # recipients it may use.

    def grant(
        self,
        *,
        operations: list[str],
        assignees: list[str],
        duration_s: int,
        max_open: int,
        granted_by: str,
        now: datetime | None = None,
    ) -> None:
        current = now or datetime.now(UTC)
        self.submission_grant = {
            "operations": sorted(set(operations)),
            "assignees": sorted(set(assignees)),
            "max_open": int(max_open),
            "granted_by": granted_by,
            "granted_at": _iso_now(current),
            "expires_at": _iso_now(current + timedelta(seconds=int(duration_s))),
            "revoked_at": None,
        }
        self.updated_at = _iso_now(current)

    def revoke_grant(self, now: datetime | None = None) -> None:
        if self.submission_grant:
            self.submission_grant = {**self.submission_grant, "revoked_at": _iso_now(now)}
        self.updated_at = _iso_now(now)

    def grant_active(self, now: datetime | None = None) -> bool:
        grant = self.submission_grant
        if not grant or grant.get("revoked_at"):
            return False
        expires = self._parse_ts(grant.get("expires_at"))
        return bool(expires and (now or datetime.now(UTC)) < expires)

    def grant_view(self) -> dict[str, Any]:
        grant = self.submission_grant or {}
        active = self.grant_active()
        state = "none"
        if grant:
            state = "active" if active else ("revoked" if grant.get("revoked_at") else "expired")
        return {
            "state": state,
            "active": active,
            "operations": grant.get("operations") or [],
            "assignees": grant.get("assignees") or [],
            "max_open": grant.get("max_open"),
            "granted_by": grant.get("granted_by"),
            "granted_at": grant.get("granted_at"),
            "expires_at": grant.get("expires_at"),
            "revoked_at": grant.get("revoked_at"),
        }

    def display_status(self) -> str:
        if self.mode == "running":
            if self._is_expired():
                return "expired"
            return "running"
        return self.mode

    def _parse_ts(self, value: str | None) -> datetime | None:
        if not value:
            return None
        try:
            return datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError:
            return None

    def _is_expired(self, now: datetime | None = None) -> bool:
        current = now or datetime.now(UTC)
        expires = self._parse_ts(self.expires_at)
        return bool(expires and current >= expires)

    def apply_expiration(self, now: datetime | None = None) -> bool:
        """Transition running → expired when past expires_at."""
        if self.mode != "running":
            return False
        if not self._is_expired(now):
            return False
        self.mode = "expired"
        self.automated_communication = False
        self.stop_reason = "session_expired"
        self.started_at = None
        self.expires_at = None
        self.updated_at = _iso_now(now)
        return True

    def start(self, now: datetime | None = None) -> None:
        current = now or datetime.now(UTC)
        self.mode = "running"
        self.automated_communication = True
        self.stop_reason = ""
        self.check_now_pending = False
        self.started_at = _iso_now(current)
        self.expires_at = _iso_now(current + timedelta(seconds=self.session_duration_s))
        self.updated_at = _iso_now(current)

    def pause(self, now: datetime | None = None) -> None:
        self.mode = "paused"
        self.automated_communication = False
        self.stop_reason = "owner_paused"
        self.started_at = None
        self.expires_at = None
        self.updated_at = _iso_now(now)

    def stop(self, now: datetime | None = None) -> None:
        self.mode = "stopped"
        self.automated_communication = False
        self.stop_reason = "owner_stopped"
        self.check_now_pending = False
        self.started_at = None
        self.expires_at = None
        self.updated_at = _iso_now(now)

    def request_check_now(self, now: datetime | None = None) -> None:
        self.check_now_pending = True
        self.updated_at = _iso_now(now)

    def consume_check_now(self) -> bool:
        if not self.check_now_pending:
            return False
        self.check_now_pending = False
        return True

    def poll_inbox_allowed(self, now: datetime | None = None) -> bool:
        """Continuous inbox polling only while an active, unexpired session is running."""
        if self.apply_expiration(now):
            return False
        return self.mode == "running" and self.automated_communication and bool(self.enable_chatgpt)

    def single_inbox_scan_allowed(self, now: datetime | None = None) -> bool:
        self.apply_expiration(now)
        if self.check_now_pending and self.enable_chatgpt:
            return True
        return self.poll_inbox_allowed(now)

    def dispatch_allowed(self, now: datetime | None = None) -> bool:
        self.apply_expiration(now)
        if self.mode in ("stopped", "expired"):
            return False
        if self.mode == "paused":
            return False
        return self.mode == "running"

    def assignee_enabled(self, assignee: str) -> bool:
        name = assignee.strip().lower()
        if name == "cursor":
            return self.enable_cursor
        if name == "claude":
            return self.enable_claude
        return True

    def accept_new_ai_assignment(self, now: datetime | None = None) -> bool:
        """Block new assignment operations while stopped or paused."""
        self.apply_expiration(now)
        return self.mode == "running" and self.dispatch_allowed(now)

    def idle_poll_interval_s(self) -> int:
        """Session heartbeat when not actively polling Inbox."""
        return max(15, min(self.poll_interval_s, 60))

    def merge_config(self, patch: dict[str, Any], now: datetime | None = None) -> None:
        if "poll_interval_s" in patch:
            self.poll_interval_s = max(5, int(patch["poll_interval_s"]))
        if "session_duration_s" in patch:
            self.session_duration_s = max(60, int(patch["session_duration_s"]))
        for key in ("enable_chatgpt", "enable_cursor", "enable_claude"):
            if key in patch:
                setattr(self, key, bool(patch[key]))
        self.updated_at = _iso_now(now)


def _iso_now(when: datetime | None = None) -> str:
    current = when or datetime.now(UTC)
    if current.tzinfo is None:
        current = current.replace(tzinfo=UTC)
    return current.replace(microsecond=0).isoformat()