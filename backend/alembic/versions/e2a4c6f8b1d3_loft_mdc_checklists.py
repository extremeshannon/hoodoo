"""Loft: operational MDC reserve checklists on inspections, AAD-installed toggle, rigger seal symbol

Revision ID: e2a4c6f8b1d3
Revises: d1f3a5c7e9b2
"""
from alembic import op

revision = "e2a4c6f8b1d3"
down_revision = "d1f3a5c7e9b2"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TABLE loft.rigs ADD COLUMN IF NOT EXISTS aad_installed BOOLEAN NOT NULL DEFAULT false")
    # Rigs that already list an AAD (or must carry one) start with the toggle on.
    op.execute("""UPDATE loft.rigs SET aad_installed = true
                  WHERE COALESCE(NULLIF(TRIM(aad_mfr), ''), NULLIF(TRIM(aad_model), ''), NULLIF(TRIM(aad), '')) IS NOT NULL
                     OR gear_type IN ('tandem', 'student') OR is_tandem""")
    op.execute("ALTER TABLE loft.riggers ADD COLUMN IF NOT EXISTS seal_symbol TEXT")
    op.execute("ALTER TABLE loft.inspections ADD COLUMN IF NOT EXISTS mdc_doc TEXT")
    op.execute("ALTER TABLE loft.inspections ADD COLUMN IF NOT EXISTS mdc_revision TEXT")
    op.execute("ALTER TABLE loft.inspections ADD COLUMN IF NOT EXISTS mdc_results JSONB")
    op.execute("ALTER TABLE loft.inspections ADD COLUMN IF NOT EXISTS aad_installed BOOLEAN")


def downgrade() -> None:
    for c in ("aad_installed", "mdc_results", "mdc_revision", "mdc_doc"):
        op.execute(f"ALTER TABLE loft.inspections DROP COLUMN IF EXISTS {c}")
    op.execute("ALTER TABLE loft.riggers DROP COLUMN IF EXISTS seal_symbol")
    op.execute("ALTER TABLE loft.rigs DROP COLUMN IF EXISTS aad_installed")
