"""Pattern library, pieces, grading, and cutting layouts.

Revision ID: c4e8b2a71d09
Revises: a1c9e5d83f40
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "c4e8b2a71d09"
down_revision = "a1c9e5d83f40"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "mfg_file_relations",
        sa.Column("kind", sa.String(40), nullable=False, server_default="derived_from"),
    )
    op.create_check_constraint(
        "ck_mfg_file_relation_kind",
        "mfg_file_relations",
        "kind IN ('master_source', 'exported_from', 'derived_from', 'graded_from', 'cutting_layout_from', 'supersedes', 'reference')",
    )
    op.create_table(
        "mfg_pattern_categories",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("code", sa.String(40), nullable=False, unique=True),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("sort_order", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("status", sa.String(20), nullable=False, server_default="active"),
    )
    op.execute(
        """
        INSERT INTO mfg_pattern_categories (code, name, sort_order) VALUES
            ('garment', 'Garment', 10),
            ('accessory', 'Accessory', 20),
            ('component', 'Component', 30),
            ('fixture', 'Fixture or jig', 40)
        """
    )
    op.create_table(
        "mfg_patterns",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("code", sa.String(40), nullable=False, unique=True),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("description", sa.Text()),
        sa.Column("category_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("mfg_pattern_categories.id", ondelete="SET NULL")),
        sa.Column("pattern_type", sa.String(20), nullable=False, server_default="master"),
        sa.Column("master_pattern_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("mfg_patterns.id", ondelete="SET NULL")),
        sa.Column("status", sa.String(20), nullable=False, server_default="draft"),
        sa.Column("notes", sa.Text()),
        sa.Column("photograph_version_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("mfg_file_versions.id", ondelete="SET NULL")),
        sa.Column("created_by", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("pattern_type IN ('master', 'graded', 'variant', 'reusable', 'template', 'fixture')", name="ck_mfg_pattern_type"),
        sa.CheckConstraint("status IN ('draft', 'in_review', 'approved', 'superseded', 'archived')", name="ck_mfg_pattern_status"),
    )
    op.create_table(
        "mfg_pattern_products",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("pattern_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("mfg_patterns.id", ondelete="CASCADE"), nullable=False),
        sa.Column("product_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("mfg_products.id", ondelete="RESTRICT"), nullable=False),
        sa.UniqueConstraint("pattern_id", "product_id", name="uq_mfg_pattern_product"),
    )
    op.create_table(
        "mfg_pattern_variants",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("pattern_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("mfg_patterns.id", ondelete="CASCADE"), nullable=False),
        sa.Column("variant_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("mfg_product_variants.id", ondelete="RESTRICT"), nullable=False),
        sa.UniqueConstraint("pattern_id", "variant_id", name="uq_mfg_pattern_variant"),
    )
    op.create_table(
        "mfg_pattern_sizes",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("pattern_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("mfg_patterns.id", ondelete="CASCADE"), nullable=False),
        sa.Column("name", sa.String(40), nullable=False),
        sa.Column("sort_order", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("is_base", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("notes", sa.Text()),
        sa.UniqueConstraint("pattern_id", "name", name="uq_mfg_pattern_size_name"),
    )
    op.create_table(
        "mfg_pattern_revisions",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("pattern_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("mfg_patterns.id", ondelete="CASCADE"), nullable=False),
        sa.Column("revision_number", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(20), nullable=False, server_default="draft"),
        sa.Column("change_note", sa.Text()),
        sa.Column("created_by", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("approved_by", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("approved_at", sa.DateTime(timezone=True)),
        sa.Column("effective_at", sa.DateTime(timezone=True)),
        sa.UniqueConstraint("pattern_id", "revision_number", name="uq_mfg_pattern_revision_number"),
        sa.CheckConstraint("status IN ('draft', 'in_review', 'approved', 'superseded', 'archived')", name="ck_mfg_pattern_revision_status"),
    )
    op.create_table(
        "mfg_pattern_revision_files",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("revision_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("mfg_pattern_revisions.id", ondelete="CASCADE"), nullable=False),
        sa.Column("file_version_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("mfg_file_versions.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("role", sa.String(40), nullable=False, server_default="reference"),
        sa.UniqueConstraint("revision_id", "file_version_id", "role", name="uq_mfg_pattern_revision_file"),
    )
    op.create_table(
        "mfg_pattern_pieces",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("pattern_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("mfg_patterns.id", ondelete="CASCADE"), nullable=False),
        sa.Column("revision_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("mfg_pattern_revisions.id", ondelete="CASCADE"), nullable=False),
        sa.Column("piece_code", sa.String(40), nullable=False),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("description", sa.Text()),
        sa.Column("size_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("mfg_pattern_sizes.id", ondelete="SET NULL")),
        sa.Column("cut_quantity", sa.Integer()),
        sa.Column("material_ref", sa.String(120)),
        sa.Column("material_layer", sa.String(80)),
        sa.Column("seam_allowance", sa.Numeric(10, 3)),
        sa.Column("units", sa.String(20)),
        sa.Column("grain_direction", sa.String(40)),
        sa.Column("stretch_direction", sa.String(40)),
        sa.Column("nap_direction", sa.String(40)),
        sa.Column("cut_on_fold", sa.Boolean()),
        sa.Column("mirrored", sa.Boolean()),
        sa.Column("orientation", sa.String(20)),
        sa.Column("notches", sa.Text()),
        sa.Column("alignment_marks", sa.Text()),
        sa.Column("finished_dimensions", sa.Text()),
        sa.Column("cutting_method", sa.String(80)),
        sa.Column("preview_version_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("mfg_file_versions.id", ondelete="SET NULL")),
        sa.Column("notes", sa.Text()),
        sa.Column("approval_status", sa.String(20), nullable=False, server_default="draft"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("revision_id", "piece_code", name="uq_mfg_pattern_piece_code"),
        sa.CheckConstraint("approval_status IN ('draft', 'in_review', 'approved', 'superseded', 'archived')", name="ck_mfg_pattern_piece_status"),
    )
    op.create_table(
        "mfg_pattern_piece_variants",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("piece_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("mfg_pattern_pieces.id", ondelete="CASCADE"), nullable=False),
        sa.Column("variant_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("mfg_product_variants.id", ondelete="RESTRICT"), nullable=False),
        sa.UniqueConstraint("piece_id", "variant_id", name="uq_mfg_pattern_piece_variant"),
    )
    op.create_table(
        "mfg_pattern_gradings",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("pattern_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("mfg_patterns.id", ondelete="CASCADE"), nullable=False),
        sa.Column("base_size_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("mfg_pattern_sizes.id", ondelete="SET NULL")),
        sa.Column("size_range", sa.String(120)),
        sa.Column("size_chart_note", sa.Text()),
        sa.Column("revision_label", sa.String(40)),
        sa.Column("notes", sa.Text()),
        sa.Column("status", sa.String(20), nullable=False, server_default="draft"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("status IN ('draft', 'in_review', 'approved', 'superseded', 'archived')", name="ck_mfg_pattern_grading_status"),
    )
    op.create_table(
        "mfg_pattern_grading_files",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("grading_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("mfg_pattern_gradings.id", ondelete="CASCADE"), nullable=False),
        sa.Column("file_version_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("mfg_file_versions.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("size_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("mfg_pattern_sizes.id", ondelete="SET NULL")),
        sa.UniqueConstraint("grading_id", "file_version_id", name="uq_mfg_pattern_grading_file"),
    )
    op.create_table(
        "mfg_cutting_layouts",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("product_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("mfg_products.id", ondelete="RESTRICT")),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("material_ref", sa.String(120)),
        sa.Column("material_width", sa.Numeric(10, 3)),
        sa.Column("layout_width", sa.Numeric(10, 3)),
        sa.Column("layout_height", sa.Numeric(10, 3)),
        sa.Column("units", sa.String(20)),
        sa.Column("cut_quantity", sa.Integer()),
        sa.Column("cutting_method", sa.String(80)),
        sa.Column("machine_ref", sa.String(120)),
        sa.Column("estimated_usage", sa.Text()),
        sa.Column("preview_version_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("mfg_file_versions.id", ondelete="SET NULL")),
        sa.Column("lightburn_version_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("mfg_file_versions.id", ondelete="SET NULL")),
        sa.Column("nesting_version_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("mfg_file_versions.id", ondelete="SET NULL")),
        sa.Column("revision_number", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("status", sa.String(20), nullable=False, server_default="draft"),
        sa.Column("notes", sa.Text()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("status IN ('draft', 'in_review', 'approved', 'superseded', 'archived')", name="ck_mfg_cutting_layout_status"),
    )
    op.create_table(
        "mfg_cutting_layout_patterns",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("layout_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("mfg_cutting_layouts.id", ondelete="CASCADE"), nullable=False),
        sa.Column("revision_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("mfg_pattern_revisions.id", ondelete="RESTRICT"), nullable=False),
        sa.UniqueConstraint("layout_id", "revision_id", name="uq_mfg_cutting_layout_pattern"),
    )
    op.create_table(
        "mfg_cutting_layout_variants",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("layout_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("mfg_cutting_layouts.id", ondelete="CASCADE"), nullable=False),
        sa.Column("variant_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("mfg_product_variants.id", ondelete="RESTRICT"), nullable=False),
        sa.UniqueConstraint("layout_id", "variant_id", name="uq_mfg_cutting_layout_variant"),
    )
    op.create_table(
        "mfg_file_review_flags",
        sa.Column("relation_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("mfg_file_relations.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("needs_review", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("flagged_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_table(
        "mfg_pattern_audit",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("pattern_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("mfg_patterns.id", ondelete="CASCADE"), nullable=False),
        sa.Column("actor_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("action", sa.String(40), nullable=False),
        sa.Column("detail", postgresql.JSONB()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )


def downgrade() -> None:
    op.drop_table("mfg_pattern_audit")
    op.drop_table("mfg_file_review_flags")
    op.drop_table("mfg_cutting_layout_variants")
    op.drop_table("mfg_cutting_layout_patterns")
    op.drop_table("mfg_cutting_layouts")
    op.drop_table("mfg_pattern_grading_files")
    op.drop_table("mfg_pattern_gradings")
    op.drop_table("mfg_pattern_piece_variants")
    op.drop_table("mfg_pattern_pieces")
    op.drop_table("mfg_pattern_revision_files")
    op.drop_table("mfg_pattern_revisions")
    op.drop_table("mfg_pattern_sizes")
    op.drop_table("mfg_pattern_variants")
    op.drop_table("mfg_pattern_products")
    op.drop_table("mfg_patterns")
    op.drop_table("mfg_pattern_categories")
    op.drop_constraint("ck_mfg_file_relation_kind", "mfg_file_relations", type_="check")
    op.drop_column("mfg_file_relations", "kind")
