"""Section 14 sizing: Dropbox-linked standards and product preview config.

Revision ID: f5b6c7d8e9f0
Revises: e3c7a9b12f40
"""

from alembic import op

revision = "f5b6c7d8e9f0"
down_revision = "e3c7a9b12f40"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE mfg_sizing_assets (
            asset_key VARCHAR(120) PRIMARY KEY,
            standard_id VARCHAR(80),
            dropbox_path TEXT NOT NULL,
            expected_sha256 VARCHAR(64),
            verified_sha256 VARCHAR(64),
            verified_at TIMESTAMPTZ,
            verify_state VARCHAR(20) NOT NULL DEFAULT 'pending',
            visibility VARCHAR(12) NOT NULL CHECK (visibility IN ('public', 'internal')),
            mime_hint VARCHAR(80),
            title TEXT,
            updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
        );
        CREATE TABLE mfg_product_sizing (
            product_id UUID PRIMARY KEY REFERENCES mfg_products(id) ON DELETE CASCADE,
            permanent_id VARCHAR(40) NOT NULL UNIQUE,
            body_standard_id VARCHAR(40) NOT NULL,
            body_standard_revision VARCHAR(20) NOT NULL,
            fit_code VARCHAR(10) NOT NULL,
            gender_label TEXT NOT NULL,
            chart_revision VARCHAR(40) NOT NULL,
            chart_asset_key VARCHAR(120) NOT NULL REFERENCES mfg_sizing_assets(asset_key),
            sizes JSONB NOT NULL,
            fabric_line TEXT,
            preview_status VARCHAR(20) NOT NULL DEFAULT 'preview',
            publish_blocked BOOLEAN NOT NULL DEFAULT true,
            size_manufacturing_assets JSONB NOT NULL DEFAULT '{}',
            internal_asset_keys JSONB NOT NULL DEFAULT '[]',
            handoff_sha256 VARCHAR(64),
            updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
        );
        ALTER TABLE mfg_sales_order_lines
            ADD COLUMN IF NOT EXISTS size_chart_revision VARCHAR(40);
        """
    )


def downgrade() -> None:
    op.execute(
        """
        ALTER TABLE mfg_sales_order_lines DROP COLUMN IF EXISTS size_chart_revision;
        DROP TABLE IF EXISTS mfg_product_sizing;
        DROP TABLE IF EXISTS mfg_sizing_assets;
        """
    )