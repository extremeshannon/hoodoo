"""Pin staff authorization and approved routing for sales work orders."""

import sqlalchemy as sa
from alembic import op

revision = "c76f353ada42"
down_revision = "b65e242fcf31"
branch_labels = None
depends_on = None

REFERENCES = (
    ("mfg_sales_order_lines", "product_release_id", "mfg_product_releases"),
    ("mfg_sales_order_lines", "released_by", "users"),
    ("mfg_work_orders", "sales_order_line_id", "mfg_sales_order_lines"),
    ("mfg_work_orders", "route_revision_id", "mfg_route_revisions"),
)


def upgrade():
    for table, column, target in REFERENCES:
        op.add_column(table, sa.Column(column, sa.Uuid(), nullable=True))
        op.create_foreign_key(
            f"fk_{table}_{column}", table, target, [column], ["id"],
            ondelete="SET NULL" if column == "released_by" else "RESTRICT",
        )
    op.add_column("mfg_sales_order_lines", sa.Column("released_at", sa.DateTime(timezone=True)))
    op.create_unique_constraint("uq_mfg_work_order_sales_line", "mfg_work_orders", ["sales_order_line_id"])


def downgrade():
    op.drop_constraint("uq_mfg_work_order_sales_line", "mfg_work_orders", type_="unique")
    op.drop_column("mfg_sales_order_lines", "released_at")
    for table, column, _ in reversed(REFERENCES):
        op.drop_constraint(f"fk_{table}_{column}", table, type_="foreignkey")
        op.drop_column(table, column)
