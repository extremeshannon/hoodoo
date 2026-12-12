"""Dev Center: work tracker with owner approvals and comments.

Revision ID: c4e6a8b0d2f3
Revises: b3d5f7a9c1e2

New tables: dev_items, dev_events. Purely additive; nothing else reads them.
"""
from alembic import op

revision = "c4e6a8b0d2f3"
down_revision = "b3d5f7a9c1e2"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
    CREATE TABLE IF NOT EXISTS dev_items (
        id SERIAL PRIMARY KEY,
        side VARCHAR(20) NOT NULL,
        slug VARCHAR(80) UNIQUE,
        area VARCHAR(80),
        title VARCHAR(200) NOT NULL,
        summary TEXT,
        done_text TEXT,
        next_text TEXT,
        links TEXT,
        status VARCHAR(30) NOT NULL DEFAULT 'Idea',
        approval VARCHAR(30),
        priority SMALLINT NOT NULL DEFAULT 2,
        created_by VARCHAR(120),
        created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
        updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
    );
    CREATE INDEX IF NOT EXISTS ix_dev_items_side ON dev_items (side, status);
    CREATE TABLE IF NOT EXISTS dev_events (
        id SERIAL PRIMARY KEY,
        item_id INTEGER NOT NULL REFERENCES dev_items(id),
        kind VARCHAR(20) NOT NULL,
        body TEXT,
        from_status VARCHAR(30),
        to_status VARCHAR(30),
        decision VARCHAR(30),
        user_id VARCHAR(64),
        user_name VARCHAR(120),
        created_at TIMESTAMPTZ NOT NULL DEFAULT now()
    );
    CREATE INDEX IF NOT EXISTS ix_dev_events_item ON dev_events (item_id, created_at);
    """)


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS dev_events; DROP TABLE IF EXISTS dev_items;")
