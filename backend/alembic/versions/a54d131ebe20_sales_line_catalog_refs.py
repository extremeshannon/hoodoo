"""Preserve optional manufacturing catalog references on sales lines."""

import sqlalchemy as sa
from alembic import op

revision = "a54d131ebe20"
down_revision = "c7e2a1b04d90"
branch_labels = None
depends_on = None

TABLES = ("mfg_quote_lines", "mfg_sales_order_lines")
REFERENCES = (("product_id", "mfg_products"), ("variant_id", "mfg_product_variants"))


def upgrade():
    for table in TABLES:
        for column, target in REFERENCES:
            op.add_column(table, sa.Column(column, sa.Uuid(), nullable=True))
            op.create_foreign_key(f"fk_{table}_{column}", table, target, [column], ["id"], ondelete="RESTRICT")
        op.create_check_constraint(f"ck_{table}_variant_product", table, "variant_id IS NULL OR product_id IS NOT NULL")


def downgrade():
    for table in TABLES:
        op.drop_constraint(f"ck_{table}_variant_product", table, type_="check")
        for column, _ in reversed(REFERENCES):
            op.drop_constraint(f"fk_{table}_{column}", table, type_="foreignkey")
            op.drop_column(table, column)
