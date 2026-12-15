#!/bin/sh
# One-time copy of the Get Out Aviation aircraft (N4794F, N18067, N1372V) from SkyForge into Hoodoo's goa schema.
# Read-only against SkyForge: its rows and files stay where they are (archive / undo).
#   usage: copy_from_skyforge.sh <hoodoo db container> <host dir that the app sees as /var/lib/hoodoo/mfg>
#   e.g.   copy_from_skyforge.sh hoodoo_db /home/ubuntu/hoodoo-mfg-store
set -eu
HDB="$1"; STORE="$2"
TAILS="'N4794F','N18067','N1372V'"
SF_UPLOADS=/home/ubuntu/projects/skyforge/platform-py/uploads
W=$(mktemp -d /home/ubuntu/goa-copy.XXXX)
sf() { docker exec -i platform_py_db psql -U platform -d platform -v ON_ERROR_STOP=1 -At "$@"; }
hd() { docker exec -i "$HDB" psql -U hoodoo -d hoodoo -v ON_ERROR_STOP=1 -At "$@"; }

[ "$(hd -c 'SELECT COUNT(*) FROM goa.aircraft')" = 0 ] || { echo "goa.aircraft is not empty; stopping"; exit 1; }
IDS=$(sf -c "SELECT string_agg(id::text, ',') FROM platform_aircraft WHERE tail_number IN ($TAILS)")
echo "SkyForge aircraft ids: $IDS"
# Tables this copy does not carry must still be empty for these aircraft (they were on 2026-12-15).
for t in platform_maint_work_orders platform_maint_inspections platform_maint_components platform_maint_groundings platform_aircraft_documents platform_maint_attachments; do
  n=$(sf -c "SELECT COUNT(*) FROM $t WHERE aircraft_id IN ($IDS)")
  [ "$n" = 0 ] || { echo "$t has $n rows for these aircraft; extend the copy first"; exit 1; }
done

ex() { sf -c "COPY ($1) TO STDOUT WITH (FORMAT csv)" > "$W/$2.csv"; echo "$2: $(wc -l < "$W/$2.csv") rows"; }
ENG="engine_make, engine_model, engine_serial, engine_tt, engine_tsmoh, prop_make, prop_model, prop_serial, prop_tt, prop_tso, is_multi_engine,
  left_engine_make, left_engine_model, left_engine_serial, left_engine_tt, left_engine_tsmoh, right_engine_make, right_engine_model, right_engine_serial, right_engine_tt, right_engine_tsmoh,
  left_prop_make, left_prop_model, left_prop_serial, left_prop_tt, left_prop_tso, right_prop_make, right_prop_model, right_prop_serial, right_prop_tt, right_prop_tso, has_floats"
ex "SELECT id, tail_number, make, model, year, serial_number, status, current_hobbs, current_tach, hobbs_as_of_date, tach_as_of_date, notes, $ENG,
    is_jumpable, id, display_order, created_at, COALESCE(updated_at, created_at) FROM platform_aircraft WHERE id IN ($IDS) ORDER BY id" aircraft
SPEC="home_airport, category, primary_use, jump_door, mtow_lbs, empty_weight_lbs, empty_arm_in, fuel_type, fuel_capacity_gal, usable_fuel_gal, fuel_arm_in,
  fuel_burn_gph, engine_hp, tbo_hours, cruise_ktas, climb_fpm, service_ceiling_ft, range_nm, wingspan, length, height, cg_envelope, notes"
ex "SELECT s.aircraft_id, CASE WHEN s.photo_path IS NULL THEN NULL ELSE 'aircraft/' || a.tail_number || '/photos/' || regexp_replace(s.photo_path, '^.*/', '') END,
    $(echo $SPEC | sed 's/\([a-z_][a-z_]*\)/s.\1/g'), s.updated_at FROM platform_aircraft_specs s JOIN platform_aircraft a ON a.id = s.aircraft_id WHERE s.aircraft_id IN ($IDS)" specs
ex "SELECT e.id, e.aircraft_id, e.book_type, e.entry_date, e.tach_time, e.hobbs_time, e.mechanic_name, e.mechanic_rating, e.description, e.entry_type,
    e.visible_to_pilots, e.amends_entry_id, NULLIF(TRIM(COALESCE(u.first_name,'') || ' ' || COALESCE(u.last_name,'')), ''), e.created_at, e.locked_at
    FROM platform_aircraft_logbook_entries e LEFT JOIN platform_users u ON u.id = e.created_by WHERE e.aircraft_id IN ($IDS) ORDER BY e.id" entries
ex "SELECT id, entry_id, aircraft_id, book_type, regexp_replace(file_rel_path, '^/?uploads/', ''), original_name, mime_type, file_size_bytes, seq_letter, created_at
    FROM platform_aircraft_logbook_files WHERE aircraft_id IN ($IDS) ORDER BY id" files
