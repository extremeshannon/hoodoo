"""Maintenance Development Center: append-only review and approval logs (development documentation only).

New tables: mdc_reviews, mdc_approvals. Purely additive; nothing operational reads them.

Revision ID: b3d5f7a9c1e2
Revises: a3c9e5f71b08
"""
from __future__ import annotations

from alembic import op

revision = "b3d5f7a9c1e2"
down_revision = "a3c9e5f71b08"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
    CREATE TABLE IF NOT EXISTS mdc_reviews (
      id SERIAL PRIMARY KEY,
      doc_id VARCHAR(40) NOT NULL,
      target VARCHAR(80) NOT NULL,
      target_kind VARCHAR(12) NOT NULL,
      status VARCHAR(60),
      comment TEXT,
      kind VARCHAR(20) NOT NULL DEFAULT 'feedback',
      doc_revision VARCHAR(10) NOT NULL,
      user_id UUID,
      user_name VARCHAR(160),
      created_at TIMESTAMPTZ NOT NULL DEFAULT now()
    );
    CREATE INDEX IF NOT EXISTS ix_mdc_reviews_doc ON mdc_reviews (doc_id, created_at DESC);
    CREATE TABLE IF NOT EXISTS mdc_approvals (
      id SERIAL PRIMARY KEY,
      doc_id VARCHAR(40) NOT NULL,
      doc_revision VARCHAR(10) NOT NULL,
      decision VARCHAR(30) NOT NULL,
      note TEXT,
      user_id UUID,
      user_name VARCHAR(160),
      created_at TIMESTAMPTZ NOT NULL DEFAULT now()
    );
    CREATE INDEX IF NOT EXISTS ix_mdc_approvals_doc ON mdc_approvals (doc_id, created_at DESC);
    """)


def downgrade() -> None:
    # Kept on purpose: review history must not be silently discarded.
    pass
