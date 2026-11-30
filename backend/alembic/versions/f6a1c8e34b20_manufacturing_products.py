"""Manufacturing products, variants, and revisions.

Revision ID: f6a1c8e34b20
Revises: e4b7a2c19d50
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "f6a1c8e34b20"
down_revision = "e4b7a2c19d50"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "mfg_product_categories",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("parent_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("mfg_product_categories.id", ondelete="RESTRICT")),
        sa.Column("code", sa.String(40), nullable=False),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("description", sa.Text()),
        sa.Column("template_code", sa.String(40), nullable=False, server_default="product"),
        sa.Column("sort_order", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("status", sa.String(20), nullable=False, server_default="active"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("code", name="uq_mfg_product_category_code"),
        sa.CheckConstraint("status IN ('active', 'archived')", name="ck_mfg_product_category_status"),
    )
    op.create_table(
        "mfg_products",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("category_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("mfg_product_categories.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("code", sa.String(40), nullable=False),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("description", sa.Text()),
        sa.Column("specifications", postgresql.JSONB()),
        sa.Column("product_type", sa.String(20), nullable=False),
        sa.Column("fulfillment_type", sa.String(20), nullable=False),
        sa.Column("unit_id", sa.SmallInteger(), sa.ForeignKey("mfg_units.id", ondelete="RESTRICT")),
        sa.Column("status", sa.String(20), nullable=False, server_default="active"),
        sa.Column("manufacturing_status", sa.String(20), nullable=False, server_default="development"),
        sa.Column("notes", sa.Text()),
        sa.Column("dropbox_id", sa.String(120)),
        sa.Column("dropbox_path", sa.Text()),
        sa.Column("template_version", sa.Integer()),
        sa.Column("sync_status", sa.String(20), nullable=False, server_default="none"),
        sa.Column("sync_error", sa.Text()),
        sa.Column("created_by", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("code", name="uq_mfg_product_code"),
        sa.CheckConstraint(
            "product_type IN ('manufactured', 'purchased', 'blank', 'subassembly', 'custom', 'prototype')",
            name="ck_mfg_product_type",
        ),
        sa.CheckConstraint(
            "fulfillment_type IN ('stocked', 'made_to_order', 'configured', 'quote_required')",
            name="ck_mfg_product_fulfillment",
        ),
        sa.CheckConstraint("status IN ('active', 'inactive', 'archived')", name="ck_mfg_product_status"),
        sa.CheckConstraint(
            "manufacturing_status IN ('development', 'ready', 'on_hold', 'discontinued')",
            name="ck_mfg_product_mfg_status",
        ),
    )
    op.create_index("ix_mfg_products_category_id", "mfg_products", ["category_id"])
    op.create_table(
        "mfg_product_audit",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("product_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("mfg_products.id", ondelete="CASCADE"), nullable=False),
        sa.Column("actor_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("action", sa.String(40), nullable=False),
        sa.Column("detail", postgresql.JSONB()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_mfg_product_audit_product_id", "mfg_product_audit", ["product_id"])
    op.create_table(
        "mfg_product_options",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("product_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("mfg_products.id", ondelete="CASCADE"), nullable=False),
        sa.Column("code", sa.String(40), nullable=False),
        sa.Column("name", sa.String(80), nullable=False),
        sa.Column("sort_order", sa.Integer(), nullable=False, server_default="0"),
        sa.UniqueConstraint("product_id", "code", name="uq_mfg_product_option_code"),
    )
    op.create_index("ix_mfg_product_options_product_id", "mfg_product_options", ["product_id"])
    op.create_table(
        "mfg_product_option_values",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("option_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("mfg_product_options.id", ondelete="CASCADE"), nullable=False),
        sa.Column("code", sa.String(40), nullable=False),
        sa.Column("label", sa.String(80), nullable=False),
        sa.Column("sort_order", sa.Integer(), nullable=False, server_default="0"),
        sa.UniqueConstraint("option_id", "code", name="uq_mfg_product_option_value_code"),
    )
    op.create_index("ix_mfg_product_option_values_option_id", "mfg_product_option_values", ["option_id"])
    op.create_table(
        "mfg_product_variants",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("product_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("mfg_products.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("sku", sa.String(80), nullable=False),
        sa.Column("description", sa.Text()),
        sa.Column("active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("combination_key", sa.String(400)),
        sa.Column("dropbox_id", sa.String(120)),
        sa.Column("dropbox_path", sa.Text()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("sku", name="uq_mfg_product_variant_sku"),
        sa.UniqueConstraint("product_id", "combination_key", name="uq_mfg_product_variant_combination"),
    )
    op.create_index("ix_mfg_product_variants_product_id", "mfg_product_variants", ["product_id"])
    op.create_table(
        "mfg_variant_option_values",
        sa.Column("variant_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("mfg_product_variants.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("option_value_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("mfg_product_option_values.id", ondelete="RESTRICT"), primary_key=True),
        sa.Column("option_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("mfg_product_options.id", ondelete="RESTRICT"), nullable=False),
        sa.UniqueConstraint("variant_id", "option_id", name="uq_mfg_variant_one_value_per_option"),
    )
    op.create_table(
        "mfg_product_revisions",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("product_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("mfg_products.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("revision_number", sa.Integer(), nullable=False),
        sa.Column("description", sa.Text()),
        sa.Column("change_notes", sa.Text()),
        sa.Column("status", sa.String(20), nullable=False, server_default="draft"),
        sa.Column("snapshot", postgresql.JSONB()),
        sa.Column("created_by", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("approved_by", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("approved_at", sa.DateTime(timezone=True)),
        sa.Column("effective_at", sa.DateTime(timezone=True)),
        sa.UniqueConstraint("product_id", "revision_number", name="uq_mfg_product_revision_number"),
        sa.CheckConstraint(
            "status IN ('draft', 'in_review', 'approved', 'superseded', 'archived')",
            name="ck_mfg_product_revision_status",
        ),
    )
    op.create_index("ix_mfg_product_revisions_product_id", "mfg_product_revisions", ["product_id"])
    op.create_table(
        "mfg_product_files",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("product_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("mfg_products.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("file_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("mfg_files.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("role", sa.String(40), nullable=False),
        sa.UniqueConstraint("product_id", "file_id", "role", name="uq_mfg_product_file_role"),
    )
    op.create_index("ix_mfg_product_files_product_id", "mfg_product_files", ["product_id"])
    op.create_table(
        "mfg_variant_files",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("variant_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("mfg_product_variants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("file_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("mfg_files.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("role", sa.String(40), nullable=False),
        sa.UniqueConstraint("variant_id", "file_id", "role", name="uq_mfg_variant_file_role"),
    )
    op.create_index("ix_mfg_variant_files_variant_id", "mfg_variant_files", ["variant_id"])
    op.create_table(
        "mfg_revision_files",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("revision_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("mfg_product_revisions.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("file_version_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("mfg_file_versions.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("role", sa.String(40), nullable=False),
        sa.UniqueConstraint("revision_id", "file_version_id", "role", name="uq_mfg_revision_file_pin"),
    )
    op.create_index("ix_mfg_revision_files_revision_id", "mfg_revision_files", ["revision_id"])
    op.create_table(
        "mfg_product_retail_links",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("product_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("mfg_products.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("retail_product_id", sa.Integer(), sa.ForeignKey("products.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("product_id", "retail_product_id", name="uq_mfg_product_retail"),
        sa.UniqueConstraint("retail_product_id", name="uq_mfg_retail_product_once"),
    )
    op.create_index("ix_mfg_product_retail_links_product_id", "mfg_product_retail_links", ["product_id"])
    op.create_table(
        "mfg_variant_retail_links",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("variant_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("mfg_product_variants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("retail_variant_id", sa.Integer(), sa.ForeignKey("product_variants.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("variant_id", "retail_variant_id", name="uq_mfg_variant_retail"),
        sa.UniqueConstraint("retail_variant_id", name="uq_mfg_retail_variant_once"),
    )
    op.create_index("ix_mfg_variant_retail_links_variant_id", "mfg_variant_retail_links", ["variant_id"])
    op.create_table(
        "mfg_product_customers",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("product_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("mfg_products.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("customer_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("mfg_branding_customers.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("notes", sa.Text()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("product_id", "customer_id", name="uq_mfg_product_customer"),
    )
    op.create_index("ix_mfg_product_customers_product_id", "mfg_product_customers", ["product_id"])
    op.create_table(
        "mfg_product_component_slots",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("product_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("mfg_products.id", ondelete="CASCADE"), nullable=False),
        sa.Column("variant_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("mfg_product_variants.id", ondelete="CASCADE")),
        sa.Column("component_product_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("mfg_products.id", ondelete="RESTRICT")),
        sa.Column("notes", sa.Text()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_mfg_product_component_slots_product_id", "mfg_product_component_slots", ["product_id"])
    op.execute(
        """
        INSERT INTO mfg_product_categories (code, name, template_code, sort_order)
        VALUES
            ('DOG', 'Dog Products', 'product', 1),
            ('SKY', 'Skydiving Products', 'product', 2),
            ('APPAREL', 'Apparel', 'product', 3),
            ('BAGS', 'Bags & Accessories', 'product', 4),
            ('CUSTOM', 'Custom Manufactured Products', 'product', 5),
            ('RND', 'Research & Development', 'product', 6)
        ON CONFLICT (code) DO NOTHING;
        INSERT INTO mfg_permissions (id, code, description)
        SELECT COALESCE((SELECT MAX(id) FROM mfg_permissions), 0) + 1,
               'mfg.products',
               'Manage manufacturing products'
        WHERE NOT EXISTS (SELECT 1 FROM mfg_permissions WHERE code = 'mfg.products');
        INSERT INTO mfg_role_permissions (role_id, permission_id)
        SELECT r.id, p.id
        FROM mfg_roles r
        JOIN mfg_permissions p ON p.code = 'mfg.products'
        WHERE r.code IN ('mfg_admin', 'mfg_librarian')
        ON CONFLICT DO NOTHING;
        """
    )


def downgrade() -> None:
    op.execute("DELETE FROM mfg_role_permissions WHERE permission_id IN (SELECT id FROM mfg_permissions WHERE code = 'mfg.products')")
    op.execute("DELETE FROM mfg_permissions WHERE code = 'mfg.products'")
    op.drop_index("ix_mfg_product_component_slots_product_id", table_name="mfg_product_component_slots")
    op.drop_table("mfg_product_component_slots")
    op.drop_index("ix_mfg_product_customers_product_id", table_name="mfg_product_customers")
    op.drop_table("mfg_product_customers")
    op.drop_index("ix_mfg_variant_retail_links_variant_id", table_name="mfg_variant_retail_links")
    op.drop_table("mfg_variant_retail_links")
    op.drop_index("ix_mfg_product_retail_links_product_id", table_name="mfg_product_retail_links")
    op.drop_table("mfg_product_retail_links")
    op.drop_index("ix_mfg_revision_files_revision_id", table_name="mfg_revision_files")
    op.drop_table("mfg_revision_files")
    op.drop_index("ix_mfg_variant_files_variant_id", table_name="mfg_variant_files")
    op.drop_table("mfg_variant_files")
    op.drop_index("ix_mfg_product_files_product_id", table_name="mfg_product_files")
    op.drop_table("mfg_product_files")
    op.drop_index("ix_mfg_product_revisions_product_id", table_name="mfg_product_revisions")
    op.drop_table("mfg_product_revisions")
    op.drop_table("mfg_variant_option_values")
    op.drop_index("ix_mfg_product_variants_product_id", table_name="mfg_product_variants")
    op.drop_table("mfg_product_variants")
    op.drop_index("ix_mfg_product_option_values_option_id", table_name="mfg_product_option_values")
    op.drop_table("mfg_product_option_values")
    op.drop_index("ix_mfg_product_options_product_id", table_name="mfg_product_options")
    op.drop_table("mfg_product_options")
    op.drop_index("ix_mfg_product_audit_product_id", table_name="mfg_product_audit")
    op.drop_table("mfg_product_audit")
    op.drop_index("ix_mfg_products_category_id", table_name="mfg_products")
    op.drop_table("mfg_products")
    op.drop_table("mfg_product_categories")
