"""Add the permanent product registry alongside existing manufacturing identities."""

import json
from pathlib import Path

import sqlalchemy as sa
from alembic import op

revision = "f092686dfd75"
down_revision = "e981575cfc64"
branch_labels = None
depends_on = None


def upgrade():
    statements = (
        """CREATE TABLE mfg_registry_terms (
            dimension varchar(32) NOT NULL, code varchar(40) NOT NULL, label varchar(150) NOT NULL,
            source varchar(300) NOT NULL, created_by uuid REFERENCES users(id) ON DELETE SET NULL,
            created_at timestamptz NOT NULL DEFAULT now(), PRIMARY KEY (dimension, code)
        )""",
        """CREATE TABLE mfg_registry_counters (
            category varchar(3) NOT NULL, product_type varchar(3) NOT NULL,
            last_number bigint NOT NULL CHECK (last_number > 0),
            PRIMARY KEY (category, product_type)
        )""",
        """CREATE TABLE mfg_registry_products (
            permanent_id varchar(40) PRIMARY KEY CHECK (permanent_id ~ '^HF-[A-Z]{3}-[A-Z]{3}-([0-9]{3}|[1-9][0-9]{3,})$' AND right(permanent_id,4) <> '-000'),
            intake_id varchar(125) UNIQUE NOT NULL,
            product_id uuid UNIQUE NOT NULL REFERENCES mfg_products(id) ON DELETE RESTRICT,
            request jsonb NOT NULL, classification jsonb NOT NULL,
            allocated_by uuid REFERENCES users(id) ON DELETE SET NULL, allocated_at timestamptz NOT NULL DEFAULT now(),
            retired_at timestamptz, retired_by uuid REFERENCES users(id) ON DELETE SET NULL
        )""",
        """CREATE TABLE mfg_registry_aliases (
            normalized varchar(100) PRIMARY KEY, alias varchar(100) NOT NULL,
            permanent_id varchar(40) NOT NULL REFERENCES mfg_registry_products(permanent_id) ON DELETE RESTRICT
        )""",
        """CREATE TABLE mfg_registry_colorways (
            permanent_id varchar(40) NOT NULL REFERENCES mfg_registry_products(permanent_id) ON DELETE RESTRICT,
            sequence bigint NOT NULL CHECK (sequence > 0), label varchar(150) NOT NULL,
            regions jsonb NOT NULL, source varchar(300) NOT NULL,
            created_by uuid REFERENCES users(id) ON DELETE SET NULL, created_at timestamptz NOT NULL DEFAULT now(),
            PRIMARY KEY (permanent_id, sequence)
        )""",
        """CREATE TABLE mfg_registry_manifests (
            permanent_id varchar(40) NOT NULL REFERENCES mfg_registry_products(permanent_id) ON DELETE RESTRICT,
            kind varchar(20) NOT NULL CHECK (kind IN ('registration','development')),
            sequence int NOT NULL CHECK (sequence > 0), payload jsonb NOT NULL,
            importer_id uuid REFERENCES users(id) ON DELETE SET NULL, imported_at timestamptz NOT NULL DEFAULT now(),
            PRIMARY KEY (permanent_id, kind, sequence)
        )""",
        """CREATE TABLE mfg_registry_manifest_files (
            permanent_id varchar(40) NOT NULL, kind varchar(20) NOT NULL, sequence int NOT NULL,
            version_id uuid NOT NULL REFERENCES mfg_file_versions(id) ON DELETE RESTRICT,
            role varchar(40) NOT NULL, PRIMARY KEY (permanent_id, kind, sequence, version_id, role),
            FOREIGN KEY (permanent_id, kind, sequence) REFERENCES mfg_registry_manifests(permanent_id, kind, sequence)
        )""",
        """CREATE FUNCTION mfg_preserve_registry_identity() RETURNS trigger LANGUAGE plpgsql AS $$
            BEGIN
                IF TG_OP = 'DELETE' THEN RAISE EXCEPTION 'Registry identifiers cannot be deleted'; END IF;
                IF NEW.permanent_id IS DISTINCT FROM OLD.permanent_id OR
                   NEW.product_id IS DISTINCT FROM OLD.product_id OR
                   NEW.intake_id IS DISTINCT FROM OLD.intake_id OR
                   NEW.request IS DISTINCT FROM OLD.request OR
                   (OLD.retired_at IS NOT NULL AND NEW.retired_at IS DISTINCT FROM OLD.retired_at) THEN
                    RAISE EXCEPTION 'Registry identity is permanent';
                END IF;
                RETURN NEW;
            END $$""",
        """CREATE TRIGGER mfg_registry_identity_guard BEFORE UPDATE OR DELETE ON mfg_registry_products
           FOR EACH ROW EXECUTE FUNCTION mfg_preserve_registry_identity()""",
    )
    for statement in statements:
        op.execute(statement)
    op.execute("""INSERT INTO mfg_file_categories (id, code, name, extensions, max_bytes, sniff)
        VALUES (17, 'registry_evidence', 'Registry evidence', ARRAY['csv','json'], 8388608, 'document')""")
    source = Path(__file__).with_name("data") / "HF-STD-001_R001.json"
    registries = json.loads(source.read_text(encoding="utf-8"))["registries"]
    table = sa.table("mfg_registry_terms", *(sa.column(column, sa.String()) for column in ("dimension", "code", "label", "source")))
    op.bulk_insert(table, [
        {"dimension": dimension, "code": code, "label": label, "source": "HF-STD-001 R001"}
        for dimension, terms in registries.items() for code, label in terms.items()
    ])


def downgrade():
    op.execute("""DO $$
        BEGIN
            IF EXISTS (SELECT 1 FROM mfg_registry_products) OR
               EXISTS (SELECT 1 FROM mfg_registry_terms WHERE created_by IS NOT NULL) OR
               EXISTS (SELECT 1 FROM mfg_files WHERE category_id=17) THEN
                RAISE EXCEPTION 'Preserve operational R001 data and roll back application code only';
            END IF;
        END $$""")
    op.execute("DELETE FROM mfg_file_categories WHERE id=17 AND code='registry_evidence'")
    for table in (
        "mfg_registry_manifest_files", "mfg_registry_manifests", "mfg_registry_colorways", "mfg_registry_aliases",
        "mfg_registry_products", "mfg_registry_counters", "mfg_registry_terms",
    ):
        op.drop_table(table)
    op.execute("DROP FUNCTION mfg_preserve_registry_identity()")
