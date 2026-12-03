"""Organizational stages for products and file associations.

These are filing stages. They are not lifecycle stages and they do not approve a revision.
Existing rows stay unassigned.

Revision ID: b1d4e8a73c02
Revises: a9c3e1b64d20
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "b1d4e8a73c02"
down_revision = "a9c3e1b64d20"
branch_labels = None
depends_on = None

_CHECK = "organization_stage IS NULL OR organization_stage IN ('production', 'in_work', 'archive')"


def upgrade() -> None:
    op.add_column("mfg_products", sa.Column("organization_stage", sa.String(length=20), nullable=True))
    op.create_check_constraint("ck_mfg_product_organization_stage", "mfg_products", _CHECK)
    op.add_column("mfg_product_files", sa.Column("organization_stage", sa.String(length=20), nullable=True))
    op.create_check_constraint("ck_mfg_product_file_organization_stage", "mfg_product_files", _CHECK)
    op.add_column("mfg_variant_files", sa.Column("organization_stage", sa.String(length=20), nullable=True))
    op.create_check_constraint("ck_mfg_variant_file_organization_stage", "mfg_variant_files", _CHECK)


def downgrade() -> None:
    op.drop_constraint("ck_mfg_variant_file_organization_stage", "mfg_variant_files", type_="check")
    op.drop_column("mfg_variant_files", "organization_stage")
    op.drop_constraint("ck_mfg_product_file_organization_stage", "mfg_product_files", type_="check")
    op.drop_column("mfg_product_files", "organization_stage")
    op.drop_constraint("ck_mfg_product_organization_stage", "mfg_products", type_="check")
    op.drop_column("mfg_products", "organization_stage")
