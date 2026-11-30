"""Product development checklists, lifecycle, and tasks.

Revision ID: a1c9e5d83f40
Revises: f6a1c8e34b20
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "a1c9e5d83f40"
down_revision = "f6a1c8e34b20"
branch_labels = None
depends_on = None

LIFECYCLE = (
    "concept",
    "design",
    "prototyping",
    "testing",
    "pre_production",
    "approved_for_production",
    "ready_for_sale",
    "active_production",
    "discontinued",
)


def upgrade() -> None:
    op.add_column(
        "mfg_products",
        sa.Column("lifecycle_stage", sa.String(32), nullable=False, server_default="concept"),
    )
    op.create_check_constraint(
        "ck_mfg_product_lifecycle",
        "mfg_products",
        "lifecycle_stage IN ('" + "', '".join(LIFECYCLE) + "')",
    )
    op.create_table(
        "mfg_product_lifecycle_events",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("product_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("mfg_products.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("from_stage", sa.String(32)),
        sa.Column("to_stage", sa.String(32), nullable=False),
        sa.Column("actor_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("notes", sa.Text()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_mfg_product_lifecycle_events_product_id", "mfg_product_lifecycle_events", ["product_id"])
    op.create_table(
        "mfg_checklist_templates",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("code", sa.String(40), nullable=False),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("scope", sa.String(20), nullable=False, server_default="global"),
        sa.Column("category_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("mfg_product_categories.id", ondelete="RESTRICT")),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(20), nullable=False, server_default="draft"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("published_at", sa.DateTime(timezone=True)),
        sa.UniqueConstraint("code", "version", name="uq_mfg_checklist_template_version"),
        sa.CheckConstraint("scope IN ('global', 'category')", name="ck_mfg_checklist_template_scope"),
        sa.CheckConstraint("status IN ('draft', 'published', 'archived')", name="ck_mfg_checklist_template_status"),
    )
    op.create_table(
        "mfg_checklist_sections",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("template_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("mfg_checklist_templates.id", ondelete="CASCADE"), nullable=False),
        sa.Column("code", sa.String(40), nullable=False),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("sort_order", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("milestone", sa.String(32)),
        sa.UniqueConstraint("template_id", "code", name="uq_mfg_checklist_section_code"),
    )
    op.create_index("ix_mfg_checklist_sections_template_id", "mfg_checklist_sections", ["template_id"])
    op.create_table(
        "mfg_checklist_items",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("section_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("mfg_checklist_sections.id", ondelete="CASCADE"), nullable=False),
        sa.Column("code", sa.String(80), nullable=False),
        sa.Column("title", sa.String(200), nullable=False),
        sa.Column("sort_order", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("required", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("needs_approval", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("auto_key", sa.String(40)),
        sa.Column("dependency_code", sa.String(80)),
        sa.UniqueConstraint("section_id", "code", name="uq_mfg_checklist_item_code"),
    )
    op.create_index("ix_mfg_checklist_items_section_id", "mfg_checklist_items", ["section_id"])
    op.create_table(
        "mfg_product_requirements",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("product_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("mfg_products.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("variant_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("mfg_product_variants.id", ondelete="CASCADE")),
        sa.Column("scope_key", sa.String(36), nullable=False, server_default="product"),
        sa.Column("template_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("mfg_checklist_templates.id", ondelete="SET NULL")),
        sa.Column("template_item_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("mfg_checklist_items.id", ondelete="SET NULL")),
        sa.Column("section_code", sa.String(40), nullable=False),
        sa.Column("section_name", sa.String(200), nullable=False),
        sa.Column("item_code", sa.String(80), nullable=False),
        sa.Column("title", sa.String(200), nullable=False),
        sa.Column("sort_order", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("required", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("needs_approval", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("auto_key", sa.String(40)),
        sa.Column("dependency_code", sa.String(80)),
        sa.Column("milestone", sa.String(32)),
        sa.Column("status", sa.String(20), nullable=False, server_default="not_started"),
        sa.Column("notes", sa.Text()),
        sa.Column("blocker", sa.Text()),
        sa.Column("due_at", sa.DateTime(timezone=True)),
        sa.Column("completed_at", sa.DateTime(timezone=True)),
        sa.Column("completed_by", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("approved_at", sa.DateTime(timezone=True)),
        sa.Column("approved_by", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("responsible_user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("source", sa.String(20), nullable=False, server_default="template"),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("product_id", "scope_key", "item_code", name="uq_mfg_product_requirement"),
        sa.CheckConstraint(
            "status IN ('not_started', 'in_progress', 'awaiting_review', 'complete', 'approved', 'blocked', 'not_applicable')",
            name="ck_mfg_requirement_status",
        ),
        sa.CheckConstraint("source IN ('template', 'product', 'variant')", name="ck_mfg_requirement_source"),
    )
    op.create_index("ix_mfg_product_requirements_product_id", "mfg_product_requirements", ["product_id"])
    op.create_table(
        "mfg_requirement_files",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("requirement_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("mfg_product_requirements.id", ondelete="CASCADE"), nullable=False),
        sa.Column("file_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("mfg_files.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("requirement_id", "file_id", name="uq_mfg_requirement_file"),
    )
    op.create_index("ix_mfg_requirement_files_requirement_id", "mfg_requirement_files", ["requirement_id"])
    op.create_table(
        "mfg_requirement_audit",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("requirement_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("mfg_product_requirements.id", ondelete="CASCADE"), nullable=False),
        sa.Column("actor_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("action", sa.String(40), nullable=False),
        sa.Column("detail", postgresql.JSONB()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_mfg_requirement_audit_requirement_id", "mfg_requirement_audit", ["requirement_id"])
    op.create_table(
        "mfg_revision_requirements",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("revision_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("mfg_product_revisions.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("scope_key", sa.String(36), nullable=False),
        sa.Column("section_code", sa.String(40), nullable=False),
        sa.Column("item_code", sa.String(80), nullable=False),
        sa.Column("title", sa.String(200), nullable=False),
        sa.Column("milestone", sa.String(32)),
        sa.Column("required", sa.Boolean(), nullable=False),
        sa.Column("needs_approval", sa.Boolean(), nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("blocker", sa.Text()),
        sa.Column("approved_at", sa.DateTime(timezone=True)),
        sa.Column("completed_at", sa.DateTime(timezone=True)),
        sa.UniqueConstraint("revision_id", "scope_key", "item_code", name="uq_mfg_revision_requirement"),
    )
    op.create_index("ix_mfg_revision_requirements_revision_id", "mfg_revision_requirements", ["revision_id"])
    op.create_table(
        "mfg_product_releases",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("product_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("mfg_products.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("revision_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("mfg_product_revisions.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("approved_by", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("approved_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("notes", sa.Text()),
    )
    op.create_index("ix_mfg_product_releases_product_id", "mfg_product_releases", ["product_id"])
    op.create_table(
        "mfg_product_tasks",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("product_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("mfg_products.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("requirement_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("mfg_product_requirements.id", ondelete="SET NULL")),
        sa.Column("title", sa.String(200), nullable=False),
        sa.Column("description", sa.Text()),
        sa.Column("priority", sa.String(20), nullable=False, server_default="normal"),
        sa.Column("status", sa.String(20), nullable=False, server_default="open"),
        sa.Column("assigned_user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("due_at", sa.DateTime(timezone=True)),
        sa.Column("depends_on_task_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("mfg_product_tasks.id", ondelete="SET NULL")),
        sa.Column("blocker", sa.Text()),
        sa.Column("completion_notes", sa.Text()),
        sa.Column("created_by", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("completed_at", sa.DateTime(timezone=True)),
        sa.CheckConstraint("priority IN ('low', 'normal', 'high')", name="ck_mfg_task_priority"),
        sa.CheckConstraint("status IN ('open', 'in_progress', 'blocked', 'done')", name="ck_mfg_task_status"),
    )
    op.create_index("ix_mfg_product_tasks_product_id", "mfg_product_tasks", ["product_id"])
    op.create_table(
        "mfg_task_files",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("task_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("mfg_product_tasks.id", ondelete="CASCADE"), nullable=False),
        sa.Column("file_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("mfg_files.id", ondelete="RESTRICT"), nullable=False),
        sa.UniqueConstraint("task_id", "file_id", name="uq_mfg_task_file"),
    )
    op.create_index("ix_mfg_task_files_task_id", "mfg_task_files", ["task_id"])
    from app.mfg.development import seed_default_template

    seed_default_template(op.get_bind())


def downgrade() -> None:
    op.drop_table("mfg_task_files")
    op.drop_table("mfg_product_tasks")
    op.drop_table("mfg_product_releases")
    op.drop_table("mfg_revision_requirements")
    op.drop_table("mfg_requirement_audit")
    op.drop_table("mfg_requirement_files")
    op.drop_table("mfg_product_requirements")
    op.drop_table("mfg_checklist_items")
    op.drop_table("mfg_checklist_sections")
    op.drop_table("mfg_checklist_templates")
    op.drop_table("mfg_product_lifecycle_events")
    op.drop_constraint("ck_mfg_product_lifecycle", "mfg_products", type_="check")
    op.drop_column("mfg_products", "lifecycle_stage")
