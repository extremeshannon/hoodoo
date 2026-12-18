"""Build directions on manufacturing instructions (2026-12-18, Ultimate Dog Bag).

An instruction (mfg_instructions) can now belong to one product variant, and its revision carries:
  mfg_instruction_cut_items   the cut list (webbing, vinyl, velcro, miscellaneous ...), quantities and sizes as text
  mfg_instruction_images      diagrams for a section of the directions (a stored file version)
Steps gain a section (Components, Bottom, Side ...), an optional group heading inside the section
("Inside of bag", "Pocket" ...), an indent depth for sub-steps, and a pending flag for "to be written".

Revision ID: b3d1f7a9c2e5
Revises: a7c3e9f1d2b4
"""
from alembic import op

revision = "b3d1f7a9c2e5"
down_revision = "a7c3e9f1d2b4"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
    ALTER TABLE mfg_instructions ADD COLUMN IF NOT EXISTS variant_id UUID REFERENCES mfg_product_variants(id) ON DELETE SET NULL;
    ALTER TABLE mfg_instructions ADD COLUMN IF NOT EXISTS notes TEXT;
    CREATE INDEX IF NOT EXISTS ix_mfg_instructions_product ON mfg_instructions (product_id);

    ALTER TABLE mfg_instruction_steps ADD COLUMN IF NOT EXISTS section VARCHAR(80);
    ALTER TABLE mfg_instruction_steps ADD COLUMN IF NOT EXISTS group_label VARCHAR(120);
    ALTER TABLE mfg_instruction_steps ADD COLUMN IF NOT EXISTS depth SMALLINT NOT NULL DEFAULT 0;
    ALTER TABLE mfg_instruction_steps ADD COLUMN IF NOT EXISTS pending BOOLEAN NOT NULL DEFAULT false;

    CREATE TABLE IF NOT EXISTS mfg_instruction_cut_items (
      id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
      revision_id UUID NOT NULL REFERENCES mfg_instruction_revisions(id) ON DELETE CASCADE,
      position INTEGER NOT NULL,
      category VARCHAR(40) NOT NULL,
      quantity VARCHAR(20),
      size VARCHAR(60),
      description VARCHAR(255) NOT NULL,
      note TEXT,
      pending BOOLEAN NOT NULL DEFAULT false
    );
    CREATE INDEX IF NOT EXISTS ix_mfg_instruction_cut_items_rev ON mfg_instruction_cut_items (revision_id, position);

    CREATE TABLE IF NOT EXISTS mfg_instruction_images (
      id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
      revision_id UUID NOT NULL REFERENCES mfg_instruction_revisions(id) ON DELETE CASCADE,
      section VARCHAR(80) NOT NULL,
      position INTEGER NOT NULL DEFAULT 1,
      file_version_id UUID NOT NULL REFERENCES mfg_file_versions(id) ON DELETE RESTRICT,
      caption VARCHAR(255)
    );
    CREATE INDEX IF NOT EXISTS ix_mfg_instruction_images_rev ON mfg_instruction_images (revision_id, section, position);
    """)


def downgrade() -> None:
    # Additive only (the deploy guard refuses destructive downgrades). Remove the new tables/columns by hand if needed.
    pass
