"""Dev Center: dev_events.user_id holds the account id as text (Hoodoo account ids are UUIDs).

Revision ID: d5f7b9c1e3a4
Revises: c4e6a8b0d2f3
"""
from alembic import op

revision = "d5f7b9c1e3a4"
down_revision = "c4e6a8b0d2f3"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TABLE dev_events ALTER COLUMN user_id TYPE VARCHAR(64) USING user_id::text")


def downgrade() -> None:
    op.execute("ALTER TABLE dev_events ALTER COLUMN user_id TYPE INTEGER USING NULLIF(user_id, '')::integer")
