-- SkyForge's login into Get Out Aviation (postgres_fdw from SkyForge's database). Run after migration c3e5a7b9d1f2.
-- usage: psql -U hoodoo -d hoodoo -v ON_ERROR_STOP=1 -v pw=<password> -f goa_link_role.sql
-- SkyForge sees only the goa_link views: jump-plane aircraft basics and their squawks. It can add squawks
-- (optionally grounding the plane) and update hobbs/tach. It cannot read or change logbooks, ADs, work orders or files.
BEGIN;
CREATE ROLE skyforge_goa LOGIN PASSWORD :'pw' NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT CONNECTION LIMIT 10;
REVOKE ALL ON SCHEMA public FROM skyforge_goa;
GRANT CONNECT ON DATABASE hoodoo TO skyforge_goa;
GRANT USAGE ON SCHEMA goa_link TO skyforge_goa;
GRANT SELECT ON goa_link.aircraft, goa_link.squawks, goa_link.hours TO skyforge_goa;
GRANT INSERT ON goa_link.reports TO skyforge_goa;
GRANT UPDATE (current_hobbs, current_tach, hobbs_as_of_date, tach_as_of_date) ON goa_link.hours TO skyforge_goa;
COMMENT ON ROLE skyforge_goa IS 'SkyForge live link to Get Out Aviation (postgres_fdw). Only the goa_link views.';
COMMIT;
