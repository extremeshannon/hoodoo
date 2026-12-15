"""GOA: website inbox (getoutaviation.com booking form) and staff sign-in links to SkyForge accounts.

goa.web_requests   booking / contact requests from getoutaviation.com (spam is kept, flagged)
goa.staff_links    Hoodoo user <-> SkyForge user for staff who sign in to GOA with their SkyForge account

Revision ID: d6b8f0a2c4e6
Revises: c3e5a7b9d1f2
"""
from alembic import op

revision = "d6b8f0a2c4e6"
down_revision = "c3e5a7b9d1f2"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
    CREATE TABLE goa.web_requests (
      id SERIAL PRIMARY KEY,
      name VARCHAR(160) NOT NULL,
      email VARCHAR(320) NOT NULL,
      phone VARCHAR(40),
      service VARCHAR(80),
      preferred_date DATE,
      message TEXT,
      spam_reason VARCHAR(200),
      status VARCHAR(20) NOT NULL DEFAULT 'new' CHECK (status IN ('new','replied','booked','closed')),
      read_at TIMESTAMPTZ,
      handled_by_name VARCHAR(120),
      ip VARCHAR(64),
      created_at TIMESTAMPTZ NOT NULL DEFAULT now()
    );
    CREATE INDEX ix_goa_web_requests_created ON goa.web_requests (created_at DESC);

    CREATE TABLE goa.staff_links (
      skyforge_user_id INTEGER PRIMARY KEY,
      user_id UUID NOT NULL UNIQUE REFERENCES public.users(id) ON DELETE CASCADE,
      skyforge_username VARCHAR(120),
      goa_role VARCHAR(40),
      checked_at TIMESTAMPTZ NOT NULL DEFAULT now(),
      last_login_at TIMESTAMPTZ,
      created_at TIMESTAMPTZ NOT NULL DEFAULT now()
    );
    """)


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS goa.staff_links; DROP TABLE IF EXISTS goa.web_requests;")
