"""Store listings for Forge products, customer profiles and storefront settings.

Revision ID: b8d2e4f6a1c3
Revises: a7c1d2e3f4b5
"""

from alembic import op

revision = "b8d2e4f6a1c3"
down_revision = "a7c1d2e3f4b5"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS store_listings (
            product_id UUID PRIMARY KEY REFERENCES mfg_products(id) ON DELETE CASCADE,
            in_store BOOLEAN NOT NULL DEFAULT FALSE,
            price NUMERIC(10, 2),
            summary TEXT,
            section VARCHAR(20) NOT NULL DEFAULT 'apparel',
            requires_measurements BOOLEAN NOT NULL DEFAULT FALSE,
            option_prices JSONB NOT NULL DEFAULT '{}'::jsonb,
            addons JSONB NOT NULL DEFAULT '[]'::jsonb,
            sort_order INTEGER NOT NULL DEFAULT 100,
            page_slot VARCHAR(30),
            updated_by UUID REFERENCES users(id) ON DELETE SET NULL,
            updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
        )
        """
    )
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS customer_profiles (
            user_id UUID PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
            phone VARCHAR(40),
            company VARCHAR(160),
            address JSONB NOT NULL DEFAULT '{}'::jsonb,
            marketing_opt_in BOOLEAN NOT NULL DEFAULT FALSE,
            email_verified_at TIMESTAMPTZ,
            verify_token_sha256 VARCHAR(64),
            verify_sent_at TIMESTAMPTZ,
            measurements JSONB NOT NULL DEFAULT '{}'::jsonb,
            measurements_updated_at TIMESTAMPTZ,
            updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
        )
        """
    )
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS store_settings (
            key VARCHAR(60) PRIMARY KEY,
            value JSONB NOT NULL,
            updated_by UUID REFERENCES users(id) ON DELETE SET NULL,
            updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
        )
        """
    )


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS store_settings")
    op.execute("DROP TABLE IF EXISTS customer_profiles")
    op.execute("DROP TABLE IF EXISTS store_listings")
