import hashlib
from uuid import uuid4

import pytest
from sqlalchemy import delete

from app import models as _models  # noqa: F401 — register users table for assignment FK metadata
from app.database import SessionLocal
from app.forge.chatgpt_review import apply_chatgpt_review, review_digest, validate_review_envelope
from app.forge.models import ForgeCommandAssignment


def test_review_accept_transitions_awaiting_to_completed():
    db = SessionLocal()
    key = f"fc-review-test-{uuid4().hex[:6]}"
    try:
        body = '{"schema":"forge.command.assignment.v2","id":"' + key + '"}'
        row = ForgeCommandAssignment(
            key=key,
            assignment=body,
            assignment_sha256=hashlib.sha256(body.encode()).hexdigest(),
            status="done",
            lifecycle_state="AWAITING_REVIEW",
            lifecycle_meta={},
        )
        db.add(row)
        db.commit()
        envelope = validate_review_envelope(
            {
                "schema": "forge.command.review.v1",
                "id": f"fc-review-{key}",
                "sender": "chatgpt",
                "operation": "review",
                "target_assignment": key,
                "verdict": "accept",
                "text": "Acceptance criteria met.",
            }
        )
        digest = review_digest(envelope)
        out = apply_chatgpt_review(db, envelope, digest=digest)
        db.refresh(row)
        assert out["lifecycle_state"] == "COMPLETED"
        assert row.lifecycle_state == "COMPLETED"
        assert len(row.lifecycle_meta.get("chatgpt_reviews") or []) == 1
    finally:
        db.execute(delete(ForgeCommandAssignment).where(ForgeCommandAssignment.key == key))
        db.commit()
        db.close()


def test_duplicate_review_blocked():
    from app.forge.chatgpt_review import ReviewValidationError

    db = SessionLocal()
    key = f"fc-review-dup-{uuid4().hex[:6]}"
    try:
        body = '{"schema":"forge.command.assignment.v2","id":"' + key + '"}'
        envelope = validate_review_envelope(
            {
                "schema": "forge.command.review.v1",
                "id": f"fc-review-dup-{key}",
                "sender": "chatgpt",
                "operation": "review",
                "target_assignment": key,
                "verdict": "accept",
                "text": "Acceptance criteria met.",
            }
        )
        digest = review_digest(envelope)
        row = ForgeCommandAssignment(
            key=key,
            assignment=body,
            assignment_sha256=hashlib.sha256(body.encode()).hexdigest(),
            status="done",
            lifecycle_state="AWAITING_REVIEW",
            lifecycle_meta={"chatgpt_reviews": [{"review_id": envelope["id"], "digest": digest, "verdict": "accept"}]},
        )
        db.add(row)
        db.commit()
        with pytest.raises(ReviewValidationError) as exc:
            apply_chatgpt_review(db, envelope, digest=digest)
        assert exc.value.code == "duplicate_review"
    finally:
        db.execute(delete(ForgeCommandAssignment).where(ForgeCommandAssignment.key == key))
        db.commit()
        db.close()