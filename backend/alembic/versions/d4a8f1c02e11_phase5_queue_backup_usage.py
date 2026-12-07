"""Phase 5 assignment lifecycle, deploy backup records, AI usage.

Revision ID: d4a8f1c02e11
Revises: b8f2e4c91d10
"""

from alembic import op

revision = "d4a8f1c02e11"
down_revision = "b8f2e4c91d10"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        ALTER TABLE forge_command_assignments
          ADD COLUMN IF NOT EXISTS lifecycle_state VARCHAR(32) NOT NULL DEFAULT 'QUEUED',
          ADD COLUMN IF NOT EXISTS queue_category VARCHAR(40) NOT NULL DEFAULT 'documentation',
          ADD COLUMN IF NOT EXISTS priority INTEGER NOT NULL DEFAULT 50,
          ADD COLUMN IF NOT EXISTS workstation VARCHAR(40),
          ADD COLUMN IF NOT EXISTS agent_target VARCHAR(32),
          ADD COLUMN IF NOT EXISTS lifecycle_meta JSONB NOT NULL DEFAULT '{}';

        CREATE TABLE forge_deploy_backups (
            id UUID PRIMARY KEY,
            deploy_label VARCHAR(80) NOT NULL,
            artifact VARCHAR(120) NOT NULL,
            dropbox_path TEXT NOT NULL,
            sha256 VARCHAR(64) NOT NULL,
            byte_size INTEGER NOT NULL,
            verified BOOLEAN NOT NULL DEFAULT false,
            status VARCHAR(20) NOT NULL,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            CONSTRAINT uq_forge_deploy_backup_artifact UNIQUE (deploy_label, artifact)
        );

        CREATE TABLE forge_ai_usage_entries (
            id UUID PRIMARY KEY,
            provider VARCHAR(40) NOT NULL,
            application VARCHAR(40) NOT NULL,
            model VARCHAR(80),
            assignment_key VARCHAR(80),
            workstation VARCHAR(40),
            source VARCHAR(20) NOT NULL DEFAULT 'owner_entered',
            input_tokens INTEGER,
            output_tokens INTEGER,
            total_tokens INTEGER,
            cost_usd VARCHAR(24),
            detail JSONB NOT NULL DEFAULT '{}',
            recorded_at TIMESTAMPTZ NOT NULL DEFAULT now()
        );
        """
    )


def downgrade() -> None:
    raise NotImplementedError("Phase 5 tables are not dropped in production rollback.")