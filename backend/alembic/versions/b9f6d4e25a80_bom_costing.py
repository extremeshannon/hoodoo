"""Bills of materials and cost snapshots. Retail prices are not changed.

Revision ID: b9f6d4e25a80
Revises: a8e5c3d14f70
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "b9f6d4e25a80"
down_revision = "a8e5c3d14f70"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "mfg_boms",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("product_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("mfg_products.id", ondelete="CASCADE"), nullable=False),
        sa.Column("name", sa.String(255), nullable=False),
    )
    op.create_table(
        "mfg_bom_revisions",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("bom_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("mfg_boms.id", ondelete="CASCADE"), nullable=False),
        sa.Column("revision", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(20), nullable=False, server_default="draft"),
        sa.UniqueConstraint("bom_id", "revision", name="uq_mfg_bom_revision"),
        sa.CheckConstraint("status IN ('draft', 'in_review', 'approved', 'superseded', 'archived')", name="ck_mfg_bom_status"),
    )
    op.create_table(
        "mfg_bom_lines",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("revision_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("mfg_bom_revisions.id", ondelete="CASCADE"), nullable=False),
        sa.Column("component_product_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("mfg_products.id", ondelete="RESTRICT")),
        sa.Column("inventory_item_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("mfg_inventory_items.id", ondelete="RESTRICT")),
        sa.Column("description", sa.String(255), nullable=False),
        sa.Column("quantity", sa.Numeric(18, 6), nullable=False),
        sa.Column("unit_id", sa.SmallInteger(), sa.ForeignKey("mfg_units.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("waste_rate", sa.Numeric(8, 6), nullable=False, server_default="0"),
        sa.Column("optional", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("role", sa.String(40), nullable=False, server_default="material"),
        sa.CheckConstraint("quantity > 0", name="ck_mfg_bom_qty"),
        sa.CheckConstraint("(component_product_id IS NOT NULL)::int + (inventory_item_id IS NOT NULL)::int = 1", name="ck_mfg_bom_component"),
    )
    op.create_table(
        "mfg_labor_rates",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("code", sa.String(40), nullable=False, unique=True),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("hourly_rate", sa.Numeric(12, 4)),
        sa.Column("active", sa.Boolean(), nullable=False, server_default=sa.true()),
    )
    op.create_table(
        "mfg_cost_snapshots",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("product_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("mfg_products.id", ondelete="CASCADE"), nullable=False),
        sa.Column("bom_revision_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("mfg_bom_revisions.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("batch_qty", sa.Numeric(18, 6), nullable=False),
        sa.Column("material_cost", sa.Numeric(14, 4)),
        sa.Column("labor_cost", sa.Numeric(14, 4)),
        sa.Column("setup_cost", sa.Numeric(14, 4)),
        sa.Column("unit_cost", sa.Numeric(14, 4)),
        sa.Column("cost_state", sa.String(20), nullable=False),
        sa.Column("missing", sa.Text()),
        sa.Column("calculated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.execute(
        """
        CREATE TRIGGER mfg_bom_revision_guard BEFORE UPDATE ON mfg_bom_revisions
            FOR EACH ROW EXECUTE FUNCTION mfg_guard_approved_revision();
        """
    )


def downgrade() -> None:
    op.execute("DROP TRIGGER IF EXISTS mfg_bom_revision_guard ON mfg_bom_revisions")
    op.drop_table("mfg_cost_snapshots")
    op.drop_table("mfg_labor_rates")
    op.drop_table("mfg_bom_lines")
    op.drop_table("mfg_bom_revisions")
    op.drop_table("mfg_boms")