ex "SELECT id, aircraft_id, doc_type, category, ad_number, title, applicability, effective_date, notes, compliance, compliance_method, last_complied_date,
    last_complied_hobbs, last_complied_tach, complied_by, is_recurring <> 0, interval_hours, interval_months, interval_type, interval_value, next_due_date,
    next_due_hours, status_override, maintenance_hold, regexp_replace(signed_doc_path, '^/?uploads/', ''), last_logbook_entry_id, created_at, updated_at
    FROM platform_aircraft_ads WHERE aircraft_id IN ($IDS) ORDER BY id" ads
ex "SELECT id, aircraft_id, record_type, entry_date, title, description, stc_number, form337_number, approval_date, field_approval, created_at
    FROM platform_aircraft_stc_entries WHERE aircraft_id IN ($IDS) ORDER BY id" stc
ex "SELECT f.id, f.entry_id, regexp_replace(f.file_rel_path, '^/?uploads/', ''), f.original_filename, f.mime_type, f.file_size, f.sort_order, f.created_at
    FROM platform_aircraft_stc_files f JOIN platform_aircraft_stc_entries e ON e.id = f.entry_id WHERE e.aircraft_id IN ($IDS) ORDER BY f.id" stcfiles
ex "SELECT id, aircraft_id, title, status, due_date, completed_at, notes, created_at, updated_at FROM platform_aircraft_maintenance WHERE aircraft_id IN ($IDS) ORDER BY id" tasks
ex "SELECT q.id, q.aircraft_id, q.squawk_date, q.title, q.status, q.priority, q.system, q.description, q.initial_action, q.resolution, q.closed_date, q.hobbs_at,
    q.source, COALESCE(q.reporter_name, NULLIF(TRIM(COALESCE(u.first_name,'') || ' ' || COALESCE(u.last_name,'')), '')), 'skyforge', q.reported_by, q.created_at, q.updated_at
    FROM platform_aircraft_squawks q LEFT JOIN platform_users u ON u.id = q.reported_by WHERE q.aircraft_id IN ($IDS) ORDER BY q.id" squawks

# ---- files: copy the aircraft folders, then the photos; keep SkyForge's copies.
sudo mkdir -p "$STORE/goa/aircraft"
for t in N4794F N18067 N1372V; do
  [ -d "$SF_UPLOADS/aircraft/$t" ] && sudo cp -a "$SF_UPLOADS/aircraft/$t" "$STORE/goa/aircraft/"
done
[ -d "$SF_UPLOADS/aircraft/ads" ] && sudo cp -a "$SF_UPLOADS/aircraft/ads" "$STORE/goa/aircraft/"
sudo find "$STORE/goa" -name '*:Zone.Identifier' -delete
sf -c "SELECT a.tail_number || '|' || regexp_replace(s.photo_path, '^/', '') FROM platform_aircraft_specs s JOIN platform_aircraft a ON a.id = s.aircraft_id
       WHERE s.aircraft_id IN ($IDS) AND s.photo_path IS NOT NULL" | while IFS='|' read -r tail rel; do
  sudo mkdir -p "$STORE/goa/aircraft/$tail/photos"; sudo cp -a "/home/ubuntu/projects/skyforge/platform-py/$rel" "$STORE/goa/aircraft/$tail/photos/"
done

