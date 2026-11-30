"""Manufacturing foundation: permissions, units, locations, suppliers, files.

Revision ID: b7c1a9e04d21
Revises: f9b8ce54fd23
Create Date: 2026-11-29

Shop tables are not altered.
"""

from typing import Sequence, Union

from alembic import op

revision: str = "b7c1a9e04d21"
down_revision: Union[str, Sequence[str], None] = "f9b8ce54fd23"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE mfg_permissions (
            id SMALLINT PRIMARY KEY,
            code VARCHAR(40) NOT NULL UNIQUE,
            description TEXT NOT NULL
        );
        CREATE TABLE mfg_roles (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            code VARCHAR(40) NOT NULL UNIQUE,
            name VARCHAR(80) NOT NULL
        );
        CREATE TABLE mfg_role_permissions (
            role_id UUID NOT NULL REFERENCES mfg_roles(id) ON DELETE CASCADE,
            permission_id SMALLINT NOT NULL REFERENCES mfg_permissions(id) ON DELETE CASCADE,
            PRIMARY KEY (role_id, permission_id)
        );
        CREATE TABLE mfg_user_roles (
            user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            role_id UUID NOT NULL REFERENCES mfg_roles(id) ON DELETE CASCADE,
            granted_by UUID REFERENCES users(id) ON DELETE SET NULL,
            granted_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            PRIMARY KEY (user_id, role_id)
        );

        CREATE TABLE mfg_units (
            id SMALLINT PRIMARY KEY,
            code VARCHAR(16) NOT NULL UNIQUE,
            name VARCHAR(80) NOT NULL,
            system VARCHAR(20) NOT NULL CHECK (system IN ('imperial', 'metric', 'independent')),
            dimension VARCHAR(20) NOT NULL CHECK (dimension IN ('length', 'area', 'mass', 'count', 'time')),
            to_base_factor NUMERIC(18, 8) NOT NULL
        );

        CREATE TABLE mfg_storage_locations (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            parent_id UUID REFERENCES mfg_storage_locations(id) ON DELETE RESTRICT,
            code VARCHAR(80) NOT NULL UNIQUE,
            name VARCHAR(255) NOT NULL,
            kind VARCHAR(20) NOT NULL DEFAULT 'bin' CHECK (kind IN ('room', 'rack', 'bin', 'shelf', 'other')),
            notes TEXT,
            active BOOLEAN NOT NULL DEFAULT TRUE
        );
        CREATE INDEX ix_mfg_storage_locations_parent ON mfg_storage_locations (parent_id);

        CREATE TABLE mfg_suppliers (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            code VARCHAR(80) UNIQUE,
            name VARCHAR(255) NOT NULL,
            contact_name VARCHAR(255),
            email VARCHAR(320),
            phone VARCHAR(40),
            notes TEXT,
            active BOOLEAN NOT NULL DEFAULT TRUE,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now()
        );

        CREATE TABLE mfg_file_categories (
            id SMALLINT PRIMARY KEY,
            code VARCHAR(40) NOT NULL UNIQUE,
            name VARCHAR(120) NOT NULL,
            extensions VARCHAR(16)[] NOT NULL,
            max_bytes BIGINT NOT NULL CHECK (max_bytes > 0),
            sniff VARCHAR(20) NOT NULL DEFAULT 'proprietary'
        );

        CREATE TABLE mfg_files (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            category_id SMALLINT NOT NULL REFERENCES mfg_file_categories(id) ON DELETE RESTRICT,
            title VARCHAR(255) NOT NULL,
            description TEXT,
            created_by UUID REFERENCES users(id) ON DELETE SET NULL,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
        );
        CREATE INDEX ix_mfg_files_category ON mfg_files (category_id);
        CREATE INDEX ix_mfg_files_title ON mfg_files (title);

        CREATE TABLE mfg_file_versions (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            file_id UUID NOT NULL REFERENCES mfg_files(id) ON DELETE RESTRICT,
            version_number INTEGER NOT NULL,
            revision_label VARCHAR(40) NOT NULL,
            status VARCHAR(20) NOT NULL DEFAULT 'draft'
                CHECK (status IN ('draft', 'in_review', 'approved', 'superseded', 'archived')),
            file_role VARCHAR(32) NOT NULL DEFAULT 'master_source'
                CHECK (file_role IN ('master_source', 'derived_production', 'preview', 'reference')),
            original_filename VARCHAR(255) NOT NULL,
            storage_key VARCHAR(80) NOT NULL,
            mime_type VARCHAR(120) NOT NULL,
            byte_size BIGINT NOT NULL CHECK (byte_size >= 0),
            sha256 CHAR(64) NOT NULL,
            preview_meta JSONB,
            uploaded_by UUID REFERENCES users(id) ON DELETE SET NULL,
            uploaded_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            approved_by UUID REFERENCES users(id) ON DELETE SET NULL,
            approved_at TIMESTAMPTZ,
            notes TEXT,
            UNIQUE (file_id, version_number),
            UNIQUE (file_id, revision_label)
        );
        CREATE INDEX ix_mfg_file_versions_file ON mfg_file_versions (file_id);
        CREATE INDEX ix_mfg_file_versions_sha ON mfg_file_versions (sha256);
        CREATE INDEX ix_mfg_file_versions_key ON mfg_file_versions (storage_key);

        CREATE TABLE mfg_tags (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            name VARCHAR(80) NOT NULL UNIQUE
        );
        CREATE TABLE mfg_file_tag_links (
            file_id UUID NOT NULL REFERENCES mfg_files(id) ON DELETE CASCADE,
            tag_id UUID NOT NULL REFERENCES mfg_tags(id) ON DELETE CASCADE,
            PRIMARY KEY (file_id, tag_id)
        );

        CREATE TABLE mfg_file_relations (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            source_version_id UUID NOT NULL REFERENCES mfg_file_versions(id) ON DELETE RESTRICT,
            derived_version_id UUID NOT NULL REFERENCES mfg_file_versions(id) ON DELETE RESTRICT,
            created_by UUID REFERENCES users(id) ON DELETE SET NULL,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            UNIQUE (source_version_id, derived_version_id),
            CHECK (source_version_id <> derived_version_id)
        );
        CREATE INDEX ix_mfg_file_relations_source ON mfg_file_relations (source_version_id);
        CREATE INDEX ix_mfg_file_relations_derived ON mfg_file_relations (derived_version_id);

        CREATE TABLE mfg_file_associations (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            file_version_id UUID NOT NULL REFERENCES mfg_file_versions(id) ON DELETE RESTRICT,
            subject_type VARCHAR(40) NOT NULL,
            subject_id UUID NOT NULL,
            relationship VARCHAR(40) NOT NULL DEFAULT 'reference',
            created_by UUID REFERENCES users(id) ON DELETE SET NULL,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            UNIQUE (file_version_id, subject_type, subject_id, relationship)
        );
        CREATE INDEX ix_mfg_file_associations_version ON mfg_file_associations (file_version_id);
        CREATE INDEX ix_mfg_file_associations_subject ON mfg_file_associations (subject_type, subject_id);
        """
    )
    op.execute(
        """
        CREATE OR REPLACE FUNCTION mfg_guard_file_version() RETURNS trigger AS $$
        BEGIN
            IF TG_OP = 'DELETE' THEN
                IF OLD.status IN ('approved', 'superseded') THEN
                    RAISE EXCEPTION 'approved file versions cannot be deleted' USING ERRCODE = 'check_violation';
                END IF;
                RETURN OLD;
            END IF;
            IF NEW.storage_key IS DISTINCT FROM OLD.storage_key
               OR NEW.sha256 IS DISTINCT FROM OLD.sha256
               OR NEW.byte_size IS DISTINCT FROM OLD.byte_size
               OR NEW.original_filename IS DISTINCT FROM OLD.original_filename
               OR NEW.file_id IS DISTINCT FROM OLD.file_id
               OR NEW.version_number IS DISTINCT FROM OLD.version_number
               OR NEW.mime_type IS DISTINCT FROM OLD.mime_type THEN
                RAISE EXCEPTION 'file version content is immutable' USING ERRCODE = 'check_violation';
            END IF;
            IF OLD.status IN ('approved', 'superseded', 'archived') THEN
                IF OLD.status = 'approved' AND NEW.status = 'superseded' THEN
                    RETURN NEW;
                END IF;
                IF OLD.status = 'superseded' AND NEW.status = 'archived' THEN
                    RETURN NEW;
                END IF;
                IF NEW.status IS DISTINCT FROM OLD.status
                   OR NEW.file_role IS DISTINCT FROM OLD.file_role
                   OR NEW.revision_label IS DISTINCT FROM OLD.revision_label
                   OR NEW.notes IS DISTINCT FROM OLD.notes THEN
                    RAISE EXCEPTION 'approved file versions cannot be modified' USING ERRCODE = 'check_violation';
                END IF;
            END IF;
            IF OLD.status = 'in_review'
               AND NEW.status NOT IN ('draft', 'approved', 'archived', 'in_review') THEN
                RAISE EXCEPTION 'invalid file version transition' USING ERRCODE = 'check_violation';
            END IF;
            RETURN NEW;
        END;
        $$ LANGUAGE plpgsql;

        CREATE TRIGGER mfg_file_versions_guard
            BEFORE UPDATE OR DELETE ON mfg_file_versions
            FOR EACH ROW EXECUTE FUNCTION mfg_guard_file_version();

        CREATE OR REPLACE FUNCTION mfg_guard_file_association() RETURNS trigger AS $$
        DECLARE
            ver_status TEXT;
        BEGIN
            IF TG_OP = 'UPDATE' THEN
                RAISE EXCEPTION 'file associations cannot be updated in place' USING ERRCODE = 'check_violation';
            END IF;
            IF TG_OP = 'DELETE' THEN
                SELECT status INTO ver_status FROM mfg_file_versions WHERE id = OLD.file_version_id;
                IF ver_status IN ('approved', 'superseded') THEN
                    RAISE EXCEPTION 'associations of an approved file version cannot be removed' USING ERRCODE = 'check_violation';
                END IF;
                RETURN OLD;
            END IF;
            IF NEW.subject_type = 'storage_location' THEN
                IF NOT EXISTS (SELECT 1 FROM mfg_storage_locations WHERE id = NEW.subject_id) THEN
                    RAISE EXCEPTION 'dangling storage_location association' USING ERRCODE = 'foreign_key_violation';
                END IF;
            ELSIF NEW.subject_type = 'supplier' THEN
                IF NOT EXISTS (SELECT 1 FROM mfg_suppliers WHERE id = NEW.subject_id) THEN
                    RAISE EXCEPTION 'dangling supplier association' USING ERRCODE = 'foreign_key_violation';
                END IF;
            ELSE
                RAISE EXCEPTION 'unsupported file association subject %', NEW.subject_type USING ERRCODE = 'check_violation';
            END IF;
            RETURN NEW;
        END;
        $$ LANGUAGE plpgsql;

        CREATE TRIGGER mfg_file_associations_guard
            BEFORE INSERT OR UPDATE OR DELETE ON mfg_file_associations
            FOR EACH ROW EXECUTE FUNCTION mfg_guard_file_association();

        CREATE OR REPLACE FUNCTION mfg_guard_file_relation() RETURNS trigger AS $$
        DECLARE
            src_status TEXT;
            dst_status TEXT;
        BEGIN
            IF TG_OP = 'UPDATE' THEN
                RAISE EXCEPTION 'file relationships cannot be updated in place' USING ERRCODE = 'check_violation';
            END IF;
            IF TG_OP = 'DELETE' THEN
                SELECT status INTO src_status FROM mfg_file_versions WHERE id = OLD.source_version_id;
                SELECT status INTO dst_status FROM mfg_file_versions WHERE id = OLD.derived_version_id;
                IF src_status IN ('approved', 'superseded') OR dst_status IN ('approved', 'superseded') THEN
                    RAISE EXCEPTION 'relationships of an approved file version cannot be removed' USING ERRCODE = 'check_violation';
                END IF;
                RETURN OLD;
            END IF;
            IF EXISTS (
                SELECT 1 FROM mfg_file_relations
                WHERE source_version_id = NEW.derived_version_id
                  AND derived_version_id = NEW.source_version_id
            ) THEN
                RAISE EXCEPTION 'file relationship would cycle' USING ERRCODE = 'check_violation';
            END IF;
            RETURN NEW;
        END;
        $$ LANGUAGE plpgsql;

        CREATE TRIGGER mfg_file_relations_guard
            BEFORE INSERT OR UPDATE OR DELETE ON mfg_file_relations
            FOR EACH ROW EXECUTE FUNCTION mfg_guard_file_relation();

        CREATE OR REPLACE FUNCTION mfg_guard_library_delete() RETURNS trigger AS $$
        BEGIN
            IF TG_TABLE_NAME = 'mfg_suppliers' THEN
                IF EXISTS (
                    SELECT 1 FROM mfg_file_associations
                    WHERE subject_type = 'supplier' AND subject_id = OLD.id
                ) THEN
                    RAISE EXCEPTION 'supplier is referenced by manufacturing files' USING ERRCODE = 'foreign_key_violation';
                END IF;
            ELSIF TG_TABLE_NAME = 'mfg_storage_locations' THEN
                IF EXISTS (
                    SELECT 1 FROM mfg_file_associations
                    WHERE subject_type = 'storage_location' AND subject_id = OLD.id
                ) THEN
                    RAISE EXCEPTION 'storage location is referenced by manufacturing files' USING ERRCODE = 'foreign_key_violation';
                END IF;
            END IF;
            RETURN OLD;
        END;
        $$ LANGUAGE plpgsql;

        CREATE TRIGGER mfg_suppliers_guard
            BEFORE DELETE ON mfg_suppliers
            FOR EACH ROW EXECUTE FUNCTION mfg_guard_library_delete();
        CREATE TRIGGER mfg_storage_locations_guard
            BEFORE DELETE ON mfg_storage_locations
            FOR EACH ROW EXECUTE FUNCTION mfg_guard_library_delete();
        """
    )
    op.execute(
        """
        INSERT INTO mfg_permissions (id, code, description) VALUES
            (1, 'mfg.view', 'View manufacturing records'),
            (2, 'mfg.download', 'Download manufacturing files'),
            (3, 'mfg.edit', 'Edit manufacturing records'),
            (4, 'mfg.files', 'Upload and manage manufacturing files'),
            (5, 'mfg.approve', 'Approve revisions'),
            (6, 'mfg.inventory', 'Manage inventory'),
            (7, 'mfg.costs', 'View manufacturing costs'),
            (8, 'mfg.equipment', 'Manage equipment'),
            (9, 'mfg.production', 'Manage production'),
            (10, 'mfg.admin', 'Manufacturing administration');

        INSERT INTO mfg_roles (code, name) VALUES
            ('mfg_viewer', 'Manufacturing viewer'),
            ('mfg_reader', 'Manufacturing reader'),
            ('mfg_editor', 'Manufacturing editor'),
            ('mfg_librarian', 'Manufacturing files'),
            ('mfg_approver', 'Manufacturing approver'),
            ('mfg_inventory', 'Manufacturing inventory'),
            ('mfg_costing', 'Manufacturing costs'),
            ('mfg_equipment', 'Manufacturing equipment'),
            ('mfg_production', 'Manufacturing production'),
            ('mfg_admin', 'Manufacturing administrator');

        INSERT INTO mfg_role_permissions (role_id, permission_id)
        SELECT r.id, p.id FROM mfg_roles r JOIN mfg_permissions p ON (
            (r.code = 'mfg_viewer' AND p.code = 'mfg.view')
            OR (r.code = 'mfg_reader' AND p.code IN ('mfg.view', 'mfg.download'))
            OR (r.code = 'mfg_editor' AND p.code IN ('mfg.view', 'mfg.download', 'mfg.edit'))
            OR (r.code = 'mfg_librarian' AND p.code IN ('mfg.view', 'mfg.download', 'mfg.edit', 'mfg.files'))
            OR (r.code = 'mfg_approver' AND p.code IN ('mfg.view', 'mfg.download', 'mfg.approve'))
            OR (r.code = 'mfg_inventory' AND p.code IN ('mfg.view', 'mfg.inventory'))
            OR (r.code = 'mfg_costing' AND p.code IN ('mfg.view', 'mfg.costs'))
            OR (r.code = 'mfg_equipment' AND p.code IN ('mfg.view', 'mfg.download', 'mfg.edit', 'mfg.equipment'))
            OR (r.code = 'mfg_production' AND p.code IN ('mfg.view', 'mfg.download', 'mfg.production'))
            OR (r.code = 'mfg_admin')
        );

        INSERT INTO mfg_units (id, code, name, system, dimension, to_base_factor) VALUES
            (1, 'mm', 'Millimetre', 'metric', 'length', 1),
            (2, 'cm', 'Centimetre', 'metric', 'length', 10),
            (3, 'm', 'Metre', 'metric', 'length', 1000),
            (4, 'in', 'Inch', 'imperial', 'length', 25.4),
            (5, 'yd', 'Yard', 'imperial', 'length', 914.4),
            (6, 'mm2', 'Square millimetre', 'metric', 'area', 1),
            (7, 'in2', 'Square inch', 'imperial', 'area', 645.16),
            (8, 'g', 'Gram', 'metric', 'mass', 1),
            (9, 'kg', 'Kilogram', 'metric', 'mass', 1000),
            (10, 'oz', 'Ounce', 'imperial', 'mass', 28.34952312),
            (11, 'lb', 'Pound', 'imperial', 'mass', 453.59237),
            (12, 'ea', 'Each', 'independent', 'count', 1),
            (13, 'cone', 'Cone', 'independent', 'count', 1),
            (14, 'spool', 'Spool', 'independent', 'count', 1),
            (15, 'min', 'Minute', 'independent', 'time', 1);

        INSERT INTO mfg_file_categories (id, code, name, extensions, max_bytes, sniff) VALUES
            (1, 'clo3d', 'CLO3D projects', ARRAY['zprj'], 536870912, 'proprietary'),
            (2, 'dxf', 'DXF patterns', ARRAY['dxf'], 67108864, 'dxf'),
            (3, 'svg', 'SVG patterns', ARRAY['svg'], 33554432, 'svg'),
            (4, 'pdf', 'PDF patterns', ARRAY['pdf'], 134217728, 'pdf'),
            (5, 'lightburn', 'LightBurn projects', ARRAY['lbrn', 'lbrn2'], 67108864, 'proprietary'),
            (6, 'embroidery_stitch', 'Embroidery stitch files', ARRAY['dst','emb','pes','exp','jef','vp3','hus','xxx'], 33554432, 'proprietary'),
            (7, 'embroidery_design', 'Original embroidery design files', ARRAY['ofm'], 134217728, 'proprietary'),
            (8, 'vector', 'Vector artwork', ARRAY['ai','eps','svg'], 134217728, 'vector'),
            (9, 'raster', 'Raster artwork', ARRAY['png','jpg','jpeg','tif','tiff','webp'], 67108864, 'image'),
            (10, 'screen_art', 'Screen printing artwork', ARRAY['png','jpg','jpeg','tif','tiff','pdf','ai','eps'], 134217728, 'mixed'),
            (11, 'dyesub_art', 'Dye sublimation artwork', ARRAY['png','jpg','jpeg','tif','tiff'], 268435456, 'image'),
            (12, 'emboss_art', 'Embossing artwork', ARRAY['png','jpg','jpeg','svg','pdf','ai'], 67108864, 'mixed'),
            (13, 'photograph', 'Photographs', ARRAY['png','jpg','jpeg','tif','tiff','webp'], 33554432, 'image'),
            (14, 'video', 'Videos', ARRAY['mp4','mov','webm'], 2147483648, 'video'),
            (15, 'document', 'Documents', ARRAY['pdf','txt'], 67108864, 'document'),
            (16, 'model_3d', '3D models', ARRAY['glb','gltf'], 536870912, 'model');
        """
    )


def downgrade() -> None:
    op.execute(
        """
        DROP TRIGGER IF EXISTS mfg_storage_locations_guard ON mfg_storage_locations;
        DROP TRIGGER IF EXISTS mfg_suppliers_guard ON mfg_suppliers;
        DROP TRIGGER IF EXISTS mfg_file_relations_guard ON mfg_file_relations;
        DROP TRIGGER IF EXISTS mfg_file_associations_guard ON mfg_file_associations;
        DROP TRIGGER IF EXISTS mfg_file_versions_guard ON mfg_file_versions;
        DROP FUNCTION IF EXISTS mfg_guard_library_delete();
        DROP FUNCTION IF EXISTS mfg_guard_file_relation();
        DROP FUNCTION IF EXISTS mfg_guard_file_association();
        DROP FUNCTION IF EXISTS mfg_guard_file_version();
        DROP TABLE IF EXISTS mfg_file_associations;
        DROP TABLE IF EXISTS mfg_file_relations;
        DROP TABLE IF EXISTS mfg_file_tag_links;
        DROP TABLE IF EXISTS mfg_tags;
        DROP TABLE IF EXISTS mfg_file_versions;
        DROP TABLE IF EXISTS mfg_files;
        DROP TABLE IF EXISTS mfg_file_categories;
        DROP TABLE IF EXISTS mfg_suppliers;
        DROP TABLE IF EXISTS mfg_storage_locations;
        DROP TABLE IF EXISTS mfg_units;
        DROP TABLE IF EXISTS mfg_user_roles;
        DROP TABLE IF EXISTS mfg_role_permissions;
        DROP TABLE IF EXISTS mfg_roles;
        DROP TABLE IF EXISTS mfg_permissions;
        """
    )
