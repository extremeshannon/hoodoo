"""Maintenance Development Center: owner-proposed additions (items, sections, to-dos).

New table mdc_additions. Purely additive; development documentation only, nothing operational reads it.

Revision ID: e6a8c0d2f4b6
Revises: d5f7b9c1e3a4
"""
from __future__ import annotations

from alembic import op

revision = "e6a8c0d2f4b6"
down_revision = "d5f7b9c1e3a4"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
    CREATE TABLE IF NOT EXISTS mdc_additions (
      id SERIAL PRIMARY KEY,
      kind VARCHAR(10) NOT NULL,
      ref VARCHAR(80) NOT NULL UNIQUE,
      doc_id VARCHAR(40),
      section_key VARCHAR(4),
      after_ref VARCHAR(80),
      text TEXT NOT NULL,
      note TEXT,
      doc_revision VARCHAR(10),
      user_id VARCHAR(64),
      user_name VARCHAR(160),
      created_at TIMESTAMPTZ NOT NULL DEFAULT now()
    );
    CREATE INDEX IF NOT EXISTS ix_mdc_additions_doc ON mdc_additions (doc_id, id);
    """)


def downgrade() -> None:
    # Kept on purpose: owner additions must not be silently discarded.
    pass
