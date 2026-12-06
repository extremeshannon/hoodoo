"""Store operation time windows and employee assignments."""

import sqlalchemy as sa
from alembic import op

revision = "d870464beb53"
down_revision = "c76f353ada42"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("mfg_work_operations", sa.Column("scheduled_start", sa.DateTime(timezone=True)))
    op.add_column("mfg_work_operations", sa.Column("scheduled_end", sa.DateTime(timezone=True)))
    op.add_column("mfg_work_operations", sa.Column("assigned_user_id", sa.Uuid()))
    op.create_foreign_key(
        "fk_mfg_work_operations_assigned_user", "mfg_work_operations", "users",
        ["assigned_user_id"], ["id"], ondelete="SET NULL",
    )
    op.create_check_constraint(
        "ck_mfg_work_operation_schedule_window", "mfg_work_operations",
        "(scheduled_start IS NULL AND scheduled_end IS NULL) OR "
        "(scheduled_start IS NOT NULL AND scheduled_end IS NOT NULL AND scheduled_start < scheduled_end)",
    )


def downgrade():
    op.drop_constraint("ck_mfg_work_operation_schedule_window", "mfg_work_operations", type_="check")
    op.drop_constraint("fk_mfg_work_operations_assigned_user", "mfg_work_operations", type_="foreignkey")
    for column in ("assigned_user_id", "scheduled_end", "scheduled_start"):
        op.drop_column("mfg_work_operations", column)
