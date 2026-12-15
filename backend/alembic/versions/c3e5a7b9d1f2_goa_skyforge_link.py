"""GOA: views SkyForge reads and writes through (postgres_fdw), limited to jump planes.

goa_link.aircraft   read   basics of jump-plane aircraft (tail, year, make, model, serial, hours, status, grounding, photo flag)
goa_link.squawks    read   squawks of jump-plane aircraft
goa_link.reports    insert a squawk from SkyForge, optionally grounding the plane (INSTEAD OF trigger)
goa_link.hours      update hobbs/tach from SkyForge flight logging

The login role and its grants are in tools/goa-link/goa_link_role.sql (it needs a password).

Revision ID: c3e5a7b9d1f2
Revises: a0c7f1e2d3b4
"""
from alembic import op

revision = "c3e5a7b9d1f2"
down_revision = "a0c7f1e2d3b4"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
    CREATE SCHEMA goa_link;
    COMMENT ON SCHEMA goa_link IS 'What SkyForge sees of Get Out Aviation: jump-plane aircraft only.';

    CREATE VIEW goa_link.aircraft AS
      SELECT a.id, a.skyforge_aircraft_id, a.tail_number, a.year, a.make, a.model, a.serial_number, a.status,
             a.current_hobbs, a.current_tach, a.hobbs_as_of_date, a.tach_as_of_date, a.display_order,
             g.id IS NOT NULL AS grounded, g.reason AS grounded_reason, g.grounded_at, g.grounded_by_name,
             (sp.photo_path IS NOT NULL AND sp.photo_path <> '') AS has_photo,
             (SELECT count(*) FROM goa.squawks q WHERE q.aircraft_id = a.id AND q.status <> 'closed')::int AS open_squawks,
             a.updated_at
        FROM goa.aircraft a
        LEFT JOIN goa.aircraft_specs sp ON sp.aircraft_id = a.id
        LEFT JOIN LATERAL (SELECT * FROM goa.groundings gg WHERE gg.aircraft_id = a.id AND gg.rts_at IS NULL
                           ORDER BY gg.grounded_at DESC LIMIT 1) g ON true
       WHERE a.jump_plane;

    CREATE VIEW goa_link.squawks AS
      SELECT q.id, q.aircraft_id, q.squawk_date, q.title, q.status, q.priority, q.system, q.description, q.initial_action,
             q.resolution, q.closed_date, q.hobbs_at, q.source, q.reporter_name, q.reported_via, q.skyforge_user_id,
             q.created_at, q.updated_at
        FROM goa.squawks q
       WHERE q.aircraft_id IN (SELECT id FROM goa.aircraft WHERE jump_plane);

    -- Insert-only: one row = one squawk from SkyForge; ground = true also grounds the plane.
    CREATE VIEW goa_link.reports AS
      SELECT q.aircraft_id, q.squawk_date, q.title, q.priority, q.system, q.description, q.initial_action, q.hobbs_at,
             q.source, q.reporter_name, q.skyforge_user_id, false AS ground, ''::varchar(200) AS ground_reason
        FROM goa.squawks q WHERE false;

    CREATE FUNCTION goa_link.report_insert() RETURNS trigger LANGUAGE plpgsql SECURITY DEFINER
      SET search_path = pg_catalog, goa AS $$
    DECLARE sq int; gid int; ac record; who text := left(coalesce(NULLIF(NEW.reporter_name, ''), 'SkyForge'), 120);
    BEGIN
      SELECT id, tail_number, status INTO ac FROM goa.aircraft WHERE id = NEW.aircraft_id AND jump_plane;
      IF ac.id IS NULL THEN RAISE EXCEPTION 'That aircraft is not shown in SkyForge'; END IF;
      IF coalesce(trim(NEW.title), '') = '' THEN RAISE EXCEPTION 'Give the squawk a title'; END IF;
      INSERT INTO goa.squawks (aircraft_id, squawk_date, title, priority, system, description, initial_action, hobbs_at,
                               source, reporter_name, reported_via, skyforge_user_id, status)
      VALUES (ac.id, coalesce(NEW.squawk_date, CURRENT_DATE), left(trim(NEW.title), 255),
              CASE WHEN NEW.priority IN ('low', 'normal', 'high', 'critical') THEN NEW.priority ELSE 'normal' END,
              NULLIF(left(NEW.system, 80), ''), NULLIF(NEW.description, ''), NULLIF(NEW.initial_action, ''), NEW.hobbs_at,
              coalesce(NULLIF(left(NEW.source, 20), ''), 'pilot'), who, 'skyforge', NEW.skyforge_user_id, 'open')
      RETURNING id INTO sq;
      INSERT INTO goa.audit (aircraft_id, tail_number, entity_type, entity_id, action, details, user_name, via)
      VALUES (ac.id, ac.tail_number, 'squawk', sq, 'squawk added', left(trim(NEW.title), 500), who, 'skyforge');
      IF coalesce(NEW.ground, false) AND NOT EXISTS (SELECT 1 FROM goa.groundings WHERE aircraft_id = ac.id AND rts_at IS NULL) THEN
        INSERT INTO goa.groundings (aircraft_id, reason, details, squawk_id, prev_status, grounded_by_name, grounded_via)
        VALUES (ac.id, left(coalesce(NULLIF(trim(NEW.ground_reason), ''), trim(NEW.title)), 200), NULLIF(NEW.description, ''), sq,
                CASE WHEN ac.status = 'maintenance' THEN 'active' ELSE ac.status END, who, 'skyforge')
        RETURNING id INTO gid;
        UPDATE goa.aircraft SET status = 'maintenance', updated_at = now() WHERE id = ac.id;
        INSERT INTO goa.audit (aircraft_id, tail_number, entity_type, entity_id, action, details, user_name, via)
        VALUES (ac.id, ac.tail_number, 'grounding', gid, 'grounded', left(coalesce(NULLIF(trim(NEW.ground_reason), ''), trim(NEW.title)), 500), who, 'skyforge');
      END IF;
      RETURN NEW;
    END $$;
    CREATE TRIGGER report_insert INSTEAD OF INSERT ON goa_link.reports FOR EACH ROW EXECUTE FUNCTION goa_link.report_insert();

    -- Hours from SkyForge flight logging. A simple view, so an UPDATE through it reaches goa.aircraft (jump planes only).
    CREATE VIEW goa_link.hours AS
      SELECT id, skyforge_aircraft_id, current_hobbs, current_tach, hobbs_as_of_date, tach_as_of_date
        FROM goa.aircraft WHERE jump_plane
      WITH CASCADED CHECK OPTION;
    """)


def downgrade() -> None:
    op.execute("DROP SCHEMA goa_link CASCADE")
