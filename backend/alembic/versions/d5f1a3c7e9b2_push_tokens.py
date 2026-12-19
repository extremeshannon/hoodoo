"""Phone push for the Hoodoo apps (2026-12-18): Expo push tokens per account, and a log so an alert goes out once.

Revision ID: d5f1a3c7e9b2
Revises: c4e2a8b0d6f1
"""
from alembic import op

revision = "d5f1a3c7e9b2"
down_revision = "c4e2a8b0d6f1"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
    CREATE TABLE IF NOT EXISTS push_tokens (
        id SERIAL PRIMARY KEY,
        user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
        token VARCHAR(255) NOT NULL UNIQUE,
        app VARCHAR(120) NOT NULL DEFAULT '',
        created_at TIMESTAMPTZ NOT NULL DEFAULT now()
    );
    CREATE INDEX IF NOT EXISTS ix_push_tokens_user ON push_tokens (user_id);
    CREATE TABLE IF NOT EXISTS push_log (
        key VARCHAR(160) PRIMARY KEY,
        sent_at TIMESTAMPTZ NOT NULL DEFAULT now()
    );
    """)


def downgrade() -> None:
    # Additive only (the deploy guard refuses destructive downgrades).
    pass
