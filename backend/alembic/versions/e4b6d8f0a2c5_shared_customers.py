"""One customer list for the loft (HHIO) and Hoodoo.

loft.customers is the shared list: rigs, work orders, website logins and the SkyForge link already point at it.
Every loft customer gets one public.mfg_customers row (loft_customer_id), which holds what only Hoodoo sales needs
(type, payment terms, structured billing address) and is what quotes, orders, invoices and payments point at.
A trigger keeps the shared details (name, email, phone, address, active, login) the same on both, however the loft
row was made: staff page, intake form, website sign-up or app.

Revision ID: e4b6d8f0a2c5
Revises: d3a5c7e9f1b4
"""
from alembic import op

revision = "e4b6d8f0a2c5"
down_revision = "d3a5c7e9f1b4"
branch_labels = None
depends_on = None

FN = r"""
CREATE OR REPLACE FUNCTION loft.shared_customer_sync() RETURNS trigger LANGUAGE plpgsql
SECURITY DEFINER SET search_path TO 'public', 'pg_temp' AS $fn$
DECLARE
  mid uuid;
  ct public.mfg_customer_contacts%ROWTYPE;
  ad public.mfg_customer_addresses%ROWTYPE;
  signed boolean := NEW.portal_user_id IS NOT NULL AND NEW.portal_status = 'linked' AND NEW.is_active;
  old_name text := CASE WHEN TG_OP = 'UPDATE' THEN OLD.name ELSE NEW.name END;
BEGIN
  SELECT id INTO mid FROM mfg_customers WHERE loft_customer_id = NEW.id;
  IF mid IS NULL AND COALESCE(current_setting('app.mfg_customer', true), '') <> '' THEN
    -- Forge is adding this customer: join the two records instead of making a second Hoodoo one.
    UPDATE mfg_customers SET loft_customer_id = NEW.id
      WHERE id = current_setting('app.mfg_customer', true)::uuid AND loft_customer_id IS NULL RETURNING id INTO mid;
  END IF;
  IF mid IS NULL THEN
    INSERT INTO mfg_customers (kind, name, active, created_at, loft_customer_id)
      VALUES ('individual', NEW.name, NEW.is_active, NEW.created_at, NEW.id) RETURNING id INTO mid;
  ELSE
    UPDATE mfg_customers SET name = NEW.name, active = NEW.is_active
      WHERE id = mid AND (name, active) IS DISTINCT FROM (NEW.name::varchar, NEW.is_active);
  END IF;

  SELECT * INTO ct FROM mfg_customer_contacts WHERE customer_id = mid ORDER BY can_access_portal DESC, id LIMIT 1;
  IF ct.id IS NULL THEN
    IF COALESCE(NEW.email, NEW.phone) IS NOT NULL THEN
      INSERT INTO mfg_customer_contacts (id, customer_id, name, email, phone, user_id, can_access_portal)
        VALUES (gen_random_uuid(), mid, NEW.name, lower(NEW.email), NEW.phone, NEW.portal_user_id, signed);
    END IF;
  ELSE
    UPDATE mfg_customer_contacts SET email = lower(NEW.email), phone = NEW.phone, user_id = NEW.portal_user_id,
        can_access_portal = signed, name = CASE WHEN name = old_name THEN NEW.name ELSE name END
      WHERE id = ct.id;
  END IF;

  IF TG_OP = 'INSERT' OR NEW.address IS DISTINCT FROM OLD.address THEN
    SELECT * INTO ad FROM mfg_customer_addresses WHERE customer_id = mid ORDER BY (kind = 'billing') DESC, id LIMIT 1;
    IF COALESCE(btrim(NEW.address), '') <> '' THEN
      IF ad.id IS NULL THEN
        INSERT INTO mfg_customer_addresses (id, customer_id, kind, lines) VALUES (gen_random_uuid(), mid, 'billing', NEW.address);
      ELSIF loft.shared_address(ad.lines, ad.region, ad.postal_code, ad.country) IS DISTINCT FROM NEW.address THEN
        UPDATE mfg_customer_addresses SET lines = NEW.address, region = NULL, postal_code = NULL, country = NULL WHERE id = ad.id;
      END IF;
    END IF;
  END IF;
  RETURN NULL;
END $fn$
"""

