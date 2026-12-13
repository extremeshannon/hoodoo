-- SkyForge's login into the loft schema (postgres_fdw from SkyForge's database).
-- usage: psql -U hoodoo -d hoodoo -v ON_ERROR_STOP=1 -v pw=<password> -f hoodoo_link.sql
-- SkyForge sees only dropzone rigs and rigs of SkyForge members, and their records and logbook. It can add pack jobs
-- and inspections, and update the dropzone's own rig fields (jump/pack counts, holds, photos, scan code).
-- Hoodoo Forge itself connects as the table owner, which row security does not apply to.
BEGIN;
CREATE ROLE skyforge_link LOGIN PASSWORD :'pw' NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT CONNECTION LIMIT 20;
REVOKE ALL ON SCHEMA public FROM skyforge_link;
GRANT CONNECT ON DATABASE hoodoo TO skyforge_link;
GRANT USAGE ON SCHEMA loft TO skyforge_link;
GRANT SELECT ON loft.rigs, loft.records, loft.rig_logbook, loft.riggers, loft.aad_manufacturers, loft.aad_models,
  loft.canopy_manufacturers, loft.canopy_models, loft.canopy_sizes, loft.canopy_model_line_types, loft.harness_manufacturers,
  loft.harness_models, loft.line_types, loft.line_set_data, loft.line_set_constants, loft.line_set_cut_rows,
  loft.line_set_trim_rows, loft.line_set_general_constants TO skyforge_link;
GRANT INSERT ON loft.records TO skyforge_link;
GRANT UPDATE (pack_jobs_since_inspection, jumps_since_inspection, last_inspection_at, out_of_service, out_of_service_reason,
  out_of_service_at, out_of_service_by_user_id, container_photo_path, main_photo_path, scan_code, gear_type, updated_at) ON loft.rigs TO skyforge_link;
-- gear_type added 2026-12-13: SkyForge admins set what a DZ rig is used for (decides the 25-jump check).

DO $$
DECLARE seq text := pg_get_serial_sequence('loft.records', 'id');
BEGIN
  EXECUTE format('CREATE VIEW loft.sf_next_record_id AS SELECT nextval(%L::regclass)::integer AS id', seq);
  EXECUTE format('GRANT USAGE ON SEQUENCE %s TO skyforge_link', seq);
END $$;
GRANT SELECT ON loft.sf_next_record_id TO skyforge_link;

ALTER TABLE loft.rigs ENABLE ROW LEVEL SECURITY;
CREATE POLICY skyforge_read ON loft.rigs FOR SELECT TO skyforge_link USING (COALESCE(is_dz_rig, false) OR customer_id IS NOT NULL);
CREATE POLICY skyforge_update ON loft.rigs FOR UPDATE TO skyforge_link
  USING (COALESCE(is_dz_rig, false) OR customer_id IS NOT NULL) WITH CHECK (COALESCE(is_dz_rig, false) OR customer_id IS NOT NULL);

ALTER TABLE loft.records ENABLE ROW LEVEL SECURITY;
CREATE POLICY skyforge_read ON loft.records FOR SELECT TO skyforge_link
  USING (customer_id IS NOT NULL OR rig_id IN (SELECT id FROM loft.rigs));
CREATE POLICY skyforge_insert ON loft.records FOR INSERT TO skyforge_link
  WITH CHECK (record_type IN ('pack_job', 'inspection') AND rig_id IN (SELECT id FROM loft.rigs));

ALTER TABLE loft.rig_logbook ENABLE ROW LEVEL SECURITY;
CREATE POLICY skyforge_read ON loft.rig_logbook FOR SELECT TO skyforge_link USING (rig_id IN (SELECT id FROM loft.rigs));
COMMENT ON ROLE skyforge_link IS 'SkyForge live link (postgres_fdw). Row security limits it to dropzone and member rigs.';
COMMIT;
