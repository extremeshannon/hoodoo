"""ChatGPT assignment review ingest (accept / revision / reject)."""

from __future__ import annotations

import hashlib
import json
import re
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.forge.assignment_lifecycle import apply_transition
from app.forge.models import ForgeCommandAssignment

REVIEW_SCHEMA = "forge.command.review.v1"
KEY_RE = re.compile(r"^[A-Za-z0-9._:-]{8,80}$")
VERDICTS = frozenset({"accept", "revision_required", "reject"})


class ReviewValidationError(ValueError):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


def validate_review_envelope(data: Any) -> dict[str, Any]:
    if not isinstance(data, dict):
        raise ReviewValidationError("not_object", "Review must be a JSON object.")
    if data.get("schema") != REVIEW_SCHEMA:
        raise ReviewValidationError("invalid_schema", f"schema must be {REVIEW_SCHEMA}")
    if data.get("sender") != "chatgpt":
        raise ReviewValidationError("invalid_sender", "sender must be chatgpt")
    if data.get("operation") != "review":
        raise ReviewValidationError("invalid_operation", "operation must be review")
    rid = str(data.get("id") or "").strip()
    target = str(data.get("target_assignment") or "").strip()
    if not KEY_RE.fullmatch(rid):
        raise ReviewValidationError("invalid_id", "id must match assignment key format")
    if not KEY_RE.fullmatch(target):
        raise ReviewValidationError("invalid_target", "target_assignment must match assignment key format")
    verdict = str(data.get("verdict") or "").strip().lower()
    if verdict not in VERDICTS:
        raise ReviewValidationError("invalid_verdict", "verdict must be accept, revision_required, or reject")
    text = data.get("text")
    if not isinstance(text, str) or not text.strip():
        raise ReviewValidationError("invalid_text", "text is required")
    return {
        "id": rid,
        "sender": "chatgpt",
        "operation": "review",
        "target_assignment": target,
        "verdict": verdict,
        "text": text.strip()[:8000],
        "originator": str(data.get("originator") or "chatgpt:supervisor")[:64],
    }


def review_digest(envelope: dict[str, Any]) -> str:
    return hashlib.sha256(json.dumps(envelope, sort_keys=True).encode("utf-8")).hexdigest()


def authorize_review_sender(*, sender: str, grant: dict[str, Any]) -> tuple[str, str, str]:
    if sender != "chatgpt":
        return "reject", "sender_not_authorized", "Reviews are accepted only from chatgpt."
    if not grant.get("active"):
        return "hold", "submission_grant_required", f"No active submission grant (state: {grant.get('state')})."
    ops = grant.get("operations") or []
    if "review" not in ops:
        return "reject", "operation_not_granted", "Review operation is not in the submission grant."
    return "allow", "granted", "Within grant."


def apply_chatgpt_review(
    db: Session,
    envelope: dict[str, Any],
    *,
    digest: str,
    actor: str = "chatgpt",
) -> dict[str, Any]:
    target = envelope["target_assignment"]
    row = db.scalar(select(ForgeCommandAssignment).where(ForgeCommandAssignment.key == target))
    if row is None:
        raise ReviewValidationError("assignment_not_found", f"Unknown assignment {target}")
    life = getattr(row, "lifecycle_state", None) or "QUEUED"
    if life not in {"AWAITING_REVIEW", "ACCEPTED"}:
        raise ReviewValidationError(
            "invalid_lifecycle",
            f"Assignment lifecycle is {life}; review requires AWAITING_REVIEW or ACCEPTED.",
        )
    meta = dict(row.lifecycle_meta or {})
    reviews = list(meta.get("chatgpt_reviews") or [])
    if any(item.get("digest") == digest for item in reviews):
        raise ReviewValidationError("duplicate_review", "This review envelope was already applied.")
    if any(item.get("review_id") == envelope["id"] for item in reviews):
        raise ReviewValidationError("duplicate_review_id", "This review id was already applied.")

    verdict = envelope["verdict"]
    transitions: list[str] = []
    if verdict == "accept":
        if life == "AWAITING_REVIEW":
            apply_transition(row, "ACCEPTED", actor=actor, note=envelope["text"][:200])
            transitions.append("AWAITING_REVIEW->ACCEPTED")
            life = "ACCEPTED"
        if life == "ACCEPTED":
            apply_transition(row, "COMPLETED", actor=actor, note="ChatGPT acceptance recorded")
            transitions.append("ACCEPTED->COMPLETED")
    elif verdict == "revision_required":
        apply_transition(row, "REVISION_REQUIRED", actor=actor, note=envelope["text"][:200])
        transitions.append(f"{life}->REVISION_REQUIRED")
    else:
        apply_transition(row, "FAILED", actor=actor, note=envelope["text"][:200])
        transitions.append(f"{life}->FAILED")

    record = {
        "review_id": envelope["id"],
        "target_assignment": target,
        "verdict": verdict,
        "digest": digest,
        "actor": actor,
        "at": datetime.now(UTC).replace(microsecond=0).isoformat(),
        "transitions": transitions,
    }
    reviews.append(record)
    meta["chatgpt_reviews"] = reviews[-20:]
    meta["last_review"] = record
    row.lifecycle_meta = meta
    row.updated_at = datetime.now(UTC)
    db.commit()
    db.refresh(row)
    return {"target": target, "verdict": verdict, "transitions": transitions, "lifecycle_state": row.lifecycle_state}