"""Get Out Aviation (GOA) aircraft records: fleet, logbooks, ADs, STC/337, squawks, inspections,
work orders, components, grounding/return to service, documents and an append-only history.

Everything lives in schema `goa`. Table shapes follow SkyForge's aircraft and maintenance tables so
the GOA-owned aircraft could be copied across with their ids. SkyForge reads a few columns of the
jump-plane aircraft and adds squawks through a separate login (see tools/goa-link).

Permissions: goa.view (read), goa.report (add squawks), goa.ground (ground an aircraft),
goa.maint (keep maintenance records), goa.sign (logbook sign-off, return to service), goa.admin.
mfg.admin implies all of them (app/mfg/deps.py user_can).

Revision ID: a0c7f1e2d3b4
Revises: f1a3c5e7b9d1
"""
from alembic import op

revision = "a0c7f1e2d3b4"
down_revision = "f1a3c5e7b9d1"
branch_labels = None
depends_on = None

PERMS = [
    ("goa.view", "Get Out Aviation: see aircraft and maintenance records"),
    ("goa.report", "Get Out Aviation: report squawks"),
    ("goa.ground", "Get Out Aviation: ground an aircraft"),
    ("goa.maint", "Get Out Aviation: keep maintenance records"),
    ("goa.sign", "Get Out Aviation: logbook sign-off and return to service"),
    ("goa.admin", "Get Out Aviation: manage aircraft, mechanics and settings"),
]
ROLES = [
    ("goa_viewer", "GOA Viewer", ["goa.view"]),
    ("goa_pilot", "GOA Pilot", ["goa.view", "goa.report", "goa.ground"]),
    ("goa_mechanic", "GOA Mechanic", ["goa.view", "goa.report", "goa.ground", "goa.maint"]),
    ("goa_chief_pilot", "GOA Chief Pilot", ["goa.view", "goa.report", "goa.ground", "goa.maint", "goa.sign"]),
    ("goa_admin", "GOA Admin", [p for p, _ in PERMS]),
]

BOOKS = "('airframe','engine','prop','engine_left','engine_right')"


