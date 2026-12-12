"""Website spam folder: loft.web_messages and loft.service_requests get spam_reason.

A row with spam_reason set is held in the Spam folder of Loft > Website Inbox (no email alert); NULL = normal inbox.
Store inquiries use the new "spam" status instead (no schema change). Purely additive.

Revision ID: f3c5e7a9b1d2
Revises: e6a8c0d2f4b6
"""
from __future__ import annotations

from alembic import op

revision = "f3c5e7a9b1d2"
down_revision = "e6a8c0d2f4b6"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
    DO $$ BEGIN
      IF to_regclass('loft.web_messages') IS NOT NULL THEN
        ALTER TABLE loft.web_messages ADD COLUMN IF NOT EXISTS spam_reason varchar(300);
      END IF;
      IF to_regclass('loft.service_requests') IS NOT NULL THEN
        ALTER TABLE loft.service_requests ADD COLUMN IF NOT EXISTS spam_reason varchar(300);
      END IF;
    END $$;
    """)


def downgrade() -> None:
    op.execute("ALTER TABLE IF EXISTS loft.web_messages DROP COLUMN IF EXISTS spam_reason")
    op.execute("ALTER TABLE IF EXISTS loft.service_requests DROP COLUMN IF EXISTS spam_reason")
