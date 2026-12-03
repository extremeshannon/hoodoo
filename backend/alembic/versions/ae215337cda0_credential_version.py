"""Version account credentials to revoke older sessions after a password change."""

from alembic import op
import sqlalchemy as sa

revision = "ae215337cda0"
down_revision = "e3819fb08c72"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("users", sa.Column("credential_version", sa.Integer(), server_default="0", nullable=False))


def downgrade() -> None:
    op.drop_column("users", "credential_version")
