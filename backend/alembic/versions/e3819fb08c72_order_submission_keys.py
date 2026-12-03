"""Store order request keys for safe retries."""

from alembic import op
import sqlalchemy as sa

revision = "e3819fb08c72"
down_revision = "c3e6a0b95d14"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("orders", sa.Column("submission_key", sa.Uuid(), nullable=True))
    op.add_column("orders", sa.Column("submission_hash", sa.String(length=64), nullable=True))
    op.create_unique_constraint("uq_orders_user_submission", "orders", ["user_id", "submission_key"])


def downgrade() -> None:
    op.drop_constraint("uq_orders_user_submission", "orders", type_="unique")
    op.drop_column("orders", "submission_hash")
    op.drop_column("orders", "submission_key")
