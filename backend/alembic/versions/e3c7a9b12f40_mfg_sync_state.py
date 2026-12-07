"""Persistent manufacturing sync cursors and checkpoints.

Revision ID: e3c7a9b12f40
Revises: d4a8f1c02e11
"""

from alembic import op

revision = "e3c7a9b12f40"
down_revision = "d4a8f1c02e11"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE mfg_sync_state (
            id SMALLINT PRIMARY KEY DEFAULT 1 CHECK (id = 1),
            dropbox_cursors JSONB NOT NULL DEFAULT '{}',
            checkpoint JSONB NOT NULL DEFAULT '{}',
            updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
        );
        INSERT INTO mfg_sync_state (id) VALUES (1);
        """
    )


def downgrade() -> None:
    raise NotImplementedError("mfg_sync_state is not dropped in production rollback.")