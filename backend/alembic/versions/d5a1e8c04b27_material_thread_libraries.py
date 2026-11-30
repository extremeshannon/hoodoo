"""Material and thread libraries. No inventory, cost, or shop stock changes.

Revision ID: d5a1e8c04b27
Revises: c4e8b2a71d09
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "d5a1e8c04b27"
down_revision = "c4e8b2a71d09"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "mfg_material_categories",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("code", sa.String(40), nullable=False, unique=True),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("sort_order", sa.Integer(), nullable=False, server_default="0"),
    )
    op.execute(
        """
        INSERT INTO mfg_material_categories (code, name, sort_order) VALUES
            ('fabric', 'Fabric', 10),
            ('webbing', 'Webbing', 20),
            ('binding', 'Binding', 30),
            ('zipper', 'Zipper', 40),
            ('hardware', 'Hardware', 50),
            ('consumable', 'Consumable', 60),
            ('stabilizer', 'Stabilizer', 70)
        """
    )
    op.create_table(
        "mfg_materials",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("category_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("mfg_material_categories.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("code", sa.String(40), nullable=False, unique=True),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("description", sa.Text()),
        sa.Column("default_unit_id", sa.Integer(), sa.ForeignKey("mfg_units.id", ondelete="RESTRICT")),
        sa.Column("notes", sa.Text()),
        sa.Column("status", sa.String(20), nullable=False, server_default="active"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_table(
        "mfg_material_variants",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("material_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("mfg_materials.id", ondelete="CASCADE"), nullable=False),
        sa.Column("code", sa.String(40), nullable=False),
        sa.Column("color", sa.String(80)),
        sa.Column("width", sa.Numeric(10, 3)),
        sa.Column("width_unit", sa.String(20)),
        sa.Column("supplier_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("mfg_suppliers.id", ondelete="SET NULL")),
        sa.Column("supplier_part_number", sa.String(80)),
        sa.Column("notes", sa.Text()),
        sa.Column("active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.UniqueConstraint("material_id", "code", name="uq_mfg_material_variant_code"),
    )
    op.create_table(
        "mfg_fabric_specs",
        sa.Column("variant_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("mfg_material_variants.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("construction", sa.String(120)),
        sa.Column("weight", sa.Numeric(10, 3)),
        sa.Column("weight_unit", sa.String(20)),
        sa.Column("content", sa.String(200)),
        sa.Column("notes", sa.Text()),
    )
    op.add_column("mfg_pattern_pieces", sa.Column("material_variant_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("mfg_material_variants.id", ondelete="SET NULL")))
    op.create_table(
        "mfg_thread_manufacturers",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("code", sa.String(40), nullable=False, unique=True),
        sa.Column("name", sa.String(200), nullable=False),
    )
    op.create_table(
        "mfg_thread_lines",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("manufacturer_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("mfg_thread_manufacturers.id", ondelete="CASCADE"), nullable=False),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("thread_use", sa.String(20), nullable=False, server_default="both"),
        sa.UniqueConstraint("manufacturer_id", "name", name="uq_mfg_thread_line_name"),
        sa.CheckConstraint("thread_use IN ('sewing', 'embroidery', 'both')", name="ck_mfg_thread_use"),
    )
    op.create_table(
        "mfg_thread_colors",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("line_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("mfg_thread_lines.id", ondelete="CASCADE"), nullable=False),
        sa.Column("manufacturer_color_number", sa.String(40), nullable=False),
        sa.Column("color_name", sa.String(120), nullable=False),
        sa.Column("swatch_hex", sa.String(7)),
        sa.UniqueConstraint("line_id", "manufacturer_color_number", name="uq_mfg_thread_color_number"),
    )
    op.create_table(
        "mfg_thread_variants",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("color_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("mfg_thread_colors.id", ondelete="CASCADE"), nullable=False),
        sa.Column("composition", sa.String(120)),
        sa.Column("construction", sa.String(80), nullable=False, server_default=""),
        sa.Column("size_label", sa.String(40), nullable=False),
        sa.Column("size_system", sa.String(20), nullable=False),
        sa.Column("spool_quantity", sa.Numeric(14, 4)),
        sa.Column("spool_unit_id", sa.Integer(), sa.ForeignKey("mfg_units.id", ondelete="RESTRICT")),
        sa.Column("supplier_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("mfg_suppliers.id", ondelete="SET NULL")),
        sa.Column("supplier_part_number", sa.String(80)),
        sa.Column("active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("notes", sa.Text()),
        sa.UniqueConstraint("color_id", "construction", "size_system", "size_label", name="uq_mfg_thread_variant_size"),
        sa.CheckConstraint("size_system IN ('tex', 'wt', 'denier', 'commercial', 'ticket', 'other')", name="ck_mfg_thread_size_system"),
    )
    op.create_table(
        "mfg_thread_substitutions",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("variant_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("mfg_thread_variants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("substitute_variant_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("mfg_thread_variants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("approved", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("notes", sa.Text()),
        sa.Column("approved_by", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("approved_at", sa.DateTime(timezone=True)),
        sa.UniqueConstraint("variant_id", "substitute_variant_id", name="uq_mfg_thread_substitution"),
        sa.CheckConstraint("variant_id <> substitute_variant_id", name="ck_mfg_thread_substitution_distinct"),
    )
    op.create_table(
        "mfg_design_thread_steps",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("design_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("mfg_branding_designs.id", ondelete="CASCADE"), nullable=False),
        sa.Column("sequence", sa.Integer(), nullable=False),
        sa.Column("thread_variant_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("mfg_thread_variants.id", ondelete="SET NULL")),
        sa.Column("color_name", sa.String(120)),
        sa.Column("notes", sa.Text()),
        sa.UniqueConstraint("design_id", "sequence", name="uq_mfg_design_thread_sequence"),
    )


def downgrade() -> None:
    op.drop_table("mfg_design_thread_steps")
    op.drop_table("mfg_thread_substitutions")
    op.drop_table("mfg_thread_variants")
    op.drop_table("mfg_thread_colors")
    op.drop_table("mfg_thread_lines")
    op.drop_table("mfg_thread_manufacturers")
    op.drop_column("mfg_pattern_pieces", "material_variant_id")
    op.drop_table("mfg_fabric_specs")
    op.drop_table("mfg_material_variants")
    op.drop_table("mfg_materials")
    op.drop_table("mfg_material_categories")
