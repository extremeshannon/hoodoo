"""Loft work order photos and customer updates.

- loft.work_order_photos: pictures staff take of a job (Forge app or website). Staff only.
- loft.work_order_updates: short notes to the customer ("Reserve packed, ready for pickup"), shown in My Loft and the HHIO app.

Revision ID: e7b3c5d9f1a4
Revises: d5f1a3c7e9b2
"""
from alembic import op

revision = "e7b3c5d9f1a4"
down_revision = "d5f1a3c7e9b2"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
      CREATE TABLE IF NOT EXISTS loft.work_order_photos (
        id SERIAL PRIMARY KEY,
        work_order_id INTEGER NOT NULL REFERENCES loft.work_orders(id) ON DELETE CASCADE,
        path TEXT NOT NULL,
        caption TEXT NOT NULL DEFAULT '',
        by_name TEXT,
        created_at TIMESTAMPTZ NOT NULL DEFAULT now()
      );
      CREATE INDEX IF NOT EXISTS ix_loft_wop_wo ON loft.work_order_photos(work_order_id);
      CREATE TABLE IF NOT EXISTS loft.work_order_updates (
        id SERIAL PRIMARY KEY,
        work_order_id INTEGER NOT NULL REFERENCES loft.work_orders(id) ON DELETE CASCADE,
        body TEXT NOT NULL,
        by_name TEXT,
        pushed INTEGER NOT NULL DEFAULT 0,
        emailed BOOLEAN NOT NULL DEFAULT false,
        created_at TIMESTAMPTZ NOT NULL DEFAULT now()
      );
      CREATE INDEX IF NOT EXISTS ix_loft_wou_wo ON loft.work_order_updates(work_order_id);
    """)


def downgrade() -> None:
    pass  # keep the photos and notes
