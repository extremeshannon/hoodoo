"""Forge Command persistent operational mode.

Revision ID: b8f2e4c91d10
Revises: a7d3c91e5b42
"""

from alembic import op

revision = "b8f2e4c91d10"
down_revision = "a7d3c91e5b42"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE forge_operational_mode (
            id INTEGER PRIMARY KEY,
            mode VARCHAR(32) NOT NULL,
            reason TEXT,
            resume_required BOOLEAN NOT NULL DEFAULT false,
            checkpoint JSONB NOT NULL DEFAULT '{}',
            changed_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            changed_by VARCHAR(320),
            acknowledged_at TIMESTAMPTZ,
            acknowledged_by VARCHAR(320)
        );
        CREATE TABLE forge_operational_mode_events (
            id UUID PRIMARY KEY,
            previous_mode VARCHAR(32) NOT NULL,
            mode VARCHAR(32) NOT NULL,
            reason TEXT,
            changed_by VARCHAR(320),
            detail JSONB NOT NULL DEFAULT '{}',
            created_at TIMESTAMPTZ NOT NULL DEFAULT now()
        );
        INSERT INTO forge_operational_mode (id, mode, reason, changed_by)
        VALUES (1, 'STANDBY', 'Phase 4 standby implementation default', 'migration');
        """
    )


def downgrade() -> None:
    op.execute("DROP TABLE forge_operational_mode_events")
    op.execute("DROP TABLE forge_operational_mode")