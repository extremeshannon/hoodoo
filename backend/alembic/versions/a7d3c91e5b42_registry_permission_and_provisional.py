"""Add a narrow registry permission, its role, and append-only provisional product records."""

from alembic import op

revision = "a7d3c91e5b42"
down_revision = "f092686dfd75"
branch_labels = None
depends_on = None


def upgrade():
    op.execute(
        """
        INSERT INTO mfg_permissions (id, code, description)
        SELECT COALESCE((SELECT MAX(id) FROM mfg_permissions), 0) + 1,
               'mfg.registry',
               'Allocate permanent product identifiers and register development products'
        WHERE NOT EXISTS (SELECT 1 FROM mfg_permissions WHERE code = 'mfg.registry');
        INSERT INTO mfg_roles (id, code, name)
        SELECT gen_random_uuid(), 'mfg_registry', 'Product registry'
        WHERE NOT EXISTS (SELECT 1 FROM mfg_roles WHERE code = 'mfg_registry');
        INSERT INTO mfg_role_permissions (role_id, permission_id)
        SELECT r.id, p.id
        FROM mfg_roles r JOIN mfg_permissions p ON p.code IN ('mfg.view', 'mfg.registry')
        WHERE r.code = 'mfg_registry'
        ON CONFLICT DO NOTHING;
        """
    )
    op.execute(
        """CREATE TABLE mfg_registry_provisional (
            intake_id varchar(125) NOT NULL,
            register_revision int NOT NULL CHECK (register_revision > 0),
            record_class varchar(40) NOT NULL,
            record jsonb NOT NULL,
            imported_by uuid REFERENCES users(id) ON DELETE SET NULL,
            imported_at timestamptz NOT NULL DEFAULT now(),
            PRIMARY KEY (intake_id, register_revision)
        )"""
    )
    op.execute(
        """CREATE FUNCTION mfg_registry_provisional_append_only() RETURNS trigger LANGUAGE plpgsql AS $$
            BEGIN RAISE EXCEPTION 'Provisional register history is append-only'; END $$"""
    )
    op.execute(
        """CREATE TRIGGER mfg_registry_provisional_guard BEFORE UPDATE OR DELETE ON mfg_registry_provisional
           FOR EACH ROW EXECUTE FUNCTION mfg_registry_provisional_append_only()"""
    )


def downgrade():
    op.execute(
        """DO $$ BEGIN
            IF EXISTS (SELECT 1 FROM mfg_registry_provisional) THEN
                RAISE EXCEPTION 'Preserve provisional register history and roll back application code only';
            END IF;
        END $$"""
    )
    op.execute("DROP TRIGGER IF EXISTS mfg_registry_provisional_guard ON mfg_registry_provisional")
    op.execute("DROP FUNCTION IF EXISTS mfg_registry_provisional_append_only()")
    op.execute("DROP TABLE mfg_registry_provisional")
    op.execute("DELETE FROM mfg_user_roles WHERE role_id IN (SELECT id FROM mfg_roles WHERE code = 'mfg_registry')")
    op.execute("DELETE FROM mfg_role_permissions WHERE role_id IN (SELECT id FROM mfg_roles WHERE code = 'mfg_registry')")
    op.execute("DELETE FROM mfg_roles WHERE code = 'mfg_registry'")
    op.execute("DELETE FROM mfg_role_permissions WHERE permission_id IN (SELECT id FROM mfg_permissions WHERE code = 'mfg.registry')")
    op.execute("DELETE FROM mfg_permissions WHERE code = 'mfg.registry'")