def upgrade() -> None:
    op.execute("CREATE SCHEMA IF NOT EXISTS goa")
    op.execute(f"""
    CREATE TABLE goa.aircraft (
        id SERIAL PRIMARY KEY,
        tail_number VARCHAR(20) NOT NULL UNIQUE,
        make VARCHAR(100), model VARCHAR(100), year INT, serial_number VARCHAR(100),
        status VARCHAR(30) NOT NULL DEFAULT 'active' CHECK (status IN ('active','inactive','maintenance')),
        current_hobbs NUMERIC(10,2), current_tach NUMERIC(10,2), hobbs_as_of_date DATE, tach_as_of_date DATE,
        notes TEXT,
        engine_make VARCHAR(64), engine_model VARCHAR(64), engine_serial VARCHAR(64), engine_tt NUMERIC(8,1), engine_tsmoh NUMERIC(8,1),
        prop_make VARCHAR(64), prop_model VARCHAR(64), prop_serial VARCHAR(64), prop_tt NUMERIC(8,1), prop_tso NUMERIC(8,1),
        is_multi_engine BOOLEAN NOT NULL DEFAULT false,
        left_engine_make VARCHAR(64), left_engine_model VARCHAR(64), left_engine_serial VARCHAR(64), left_engine_tt NUMERIC(8,1), left_engine_tsmoh NUMERIC(8,1),
        right_engine_make VARCHAR(64), right_engine_model VARCHAR(64), right_engine_serial VARCHAR(64), right_engine_tt NUMERIC(8,1), right_engine_tsmoh NUMERIC(8,1),
        left_prop_make VARCHAR(64), left_prop_model VARCHAR(64), left_prop_serial VARCHAR(64), left_prop_tt NUMERIC(8,1), left_prop_tso NUMERIC(8,1),
        right_prop_make VARCHAR(64), right_prop_model VARCHAR(64), right_prop_serial VARCHAR(64), right_prop_tt NUMERIC(8,1), right_prop_tso NUMERIC(8,1),
        has_floats BOOLEAN NOT NULL DEFAULT false,
        jump_plane BOOLEAN NOT NULL DEFAULT false,
        skyforge_aircraft_id INT UNIQUE,
        display_order INT,
        created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
        updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
    );
    CREATE TABLE goa.aircraft_specs (
        aircraft_id INT PRIMARY KEY REFERENCES goa.aircraft(id) ON DELETE CASCADE,
        photo_path VARCHAR(255), home_airport VARCHAR(80), category VARCHAR(40), primary_use VARCHAR(60), jump_door VARCHAR(40),
        mtow_lbs NUMERIC(8,1), empty_weight_lbs NUMERIC(8,1), empty_arm_in NUMERIC(7,2), fuel_type VARCHAR(30),
        fuel_capacity_gal NUMERIC(6,1), usable_fuel_gal NUMERIC(6,1), fuel_arm_in NUMERIC(7,2), fuel_burn_gph NUMERIC(5,1),
        engine_hp INT, tbo_hours NUMERIC(7,1), cruise_ktas INT, climb_fpm INT, service_ceiling_ft INT, range_nm INT,
        wingspan VARCHAR(30), length VARCHAR(30), height VARCHAR(30), cg_envelope JSONB, notes TEXT,
        updated_by_name VARCHAR(120), updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
    );
    CREATE TABLE goa.mechanics (
        id SERIAL PRIMARY KEY,
        name VARCHAR(120) NOT NULL, company VARCHAR(120),
        cert_type VARCHAR(20) NOT NULL DEFAULT 'A&P', cert_number VARCHAR(40), has_ia BOOLEAN NOT NULL DEFAULT false,
        phone VARCHAR(40), email VARCHAR(160), active BOOLEAN NOT NULL DEFAULT true, notes VARCHAR(255),
        created_at TIMESTAMPTZ NOT NULL DEFAULT now()
    );
    CREATE TABLE goa.logbook_entries (
        id SERIAL PRIMARY KEY,
        aircraft_id INT NOT NULL REFERENCES goa.aircraft(id) ON DELETE CASCADE,
        book_type VARCHAR(30) NOT NULL DEFAULT 'airframe' CHECK (book_type IN {BOOKS}),
        entry_date DATE NOT NULL,
        tach_time NUMERIC(12,2), hobbs_time NUMERIC(12,2),
        mechanic_id INT REFERENCES goa.mechanics(id) ON DELETE SET NULL,
        mechanic_name VARCHAR(255), mechanic_rating VARCHAR(100),
        description TEXT NOT NULL DEFAULT '',
        entry_type VARCHAR(20),
        visible_to_pilots BOOLEAN NOT NULL DEFAULT false,
        work_order_id INT,
        amends_entry_id INT REFERENCES goa.logbook_entries(id) ON DELETE SET NULL,
        created_by_name VARCHAR(120),
        created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
        locked_at TIMESTAMPTZ, locked_by_name VARCHAR(120)
    );
    CREATE INDEX ON goa.logbook_entries (aircraft_id, book_type, entry_date);
    CREATE TABLE goa.logbook_files (
        id SERIAL PRIMARY KEY,
        entry_id INT NOT NULL REFERENCES goa.logbook_entries(id) ON DELETE CASCADE,
        aircraft_id INT NOT NULL REFERENCES goa.aircraft(id) ON DELETE CASCADE,
        book_type VARCHAR(30) NOT NULL DEFAULT 'airframe' CHECK (book_type IN {BOOKS}),
        file_rel_path VARCHAR(500) NOT NULL, original_name VARCHAR(255), mime_type VARCHAR(100), file_size_bytes INT,
        sha256 CHAR(64), seq_letter VARCHAR(20) NOT NULL DEFAULT 'A',
        created_at TIMESTAMPTZ NOT NULL DEFAULT now()
    );
    -- A signed (locked) logbook entry can't be changed; corrections are new entries that amend it.
    CREATE FUNCTION goa.logbook_lock() RETURNS trigger LANGUAGE plpgsql AS $$
    BEGIN
        IF OLD.locked_at IS NOT NULL AND (NEW.description IS DISTINCT FROM OLD.description
            OR NEW.entry_date IS DISTINCT FROM OLD.entry_date OR NEW.book_type IS DISTINCT FROM OLD.book_type
            OR NEW.mechanic_name IS DISTINCT FROM OLD.mechanic_name OR NEW.tach_time IS DISTINCT FROM OLD.tach_time
            OR NEW.hobbs_time IS DISTINCT FROM OLD.hobbs_time OR NEW.aircraft_id IS DISTINCT FROM OLD.aircraft_id
            OR NEW.locked_at IS DISTINCT FROM OLD.locked_at) THEN
            RAISE EXCEPTION 'This logbook entry is signed and locked. Add an amending entry instead.';
        END IF;
        RETURN NEW;
    END $$;
    CREATE TRIGGER logbook_lock BEFORE UPDATE ON goa.logbook_entries FOR EACH ROW EXECUTE FUNCTION goa.logbook_lock();
    CREATE TABLE goa.ads (
        id SERIAL PRIMARY KEY,
        aircraft_id INT NOT NULL REFERENCES goa.aircraft(id) ON DELETE CASCADE,
        doc_type VARCHAR(4) NOT NULL DEFAULT 'AD',
        category VARCHAR(30) NOT NULL DEFAULT 'airframe' CHECK (category IN ('airframe','engine','prop','appliance')),
        ad_number VARCHAR(100), title VARCHAR(255), applicability VARCHAR(200), effective_date DATE, notes TEXT,
        compliance VARCHAR(20), compliance_method TEXT,
        last_complied_date DATE, last_complied_hobbs NUMERIC(12,2), last_complied_tach NUMERIC(12,2), complied_by VARCHAR(255),
        is_recurring BOOLEAN NOT NULL DEFAULT false, interval_hours NUMERIC(8,1), interval_months INT,
        interval_type VARCHAR(50), interval_value INT,
        next_due_date DATE, next_due_hours NUMERIC(12,2),
        status_override VARCHAR(30) NOT NULL DEFAULT 'ok',
        maintenance_hold BOOLEAN NOT NULL DEFAULT false,
        signed_doc_path VARCHAR(500),
        last_logbook_entry_id INT REFERENCES goa.logbook_entries(id) ON DELETE SET NULL,
        created_at TIMESTAMPTZ NOT NULL DEFAULT now(), updated_at TIMESTAMPTZ
    );
    CREATE TABLE goa.stc_entries (
        id SERIAL PRIMARY KEY,
        aircraft_id INT NOT NULL REFERENCES goa.aircraft(id) ON DELETE CASCADE,
        record_type VARCHAR(30) NOT NULL DEFAULT 'stc' CHECK (record_type IN ('stc','form337')),
        entry_date DATE, title VARCHAR(255), description TEXT, stc_number VARCHAR(100), form337_number VARCHAR(100),
        approval_date DATE, field_approval VARCHAR(255),
        created_at TIMESTAMPTZ NOT NULL DEFAULT now()
    );
    CREATE TABLE goa.stc_files (
        id SERIAL PRIMARY KEY,
        entry_id INT NOT NULL REFERENCES goa.stc_entries(id) ON DELETE CASCADE,
        file_rel_path VARCHAR(500) NOT NULL, original_filename VARCHAR(255), mime_type VARCHAR(100), file_size INT,
        sha256 CHAR(64), sort_order INT NOT NULL DEFAULT 0,
        created_at TIMESTAMPTZ NOT NULL DEFAULT now()
    );
    CREATE TABLE goa.tasks (
        id SERIAL PRIMARY KEY,
        aircraft_id INT NOT NULL REFERENCES goa.aircraft(id) ON DELETE CASCADE,
        title VARCHAR(255) NOT NULL,
        status VARCHAR(30) NOT NULL DEFAULT 'pending' CHECK (status IN ('pending','scheduled','in_progress','done','deferred')),
        due_date DATE, completed_at DATE, notes TEXT,
        created_at TIMESTAMPTZ NOT NULL DEFAULT now(), updated_at TIMESTAMPTZ
    );
    CREATE TABLE goa.work_orders (
        id SERIAL PRIMARY KEY,
        aircraft_id INT NOT NULL REFERENCES goa.aircraft(id) ON DELETE CASCADE,
        wo_type VARCHAR(20) NOT NULL DEFAULT 'corrective' CHECK (wo_type IN ('corrective','inspection','preventive','ad_sb','modification','other')),
        title VARCHAR(160) NOT NULL, description TEXT,
        priority VARCHAR(10) NOT NULL DEFAULT 'normal' CHECK (priority IN ('low','normal','high','critical')),
        status VARCHAR(20) NOT NULL DEFAULT 'open' CHECK (status IN ('draft','open','in_progress','awaiting_parts','completed','cancelled')),
        mechanic_id INT REFERENCES goa.mechanics(id) ON DELETE SET NULL,
        due_date DATE, scheduled_start DATE, scheduled_end DATE, est_hours NUMERIC(6,1),
        maintenance_hold BOOLEAN NOT NULL DEFAULT false,
        squawk_id INT, inspection_id INT, ad_id INT REFERENCES goa.ads(id) ON DELETE SET NULL,
        hobbs_at NUMERIC(10,1), tach_at NUMERIC(10,1),
        work_performed TEXT,
        signed_name VARCHAR(120), signed_cert VARCHAR(60), signed_at TIMESTAMPTZ, signed_by_name VARCHAR(120),
        logbook_entry_id INT REFERENCES goa.logbook_entries(id) ON DELETE SET NULL,
        created_by_name VARCHAR(120),
        created_at TIMESTAMPTZ NOT NULL DEFAULT now(), updated_at TIMESTAMPTZ NOT NULL DEFAULT now(), completed_at TIMESTAMPTZ
    );
    CREATE TABLE goa.wo_parts (
        id SERIAL PRIMARY KEY,
        work_order_id INT NOT NULL REFERENCES goa.work_orders(id) ON DELETE CASCADE,
        qr_item_id INT, part_number VARCHAR(80), description VARCHAR(200) NOT NULL,
        qty NUMERIC(8,2) NOT NULL DEFAULT 1, unit_cost NUMERIC(10,2),
        status VARCHAR(20) NOT NULL DEFAULT 'needed' CHECK (status IN ('needed','ordered','in_stock','installed','not_required')),
        created_at TIMESTAMPTZ NOT NULL DEFAULT now()
    );
    CREATE TABLE goa.wo_labor (
        id SERIAL PRIMARY KEY,
        work_order_id INT NOT NULL REFERENCES goa.work_orders(id) ON DELETE CASCADE,
        mechanic_id INT REFERENCES goa.mechanics(id) ON DELETE SET NULL,
        work_date DATE NOT NULL DEFAULT CURRENT_DATE, hours NUMERIC(6,2) NOT NULL, notes VARCHAR(255),
        created_at TIMESTAMPTZ NOT NULL DEFAULT now()
    );
    CREATE TABLE goa.squawks (
        id SERIAL PRIMARY KEY,
        aircraft_id INT NOT NULL REFERENCES goa.aircraft(id) ON DELETE CASCADE,
        squawk_date DATE NOT NULL DEFAULT CURRENT_DATE,
        title VARCHAR(255) NOT NULL DEFAULT '',
        status VARCHAR(30) NOT NULL DEFAULT 'open' CHECK (status IN ('open','in_progress','deferred','closed')),
        priority VARCHAR(30) NOT NULL DEFAULT 'normal' CHECK (priority IN ('low','normal','high','critical')),
        system VARCHAR(80), description TEXT, initial_action TEXT, resolution TEXT, closed_date DATE,
        hobbs_at NUMERIC(10,1),
        source VARCHAR(20), reporter_name VARCHAR(120), reported_via VARCHAR(20) NOT NULL DEFAULT 'goa',
        skyforge_user_id INT,
        work_order_id INT REFERENCES goa.work_orders(id) ON DELETE SET NULL,
        created_at TIMESTAMPTZ NOT NULL DEFAULT now(), updated_at TIMESTAMPTZ
    );
    CREATE TABLE goa.inspections (
        id SERIAL PRIMARY KEY,
        aircraft_id INT NOT NULL REFERENCES goa.aircraft(id) ON DELETE CASCADE,
        name VARCHAR(120) NOT NULL, reg_ref VARCHAR(60),
        interval_hours NUMERIC(8,1), interval_months INT,
        time_basis VARCHAR(8) NOT NULL DEFAULT 'hobbs' CHECK (time_basis IN ('hobbs','tach')),
        last_done_date DATE, last_done_hours NUMERIC(10,1), next_due_date DATE, next_due_hours NUMERIC(10,1),
        warn_days INT NOT NULL DEFAULT 30, warn_hours NUMERIC(6,1) NOT NULL DEFAULT 10,
        last_mechanic_name VARCHAR(120), last_mechanic_cert VARCHAR(60),
        last_logbook_entry_id INT REFERENCES goa.logbook_entries(id) ON DELETE SET NULL,
        notes TEXT, active BOOLEAN NOT NULL DEFAULT true,
        created_at TIMESTAMPTZ NOT NULL DEFAULT now(), updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
    );
    ALTER TABLE goa.work_orders ADD FOREIGN KEY (squawk_id) REFERENCES goa.squawks(id) ON DELETE SET NULL;
    ALTER TABLE goa.work_orders ADD FOREIGN KEY (inspection_id) REFERENCES goa.inspections(id) ON DELETE SET NULL;
    ALTER TABLE goa.logbook_entries ADD FOREIGN KEY (work_order_id) REFERENCES goa.work_orders(id) ON DELETE SET NULL;
    CREATE TABLE goa.groundings (
        id SERIAL PRIMARY KEY,
        aircraft_id INT NOT NULL REFERENCES goa.aircraft(id) ON DELETE CASCADE,
        reason VARCHAR(200) NOT NULL, details TEXT,
        squawk_id INT REFERENCES goa.squawks(id) ON DELETE SET NULL,
        work_order_id INT REFERENCES goa.work_orders(id) ON DELETE SET NULL,
        prev_status VARCHAR(20),
        grounded_at TIMESTAMPTZ NOT NULL DEFAULT now(), grounded_by_name VARCHAR(120), grounded_via VARCHAR(20) NOT NULL DEFAULT 'goa',
        rts_at TIMESTAMPTZ, rts_by_name VARCHAR(120),
        mechanic_id INT REFERENCES goa.mechanics(id) ON DELETE SET NULL, rts_name VARCHAR(120), rts_cert VARCHAR(60), rts_notes TEXT,
        logbook_entry_id INT REFERENCES goa.logbook_entries(id) ON DELETE SET NULL
    );
    CREATE TABLE goa.components (
        id SERIAL PRIMARY KEY,
        aircraft_id INT REFERENCES goa.aircraft(id) ON DELETE SET NULL,
        kind VARCHAR(12) NOT NULL DEFAULT 'component' CHECK (kind IN ('engine','prop','component')),
        position VARCHAR(30), name VARCHAR(120) NOT NULL, make VARCHAR(80), model VARCHAR(80),
        part_number VARCHAR(60), serial_number VARCHAR(60),
        life_limited BOOLEAN NOT NULL DEFAULT false, tbo_hours NUMERIC(8,1), limit_hours NUMERIC(8,1), limit_cycles INT, limit_months INT,
        time_basis VARCHAR(8) NOT NULL DEFAULT 'hobbs' CHECK (time_basis IN ('hobbs','tach')),
        installed_date DATE, baseline_date DATE, baseline_aircraft_hours NUMERIC(10,1),
        baseline_tsn NUMERIC(10,1), baseline_tso NUMERIC(10,1), baseline_cycles INT, last_overhaul_date DATE,
        status VARCHAR(12) NOT NULL DEFAULT 'in_service' CHECK (status IN ('in_service','removed','overhaul','scrapped')),
        maintenance_hold BOOLEAN NOT NULL DEFAULT false, notes TEXT,
        created_at TIMESTAMPTZ NOT NULL DEFAULT now(), updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
    );
    CREATE TABLE goa.component_events (
        id SERIAL PRIMARY KEY,
        component_id INT NOT NULL REFERENCES goa.components(id) ON DELETE CASCADE,
        aircraft_id INT REFERENCES goa.aircraft(id) ON DELETE SET NULL,
        event VARCHAR(16) NOT NULL CHECK (event IN ('installed','removed','overhauled','inspected','added','note')),
        event_date DATE NOT NULL, aircraft_hours NUMERIC(10,1), tsn NUMERIC(10,1), tso NUMERIC(10,1), cycles INT,
        performed_by VARCHAR(160), work_order_id INT REFERENCES goa.work_orders(id) ON DELETE SET NULL,
        logbook_entry_id INT REFERENCES goa.logbook_entries(id) ON DELETE SET NULL, notes TEXT,
        created_by_name VARCHAR(120), created_at TIMESTAMPTZ NOT NULL DEFAULT now()
    );
    CREATE TABLE goa.documents (
        id SERIAL PRIMARY KEY,
        aircraft_id INT NOT NULL REFERENCES goa.aircraft(id) ON DELETE CASCADE,
        category VARCHAR(30) NOT NULL CHECK (category IN ('registration','airworthiness','insurance','operating','weight_balance','maintenance','inspection','other')),
        title VARCHAR(160) NOT NULL, description VARCHAR(255),
        file_path VARCHAR(500), file_name VARCHAR(200), size_bytes INT,
        issued_on DATE, expires_on DATE, uploaded_by_name VARCHAR(120),
        created_at TIMESTAMPTZ NOT NULL DEFAULT now()
    );
    CREATE TABLE goa.audit (
        id BIGSERIAL PRIMARY KEY,
        aircraft_id INT, tail_number VARCHAR(20),
        entity_type VARCHAR(20) NOT NULL, entity_id INT, action VARCHAR(60) NOT NULL, details VARCHAR(500),
        user_name VARCHAR(120), via VARCHAR(20) NOT NULL DEFAULT 'goa',
        created_at TIMESTAMPTZ NOT NULL DEFAULT now()
    );
    CREATE FUNCTION goa.audit_append_only() RETURNS trigger LANGUAGE plpgsql AS $$
    BEGIN RAISE EXCEPTION 'The aircraft history is append-only'; END $$;
    CREATE TRIGGER audit_append_only BEFORE UPDATE OR DELETE ON goa.audit FOR EACH ROW EXECUTE FUNCTION goa.audit_append_only();
    """)
    for code, desc in PERMS:
        op.execute(f"""
        INSERT INTO mfg_permissions (id, code, description)
        SELECT COALESCE((SELECT MAX(id) FROM mfg_permissions), 0) + 1, '{code}', '{desc}'
        WHERE NOT EXISTS (SELECT 1 FROM mfg_permissions WHERE code = '{code}')""")
    for code, name, perms in ROLES:
        plist = ",".join(f"'{p}'" for p in perms)
        op.execute(f"""
        INSERT INTO mfg_roles (code, name) SELECT '{code}', '{name}'
        WHERE NOT EXISTS (SELECT 1 FROM mfg_roles WHERE code = '{code}');
        INSERT INTO mfg_role_permissions (role_id, permission_id)
        SELECT r.id, p.id FROM mfg_roles r JOIN mfg_permissions p ON p.code IN ({plist})
        WHERE r.code = '{code}' ON CONFLICT DO NOTHING""")


def downgrade() -> None:
    for code, _, _ in ROLES:
        op.execute(f"DELETE FROM mfg_user_roles WHERE role_id IN (SELECT id FROM mfg_roles WHERE code = '{code}')")
        op.execute(f"DELETE FROM mfg_role_permissions WHERE role_id IN (SELECT id FROM mfg_roles WHERE code = '{code}')")
        op.execute(f"DELETE FROM mfg_roles WHERE code = '{code}'")
    for code, _ in PERMS:
        op.execute(f"DELETE FROM mfg_role_permissions WHERE permission_id IN (SELECT id FROM mfg_permissions WHERE code = '{code}')")
        op.execute(f"DELETE FROM mfg_permissions WHERE code = '{code}'")
    op.execute("DROP SCHEMA IF EXISTS goa CASCADE")
