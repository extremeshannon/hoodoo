"""Store customer decisions on exact quote line proof revisions."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "b65e242fcf31"
down_revision = "a54d131ebe20"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "mfg_quote_proof_revisions",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("quote_line_id", sa.Uuid(), sa.ForeignKey("mfg_quote_lines.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("revision", sa.Integer(), nullable=False),
        sa.Column("design_id", sa.Uuid(), sa.ForeignKey("mfg_saved_designs.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("configuration", JSONB(), nullable=False),
        sa.Column("artwork_version_id", sa.Uuid(), sa.ForeignKey("mfg_file_versions.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("preview_version_id", sa.Uuid(), sa.ForeignKey("mfg_file_versions.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("created_by", sa.Uuid(), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("decision", sa.String(20)),
        sa.Column("decided_by", sa.Uuid(), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("decided_at", sa.DateTime(timezone=True)),
        sa.Column("comment", sa.Text()),
        sa.UniqueConstraint("quote_line_id", "revision", name="uq_mfg_quote_proof_revision"),
        sa.CheckConstraint("decision IN ('approved', 'changes_requested')", name="ck_mfg_quote_proof_decision"),
    )
    op.add_column("mfg_sales_order_lines", sa.Column("proof_revision_id", sa.Uuid()))
    op.create_foreign_key(
        "fk_mfg_sales_order_line_proof", "mfg_sales_order_lines", "mfg_quote_proof_revisions",
        ["proof_revision_id"], ["id"], ondelete="RESTRICT",
    )


def downgrade():
    op.drop_constraint("fk_mfg_sales_order_line_proof", "mfg_sales_order_lines", type_="foreignkey")
    op.drop_column("mfg_sales_order_lines", "proof_revision_id")
    op.drop_table("mfg_quote_proof_revisions")
