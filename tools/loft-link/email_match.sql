-- Link loft customers to SkyForge accounts by email (Shannon's Gear Room rule).
-- usage: psql -U <owner> -d hoodoo -v ON_ERROR_STOP=1 -f email_match.sql   (safe to run again)
--
-- SkyForge Gear Room shows dropzone rigs plus rigs whose owner has a SkyForge account. A rig counts as a
-- member rig when loft.rigs.customer_id holds the owner's SkyForge user id. Until now that id was only set
-- by hand or by the one-time import, so a loft customer who also jumps at the DZ stayed invisible.
--
-- From here on:
--   * SkyForge keeps loft.skyforge_people current (one row per SkyForge account with an email), through
--     its skyforge_link login.
--   * A loft customer whose email matches exactly one SkyForge account gets that account's id
--     (loft.customers.skyforge_user_id), and so do the rigs they own (loft.rigs.customer_id).
--   * Only blanks are filled: a link someone set by hand is never replaced. DZ rigs are never touched.
BEGIN;

GRANT SELECT, INSERT, UPDATE, DELETE ON loft.skyforge_people TO skyforge_link;
CREATE INDEX IF NOT EXISTS skyforge_people_email_lower ON loft.skyforge_people (lower(email));
CREATE INDEX IF NOT EXISTS customers_email_lower ON loft.customers (lower(email));

-- SkyForge account id for an email, only when exactly one account has it.
CREATE OR REPLACE FUNCTION loft.sf_user_for_email(e text) RETURNS integer
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = loft, pg_temp AS $$
  SELECT CASE WHEN COUNT(*) = 1 THEN MIN(skyforge_user_id) END
  FROM loft.skyforge_people
  WHERE NULLIF(TRIM(e), '') IS NOT NULL AND lower(TRIM(email)) = lower(TRIM(e))
$$;

-- Rigs follow their owner: a member owner's id goes on their non-DZ rigs that have none.
CREATE OR REPLACE FUNCTION loft.sf_link_owner_rigs(cust integer, sf integer) RETURNS void
LANGUAGE sql VOLATILE SECURITY DEFINER SET search_path = loft, pg_temp AS $$
  UPDATE loft.rigs SET customer_id = sf
  WHERE owner_id = cust AND sf IS NOT NULL AND customer_id IS NULL AND NOT COALESCE(is_dz_rig, false)
$$;

-- loft.customers: fill skyforge_user_id from the email, then pass it to their rigs.
CREATE OR REPLACE FUNCTION loft.sf_customers_before() RETURNS trigger
LANGUAGE plpgsql SECURITY DEFINER SET search_path = loft, pg_temp AS $$
BEGIN
  IF NEW.skyforge_user_id IS NULL THEN
    NEW.skyforge_user_id := loft.sf_user_for_email(NEW.email);
  END IF;
  RETURN NEW;
END $$;

CREATE OR REPLACE FUNCTION loft.sf_customers_after() RETURNS trigger
LANGUAGE plpgsql SECURITY DEFINER SET search_path = loft, pg_temp AS $$
BEGIN
  IF NEW.skyforge_user_id IS NOT NULL THEN
    PERFORM loft.sf_link_owner_rigs(NEW.id, NEW.skyforge_user_id);
  END IF;
  RETURN NULL;
END $$;

DROP TRIGGER IF EXISTS sf_email_link_before ON loft.customers;
CREATE TRIGGER sf_email_link_before BEFORE INSERT OR UPDATE OF email, skyforge_user_id ON loft.customers
  FOR EACH ROW EXECUTE FUNCTION loft.sf_customers_before();
DROP TRIGGER IF EXISTS sf_email_link_after ON loft.customers;
CREATE TRIGGER sf_email_link_after AFTER INSERT OR UPDATE OF email, skyforge_user_id ON loft.customers
  FOR EACH ROW EXECUTE FUNCTION loft.sf_customers_after();

-- loft.rigs: a rig saved with a member owner and no SkyForge id gets the owner's.
CREATE OR REPLACE FUNCTION loft.sf_rigs_before() RETURNS trigger
LANGUAGE plpgsql SECURITY DEFINER SET search_path = loft, pg_temp AS $$
BEGIN
  IF NEW.customer_id IS NULL AND NEW.owner_id IS NOT NULL AND NOT COALESCE(NEW.is_dz_rig, false) THEN
    NEW.customer_id := (SELECT skyforge_user_id FROM loft.customers WHERE id = NEW.owner_id);
  END IF;
  RETURN NEW;
END $$;

DROP TRIGGER IF EXISTS sf_email_link ON loft.rigs;
CREATE TRIGGER sf_email_link BEFORE INSERT OR UPDATE OF owner_id, is_dz_rig, customer_id ON loft.rigs
  FOR EACH ROW EXECUTE FUNCTION loft.sf_rigs_before();

-- loft.skyforge_people: a new or changed SkyForge email links the matching loft customers.
CREATE OR REPLACE FUNCTION loft.sf_people_after() RETURNS trigger
LANGUAGE plpgsql SECURITY DEFINER SET search_path = loft, pg_temp AS $$
BEGIN
  IF loft.sf_user_for_email(NEW.email) = NEW.skyforge_user_id THEN
    UPDATE loft.customers SET skyforge_user_id = NEW.skyforge_user_id
    WHERE skyforge_user_id IS NULL AND lower(TRIM(email)) = lower(TRIM(NEW.email));
  END IF;
  RETURN NULL;
END $$;

DROP TRIGGER IF EXISTS sf_email_link ON loft.skyforge_people;
CREATE TRIGGER sf_email_link AFTER INSERT OR UPDATE OF email ON loft.skyforge_people
  FOR EACH ROW EXECUTE FUNCTION loft.sf_people_after();

REVOKE ALL ON FUNCTION loft.sf_user_for_email(text), loft.sf_link_owner_rigs(integer, integer) FROM PUBLIC;

-- Catch up on what is already there.
UPDATE loft.customers c SET skyforge_user_id = loft.sf_user_for_email(c.email)
WHERE c.skyforge_user_id IS NULL AND loft.sf_user_for_email(c.email) IS NOT NULL;
UPDATE loft.rigs r SET customer_id = c.skyforge_user_id
FROM loft.customers c
WHERE c.id = r.owner_id AND c.skyforge_user_id IS NOT NULL AND r.customer_id IS NULL AND NOT COALESCE(r.is_dz_rig, false);

COMMIT;
