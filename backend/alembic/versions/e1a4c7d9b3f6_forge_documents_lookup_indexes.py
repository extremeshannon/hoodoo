"""Indexes matching the Forge monitor's latest-report and revision-counter lookups.

Without them each lookup read the whole forge_documents table. They were first built on the live
database with CREATE INDEX CONCURRENTLY, so there this migration only records the revision.

Revision ID: e1a4c7d9b3f6
Revises: d9f1b3a5c7e2
"""
from alembic import op

revision = "e1a4c7d9b3f6"
down_revision = "d9f1b3a5c7e2"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_forge_documents_latest_received "
        "ON forge_documents (agent_pk, kind, generated_at DESC NULLS LAST, received_at DESC)"
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_forge_documents_instance_counter "
        "ON forge_documents (agent_pk, kind, instance, counter DESC)"
    )


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS ix_forge_documents_instance_counter")
    op.execute("DROP INDEX IF EXISTS ix_forge_documents_latest_received")
