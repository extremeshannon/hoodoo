"""Pin configurator assets and saved design revisions to file versions."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "e981575cfc64"
down_revision = "d870464beb53"
branch_labels = None
depends_on = None

REFERENCES = (
    ("mfg_config_assets", "file_version_id", "mfg_file_versions"),
    ("mfg_saved_designs", "asset_revision_id", "mfg_config_assets"),
    ("mfg_saved_designs", "prior_design_id", "mfg_saved_designs"),
)


def upgrade():
    for table, column, target in REFERENCES:
        op.add_column(table, sa.Column(column, sa.Uuid(), nullable=True))
        op.create_foreign_key(f"fk_{table}_{column}", table, target, [column], ["id"], ondelete="RESTRICT")
    op.add_column("mfg_config_assets", sa.Column("model_contract", JSONB()))
    op.create_unique_constraint("uq_mfg_saved_design_prior", "mfg_saved_designs", ["prior_design_id"])


def downgrade():
    op.drop_constraint("uq_mfg_saved_design_prior", "mfg_saved_designs", type_="unique")
    op.drop_column("mfg_config_assets", "model_contract")
    for table, column, _ in reversed(REFERENCES):
        op.drop_constraint(f"fk_{table}_{column}", table, type_="foreignkey")
        op.drop_column(table, column)
