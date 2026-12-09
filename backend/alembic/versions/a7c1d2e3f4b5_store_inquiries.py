"""Storefront inquiries: contact messages, quote requests and project submissions.

Revision ID: a7c1d2e3f4b5
Revises: f1a2b3c4d5e6
"""

from alembic import op

revision = "a7c1d2e3f4b5"
down_revision = "f1a2b3c4d5e6"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS store_inquiries (
            id UUID PRIMARY KEY,
            reference VARCHAR(24) NOT NULL UNIQUE,
            kind VARCHAR(20) NOT NULL,
            status VARCHAR(20) NOT NULL DEFAULT 'new',
            name VARCHAR(160) NOT NULL,
            email VARCHAR(320) NOT NULL,
            phone VARCHAR(40),
            organization VARCHAR(160),
            topic VARCHAR(80),
            message TEXT,
            details JSONB NOT NULL DEFAULT '{}'::jsonb,
            attachments JSONB NOT NULL DEFAULT '[]'::jsonb,
            user_id UUID REFERENCES users(id) ON DELETE SET NULL,
            submission_key UUID UNIQUE,
            submission_hash VARCHAR(64),
            staff_note TEXT,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
        )
        """
    )
    op.execute("CREATE INDEX IF NOT EXISTS ix_store_inquiries_created ON store_inquiries (created_at DESC)")
    op.execute("CREATE INDEX IF NOT EXISTS ix_store_inquiries_status ON store_inquiries (status)")


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS store_inquiries")
