"""Equipment, settings, instructions, and routes. No production orders.

Revision ID: a8e5c3d14f70
Revises: f7d8b2c41e60
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "a8e5c3d14f70"
down_revision = "f7d8b2c41e60"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "mfg_equipment",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("code", sa.String(40), nullable=False, unique=True),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("category", sa.String(40), nullable=False),
        sa.Column("manufacturer", sa.String(255)),
        sa.Column("model", sa.String(255)),
        sa.Column("serial_number", sa.String(120)),
        sa.Column("department", sa.String(120)),
        sa.Column("location_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("mfg_storage_locations.id", ondelete="SET NULL")),
        sa.Column("status", sa.String(20), nullable=False, server_default="unknown"),
        sa.Column("purchase_cost", sa.Numeric(12, 2)),
        sa.Column("notes", sa.Text()),
        sa.CheckConstraint("status IN ('unknown', 'in_service', 'out_of_service')", name="ck_mfg_equipment_status"),
    )
    op.create_table(
        "mfg_equipment_capabilities",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("equipment_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("mfg_equipment.id", ondelete="CASCADE"), nullable=False),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("stated_value", sa.String(255)),
        sa.Column("verified_value", sa.String(255)),
        sa.UniqueConstraint("equipment_id", "name", name="uq_mfg_capability"),
    )
    op.create_table(
        "mfg_setting_revisions",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("equipment_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("mfg_equipment.id", ondelete="CASCADE"), nullable=False),
        sa.Column("revision", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(20), nullable=False, server_default="draft"),
        sa.UniqueConstraint("equipment_id", "revision", name="uq_mfg_setting_revision"),
        sa.CheckConstraint("status IN ('draft', 'in_review', 'approved', 'superseded', 'archived')", name="ck_mfg_setting_status"),
    )
    op.create_table(
        "mfg_setting_values",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("revision_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("mfg_setting_revisions.id", ondelete="CASCADE"), nullable=False),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("value", sa.String(255)),
    )
    op.create_table(
        "mfg_maintenance_schedules",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("equipment_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("mfg_equipment.id", ondelete="CASCADE"), nullable=False),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("interval_days", sa.Integer()),
        sa.Column("notes", sa.Text()),
    )
    op.create_table(
        "mfg_maintenance_events",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("equipment_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("mfg_equipment.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("schedule_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("mfg_maintenance_schedules.id", ondelete="SET NULL")),
        sa.Column("performed_on", sa.Date(), nullable=False),
        sa.Column("notes", sa.Text()),
        sa.Column("cost", sa.Numeric(12, 2)),
        sa.Column("downtime_hours", sa.Numeric(8, 2)),
        sa.Column("provider", sa.String(255)),
    )
    op.create_table(
        "mfg_instructions",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("code", sa.String(40), nullable=False, unique=True),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("kind", sa.String(30), nullable=False),
        sa.Column("product_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("mfg_products.id", ondelete="SET NULL")),
    )
    op.create_table(
        "mfg_instruction_revisions",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("instruction_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("mfg_instructions.id", ondelete="CASCADE"), nullable=False),
        sa.Column("revision", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(20), nullable=False, server_default="draft"),
        sa.UniqueConstraint("instruction_id", "revision", name="uq_mfg_instruction_revision"),
        sa.CheckConstraint("status IN ('draft', 'in_review', 'approved', 'superseded', 'archived')", name="ck_mfg_instruction_status"),
    )
    op.create_table(
        "mfg_instruction_steps",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("revision_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("mfg_instruction_revisions.id", ondelete="CASCADE"), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("title", sa.String(255), nullable=False),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("equipment_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("mfg_equipment.id", ondelete="SET NULL")),
        sa.Column("setup_minutes", sa.Integer()),
        sa.Column("run_minutes", sa.Integer()),
        sa.UniqueConstraint("revision_id", "position", name="uq_mfg_step_position"),
    )
    op.create_table(
        "mfg_routes",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("product_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("mfg_products.id", ondelete="CASCADE"), nullable=False),
        sa.Column("name", sa.String(255), nullable=False),
    )
    op.create_table(
        "mfg_route_revisions",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("route_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("mfg_routes.id", ondelete="CASCADE"), nullable=False),
        sa.Column("revision", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(20), nullable=False, server_default="draft"),
        sa.UniqueConstraint("route_id", "revision", name="uq_mfg_route_revision"),
        sa.CheckConstraint("status IN ('draft', 'in_review', 'approved', 'superseded', 'archived')", name="ck_mfg_route_status"),
    )
    op.create_table(
        "mfg_route_operations",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("revision_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("mfg_route_revisions.id", ondelete="CASCADE"), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("instruction_revision_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("mfg_instruction_revisions.id", ondelete="SET NULL")),
        sa.Column("equipment_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("mfg_equipment.id", ondelete="SET NULL")),
        sa.Column("setup_minutes", sa.Integer()),
        sa.Column("run_minutes", sa.Integer()),
        sa.Column("parallel_group", sa.String(40)),
        sa.UniqueConstraint("revision_id", "position", name="uq_mfg_operation_position"),
    )
    op.execute(
        """
        CREATE FUNCTION mfg_guard_approved_revision() RETURNS trigger AS $$
        BEGIN
            IF OLD.status = 'approved' AND (
                NEW.status <> 'superseded'
                OR (to_jsonb(OLD) - 'status') <> (to_jsonb(NEW) - 'status')
            ) THEN
                RAISE EXCEPTION 'approved revisions are immutable';
            END IF;
            RETURN NEW;
        END;
        $$ LANGUAGE plpgsql;
        CREATE TRIGGER mfg_setting_revision_guard BEFORE UPDATE ON mfg_setting_revisions
            FOR EACH ROW EXECUTE FUNCTION mfg_guard_approved_revision();
        CREATE TRIGGER mfg_instruction_revision_guard BEFORE UPDATE ON mfg_instruction_revisions
            FOR EACH ROW EXECUTE FUNCTION mfg_guard_approved_revision();
        CREATE TRIGGER mfg_route_revision_guard BEFORE UPDATE ON mfg_route_revisions
            FOR EACH ROW EXECUTE FUNCTION mfg_guard_approved_revision();
        """
    )


def downgrade() -> None:
    op.execute("DROP TRIGGER IF EXISTS mfg_route_revision_guard ON mfg_route_revisions")
    op.execute("DROP TRIGGER IF EXISTS mfg_instruction_revision_guard ON mfg_instruction_revisions")
    op.execute("DROP TRIGGER IF EXISTS mfg_setting_revision_guard ON mfg_setting_revisions")
    op.execute("DROP FUNCTION IF EXISTS mfg_guard_approved_revision()")
    for name in (
        "mfg_route_operations",
        "mfg_route_revisions",
        "mfg_routes",
        "mfg_instruction_steps",
        "mfg_instruction_revisions",
        "mfg_instructions",
        "mfg_maintenance_events",
        "mfg_maintenance_schedules",
        "mfg_setting_values",
        "mfg_setting_revisions",
        "mfg_equipment_capabilities",
        "mfg_equipment",
    ):
        op.drop_table(name)