# ---- load, in one transaction
for f in aircraft specs entries files ads stc stcfiles tasks squawks; do docker cp "$W/$f.csv" "$HDB:/tmp/goa_$f.csv"; done
hd <<'SQL'
BEGIN;
\copy goa.aircraft (id, tail_number, make, model, year, serial_number, status, current_hobbs, current_tach, hobbs_as_of_date, tach_as_of_date, notes, engine_make, engine_model, engine_serial, engine_tt, engine_tsmoh, prop_make, prop_model, prop_serial, prop_tt, prop_tso, is_multi_engine, left_engine_make, left_engine_model, left_engine_serial, left_engine_tt, left_engine_tsmoh, right_engine_make, right_engine_model, right_engine_serial, right_engine_tt, right_engine_tsmoh, left_prop_make, left_prop_model, left_prop_serial, left_prop_tt, left_prop_tso, right_prop_make, right_prop_model, right_prop_serial, right_prop_tt, right_prop_tso, has_floats, jump_plane, skyforge_aircraft_id, display_order, created_at, updated_at) FROM '/tmp/goa_aircraft.csv' WITH (FORMAT csv)
\copy goa.aircraft_specs (aircraft_id, photo_path, home_airport, category, primary_use, jump_door, mtow_lbs, empty_weight_lbs, empty_arm_in, fuel_type, fuel_capacity_gal, usable_fuel_gal, fuel_arm_in, fuel_burn_gph, engine_hp, tbo_hours, cruise_ktas, climb_fpm, service_ceiling_ft, range_nm, wingspan, length, height, cg_envelope, notes, updated_at) FROM '/tmp/goa_specs.csv' WITH (FORMAT csv)
\copy goa.logbook_entries (id, aircraft_id, book_type, entry_date, tach_time, hobbs_time, mechanic_name, mechanic_rating, description, entry_type, visible_to_pilots, amends_entry_id, created_by_name, created_at, locked_at) FROM '/tmp/goa_entries.csv' WITH (FORMAT csv)
\copy goa.logbook_files (id, entry_id, aircraft_id, book_type, file_rel_path, original_name, mime_type, file_size_bytes, seq_letter, created_at) FROM '/tmp/goa_files.csv' WITH (FORMAT csv)
\copy goa.ads (id, aircraft_id, doc_type, category, ad_number, title, applicability, effective_date, notes, compliance, compliance_method, last_complied_date, last_complied_hobbs, last_complied_tach, complied_by, is_recurring, interval_hours, interval_months, interval_type, interval_value, next_due_date, next_due_hours, status_override, maintenance_hold, signed_doc_path, last_logbook_entry_id, created_at, updated_at) FROM '/tmp/goa_ads.csv' WITH (FORMAT csv)
\copy goa.stc_entries (id, aircraft_id, record_type, entry_date, title, description, stc_number, form337_number, approval_date, field_approval, created_at) FROM '/tmp/goa_stc.csv' WITH (FORMAT csv)
\copy goa.stc_files (id, entry_id, file_rel_path, original_filename, mime_type, file_size, sort_order, created_at) FROM '/tmp/goa_stcfiles.csv' WITH (FORMAT csv)
\copy goa.tasks (id, aircraft_id, title, status, due_date, completed_at, notes, created_at, updated_at) FROM '/tmp/goa_tasks.csv' WITH (FORMAT csv)
\copy goa.squawks (id, aircraft_id, squawk_date, title, status, priority, system, description, initial_action, resolution, closed_date, hobbs_at, source, reporter_name, reported_via, skyforge_user_id, created_at, updated_at) FROM '/tmp/goa_squawks.csv' WITH (FORMAT csv)
DO $$ DECLARE t text; BEGIN
  FOREACH t IN ARRAY ARRAY['aircraft','logbook_entries','logbook_files','ads','stc_entries','stc_files','tasks','squawks'] LOOP
    EXECUTE format('SELECT setval(pg_get_serial_sequence(%L, ''id''), GREATEST(COALESCE((SELECT MAX(id) FROM goa.%I), 0), 1))', 'goa.' || t, t);
  END LOOP; END $$;
-- historical entries were signed on paper; lock them like every GOA entry (corrections amend them)
UPDATE goa.logbook_entries SET locked_at = COALESCE(locked_at, created_at, now()), locked_by_name = 'copied from SkyForge' WHERE locked_at IS NULL;
INSERT INTO goa.audit (aircraft_id, tail_number, entity_type, entity_id, action, details, user_name, via)
  SELECT id, tail_number, 'aircraft', id, 'copied from SkyForge', 'aircraft records moved to Get Out Aviation', 'Claude (copy script)', 'skyforge' FROM goa.aircraft;
COMMIT;
SQL

# ---- checksums: every file the records point at must exist; record its sha256
MISSING=0
hd -c "SELECT 'L|' || id || '|' || file_rel_path FROM goa.logbook_files UNION ALL SELECT 'S|' || id || '|' || file_rel_path FROM goa.stc_files" > "$W/paths.txt"
: > "$W/sha.sql"
while IFS='|' read -r k id rel; do
  p="$STORE/goa/$rel"
  if sudo test -f "$p"; then
    h=$(sudo sha256sum "$p" | cut -d' ' -f1)
    o="$SF_UPLOADS/${rel}"
    ho=$(sudo sha256sum "$o" 2>/dev/null | cut -d' ' -f1 || true)
    [ "$h" = "$ho" ] || { echo "HASH MISMATCH $rel"; MISSING=$((MISSING+1)); }
    [ "$k" = L ] && echo "UPDATE goa.logbook_files SET sha256 = '$h' WHERE id = $id;" >> "$W/sha.sql"
    [ "$k" = S ] && echo "UPDATE goa.stc_files SET sha256 = '$h' WHERE id = $id;" >> "$W/sha.sql"
  else echo "MISSING $rel"; MISSING=$((MISSING+1)); fi
done < "$W/paths.txt"
hd -q < "$W/sha.sql"
echo "files checked: $(wc -l < "$W/paths.txt"), problems: $MISSING"
for t in aircraft aircraft_specs logbook_entries logbook_files ads stc_entries stc_files tasks squawks; do echo "goa.$t: $(hd -c "SELECT COUNT(*) FROM goa.$t")"; done
echo "work dir: $W"