ADDR = """
CREATE OR REPLACE FUNCTION loft.shared_address(lines text, region text, postal text, country text) RETURNS text
LANGUAGE sql IMMUTABLE AS $fn$
  SELECT NULLIF(concat_ws(E'\\n', NULLIF(concat_ws(', ', NULLIF(lines, ''), NULLIF(concat_ws(' ', NULLIF(region, ''), NULLIF(postal, '')), '')), ''),
                          NULLIF(country, '')), '')
$fn$
"""


def upgrade() -> None:
    op.execute("""ALTER TABLE public.mfg_customers ADD COLUMN loft_customer_id integer
                  CONSTRAINT uq_mfg_customer_loft UNIQUE
                  CONSTRAINT mfg_customers_loft_customer_id_fkey REFERENCES loft.customers(id) ON DELETE SET NULL""")
    op.execute(ADDR)
    op.execute(FN)
    op.execute("""CREATE TRIGGER shared_customer_sync AFTER INSERT OR UPDATE OF name, email, phone, address, is_active, portal_user_id, portal_status
                  ON loft.customers FOR EACH ROW EXECUTE FUNCTION loft.shared_customer_sync()""")
    # 1. Hoodoo customers the loft does not have yet (checked 2027-01-01: no name or email is on both lists).
    op.execute("""
    DO $do$
    DECLARE m record; lid integer;
    BEGIN
      FOR m IN SELECT c.*, ct.email, ct.phone, loft.shared_address(ad.lines, ad.region, ad.postal_code, ad.country) AS addr
               FROM public.mfg_customers c
               LEFT JOIN LATERAL (SELECT * FROM public.mfg_customer_contacts x WHERE x.customer_id = c.id ORDER BY can_access_portal DESC, id LIMIT 1) ct ON true
               LEFT JOIN LATERAL (SELECT * FROM public.mfg_customer_addresses x WHERE x.customer_id = c.id ORDER BY (kind = 'billing') DESC, id LIMIT 1) ad ON true
               WHERE c.loft_customer_id IS NULL ORDER BY c.created_at LOOP
        PERFORM set_config('app.mfg_customer', m.id::text, true);
        SELECT l.id INTO lid FROM loft.customers l WHERE m.email IS NOT NULL AND lower(l.email) = lower(m.email)
          AND NOT EXISTS (SELECT 1 FROM public.mfg_customers z WHERE z.loft_customer_id = l.id) ORDER BY l.id LIMIT 1;
        IF lid IS NOT NULL THEN
          UPDATE public.mfg_customers SET loft_customer_id = lid WHERE id = m.id;
          UPDATE loft.customers SET name = name WHERE id = lid;  -- fires the trigger: same name, contact and login on both
        ELSE
          INSERT INTO loft.customers (name, email, phone, address, is_active, created_at)
            VALUES (left(m.name, 160), m.email, m.phone, m.addr, m.active, m.created_at);
        END IF;
        PERFORM set_config('app.mfg_customer', '', true);
      END LOOP;
    END $do$""")
    # 2. Every loft customer gets its Hoodoo side (touching the name fires the trigger; nothing else changes).
    op.execute("""UPDATE loft.customers l SET name = name
                  WHERE NOT EXISTS (SELECT 1 FROM public.mfg_customers m WHERE m.loft_customer_id = l.id)""")


def downgrade() -> None:
    op.execute("DROP TRIGGER IF EXISTS shared_customer_sync ON loft.customers")
    op.execute("DROP FUNCTION IF EXISTS loft.shared_customer_sync()")
    op.execute("DROP FUNCTION IF EXISTS loft.shared_address(text, text, text, text)")
    op.execute("ALTER TABLE public.mfg_customers DROP COLUMN IF EXISTS loft_customer_id")
