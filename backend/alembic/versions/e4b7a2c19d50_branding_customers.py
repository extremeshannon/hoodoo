"""Branding customers, contacts, and design drafts.

Revision ID: e4b7a2c19d50
Revises: d8a4c1e09f32
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "e4b7a2c19d50"
down_revision = "d8a4c1e09f32"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "mfg_branding_customers",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("code", sa.String(40), nullable=False),
        sa.Column("display_name", sa.String(200), nullable=False),
        sa.Column("legal_name", sa.String(200)),
        sa.Column("customer_type", sa.String(20), nullable=False),
        sa.Column("status", sa.String(20), nullable=False, server_default="active"),
        sa.Column("website", sa.String(300)),
        sa.Column("notes", sa.Text()),
        sa.Column("logo_file_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("mfg_files.id", ondelete="SET NULL")),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL"), unique=True),
        sa.Column("dropbox_id", sa.String(120)),
        sa.Column("dropbox_path", sa.Text()),
        sa.Column("template_version", sa.Integer()),
        sa.Column("sync_status", sa.String(20), nullable=False, server_default="none"),
        sa.Column("sync_error", sa.Text()),
        sa.Column("created_by", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("code", name="uq_mfg_branding_customer_code"),
        sa.CheckConstraint(
            "customer_type IN ('individual', 'business', 'organization', 'internal')",
            name="ck_mfg_branding_customer_type",
        ),
        sa.CheckConstraint("status IN ('active', 'inactive', 'archived')", name="ck_mfg_branding_customer_status"),
    )
    op.create_table(
        "mfg_branding_contacts",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("customer_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("mfg_branding_customers.id", ondelete="CASCADE"), nullable=False),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("email", sa.String(320)),
        sa.Column("phone", sa.String(40)),
        sa.Column("role_label", sa.String(80)),
        sa.Column("is_primary", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.create_index("ix_mfg_branding_contacts_customer_id", "mfg_branding_contacts", ["customer_id"])
    op.create_table(
        "mfg_branding_addresses",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("customer_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("mfg_branding_customers.id", ondelete="CASCADE"), nullable=False),
        sa.Column("kind", sa.String(20), nullable=False),
        sa.Column("line1", sa.String(200), nullable=False),
        sa.Column("line2", sa.String(200)),
        sa.Column("city", sa.String(80)),
        sa.Column("region", sa.String(80)),
        sa.Column("postal_code", sa.String(20)),
        sa.Column("country", sa.String(80)),
        sa.UniqueConstraint("customer_id", "kind", name="uq_mfg_branding_address_kind"),
    )
    op.create_table(
        "mfg_branding_audit",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("customer_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("mfg_branding_customers.id", ondelete="CASCADE"), nullable=False),
        sa.Column("actor_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("action", sa.String(40), nullable=False),
        sa.Column("detail", postgresql.JSONB()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_mfg_branding_audit_customer_id", "mfg_branding_audit", ["customer_id"])
    op.create_table(
        "mfg_branding_files",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("customer_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("mfg_branding_customers.id", ondelete="CASCADE"), nullable=False),
        sa.Column("file_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("mfg_files.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("folder_label", sa.String(200)),
        sa.UniqueConstraint("customer_id", "file_id", name="uq_mfg_branding_file"),
    )
    op.create_index("ix_mfg_branding_files_customer_id", "mfg_branding_files", ["customer_id"])
    op.create_table(
        "mfg_branding_designs",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("customer_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("mfg_branding_customers.id", ondelete="CASCADE"), nullable=False),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("design_code", sa.String(40), nullable=False),
        sa.Column("width_mm", sa.Numeric(10, 2)),
        sa.Column("height_mm", sa.Numeric(10, 2)),
        sa.Column("stitch_count", sa.Integer()),
        sa.Column("color_count", sa.Integer()),
        sa.Column("thread_sequence", postgresql.JSONB()),
        sa.Column("placement", sa.Text()),
        sa.Column("approval_status", sa.String(20), nullable=False, server_default="draft"),
        sa.Column("revision_label", sa.String(40), nullable=False, server_default="1"),
        sa.Column("notes", sa.Text()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("customer_id", "design_code", name="uq_mfg_branding_design_code"),
    )
    op.create_index("ix_mfg_branding_designs_customer_id", "mfg_branding_designs", ["customer_id"])
    op.create_table(
        "mfg_branding_design_files",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("design_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("mfg_branding_designs.id", ondelete="CASCADE"), nullable=False),
        sa.Column("file_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("mfg_files.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("role", sa.String(40), nullable=False),
        sa.UniqueConstraint("design_id", "file_id", "role", name="uq_mfg_branding_design_file_role"),
    )
    op.create_table(
        "mfg_branding_associations",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("customer_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("mfg_branding_customers.id", ondelete="CASCADE"), nullable=False),
        sa.Column("kind", sa.String(40), nullable=False),
        sa.Column("target_id", sa.String(80), nullable=False),
        sa.Column("label", sa.String(200)),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("customer_id", "kind", "target_id", name="uq_mfg_branding_association"),
    )
    op.create_index("ix_mfg_branding_associations_customer_id", "mfg_branding_associations", ["customer_id"])
    op.execute(
        """
        INSERT INTO mfg_permissions (id, code, description)
        SELECT COALESCE((SELECT MAX(id) FROM mfg_permissions), 0) + 1,
               'mfg.branding',
               'Manage branding customers'
        WHERE NOT EXISTS (SELECT 1 FROM mfg_permissions WHERE code = 'mfg.branding');
        INSERT INTO mfg_role_permissions (role_id, permission_id)
        SELECT r.id, p.id
        FROM mfg_roles r
        JOIN mfg_permissions p ON p.code = 'mfg.branding'
        WHERE r.code IN ('mfg_admin', 'mfg_librarian')
        ON CONFLICT DO NOTHING;
        """
    )


def downgrade() -> None:
    op.execute("DELETE FROM mfg_role_permissions WHERE permission_id IN (SELECT id FROM mfg_permissions WHERE code = 'mfg.branding')")
    op.execute("DELETE FROM mfg_permissions WHERE code = 'mfg.branding'")
    op.drop_table("mfg_branding_associations")
    op.drop_table("mfg_branding_design_files")
    op.drop_index("ix_mfg_branding_designs_customer_id", table_name="mfg_branding_designs")
    op.drop_table("mfg_branding_designs")
    op.drop_index("ix_mfg_branding_files_customer_id", table_name="mfg_branding_files")
    op.drop_table("mfg_branding_files")
    op.drop_index("ix_mfg_branding_audit_customer_id", table_name="mfg_branding_audit")
    op.drop_table("mfg_branding_audit")
    op.drop_table("mfg_branding_addresses")
    op.drop_index("ix_mfg_branding_contacts_customer_id", table_name="mfg_branding_contacts")
    op.drop_table("mfg_branding_contacts")
    op.drop_table("mfg_branding_customers")
