"""Scan identifiers and labels. Codes do not contain prices.

Revision ID: b5f2c7a81d64
Revises: a4e1b6f70c53
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "b5f2c7a81d64"
down_revision = "a4e1b6f70c53"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "mfg_identifiers",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("code", sa.String(80), nullable=False, unique=True),
        sa.Column("symbology", sa.String(20), nullable=False),
        sa.Column("record_type", sa.String(40), nullable=False),
        sa.Column("record_id", sa.String(80), nullable=False),
        sa.Column("label", sa.String(120), nullable=False),
        sa.CheckConstraint("symbology IN ('code128', 'qr', 'upc', 'ean')", name="ck_mfg_identifier_symbology"),
    )
    op.create_table(
        "mfg_scan_events",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("idempotency_key", sa.String(80), nullable=False, unique=True),
        sa.Column("identifier_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("mfg_identifiers.id", ondelete="CASCADE"), nullable=False),
        sa.Column("action", sa.String(40), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("mfg_scan_events")
    op.drop_table("mfg_identifiers")
