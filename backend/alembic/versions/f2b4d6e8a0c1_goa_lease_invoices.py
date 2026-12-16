"""GOA: lease invoices to the dropzone (Shannon 2026-12-16).

The dropzone (SkyForge) leases Get Out Aviation's aircraft. SkyForge adds up a period's lease charges from its
flight logs and sends them here as a DRAFT invoice from GOA to the dropzone; GOA reviews, issues, records payment.

goa.lease_invoices           one invoice (number GOA-1001 ...), ref = SkyForge's key for lease + period (unique)
goa.lease_invoice_lines      its lines
goa_link.lease_invoices      read  (SkyForge reads status, totals, payments)
goa_link.lease_invoice_send  insert-only: one row = create, or update while still a draft (INSTEAD OF trigger)

Revision ID: f2b4d6e8a0c1
Revises: e1a3c5f7b9d2
"""
from alembic import op

revision = "f2b4d6e8a0c1"
down_revision = "e1a3c5f7b9d2"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
    CREATE SEQUENCE goa.lease_invoice_no START 1001;
    CREATE TABLE goa.lease_invoices (
      id SERIAL PRIMARY KEY,
      number VARCHAR(30) NOT NULL UNIQUE DEFAULT ('GOA-' || nextval('goa.lease_invoice_no')),
      ref VARCHAR(80) NOT NULL UNIQUE,
      skyforge_lease_id INTEGER,
      customer VARCHAR(160) NOT NULL DEFAULT 'Alaska Skydive Center',
      tail_number VARCHAR(20),
      aircraft_id INTEGER REFERENCES goa.aircraft(id) ON DELETE SET NULL,
      period_start DATE NOT NULL,
      period_end DATE NOT NULL,
      due_days INTEGER NOT NULL DEFAULT 30,
      issue_date DATE,
      due_date DATE,
      status VARCHAR(12) NOT NULL DEFAULT 'draft' CHECK (status IN ('draft', 'issued', 'paid', 'void')),
      subtotal NUMERIC(12,2) NOT NULL DEFAULT 0,
      total NUMERIC(12,2) NOT NULL DEFAULT 0,
      amount_paid NUMERIC(12,2) NOT NULL DEFAULT 0,
      paid_date DATE,
      payment_note VARCHAR(200),
      notes TEXT,
      sent_by_name VARCHAR(120),
      created_via VARCHAR(20) NOT NULL DEFAULT 'skyforge',
      created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
      updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
    );
    CREATE TABLE goa.lease_invoice_lines (
      id SERIAL PRIMARY KEY,
      invoice_id INTEGER NOT NULL REFERENCES goa.lease_invoices(id) ON DELETE CASCADE,
      sort_order INTEGER NOT NULL DEFAULT 0,
      description VARCHAR(300) NOT NULL,
      quantity NUMERIC(12,2) NOT NULL DEFAULT 1,
      unit VARCHAR(20),
      rate NUMERIC(12,2) NOT NULL DEFAULT 0,
      amount NUMERIC(12,2) NOT NULL DEFAULT 0
    );
    CREATE INDEX ix_goa_lease_invoice_lines ON goa.lease_invoice_lines (invoice_id, sort_order);

    CREATE VIEW goa_link.lease_invoices AS
      SELECT id, number, ref, skyforge_lease_id, customer, tail_number, period_start, period_end, issue_date, due_date,
             status, total, amount_paid, paid_date, updated_at
        FROM goa.lease_invoices;

    CREATE VIEW goa_link.lease_invoice_send AS
      SELECT ref, skyforge_lease_id, customer, tail_number, period_start, period_end, due_days, notes,
             '[]'::jsonb AS lines, sent_by_name
        FROM goa.lease_invoices WHERE false;

    CREATE FUNCTION goa_link.lease_invoice_send() RETURNS trigger LANGUAGE plpgsql SECURITY DEFINER
      SET search_path = pg_catalog, goa AS $$
    DECLARE inv record; iid int; ln jsonb; n int := 0; tot numeric := 0; aid int;
    BEGIN
      IF coalesce(trim(NEW.ref), '') = '' THEN RAISE EXCEPTION 'Invoice reference missing'; END IF;
      IF jsonb_typeof(NEW.lines) <> 'array' OR jsonb_array_length(NEW.lines) = 0 THEN RAISE EXCEPTION 'Nothing to invoice'; END IF;
      SELECT * INTO inv FROM goa.lease_invoices WHERE ref = NEW.ref FOR UPDATE;
      SELECT id INTO aid FROM goa.aircraft WHERE upper(tail_number) = upper(NEW.tail_number) LIMIT 1;
      IF inv.id IS NOT NULL THEN
        IF inv.status <> 'draft' THEN
          RAISE EXCEPTION 'Invoice % for that period is already %', inv.number, inv.status;
        END IF;
        iid := inv.id;
        DELETE FROM goa.lease_invoice_lines WHERE invoice_id = iid;
        UPDATE goa.lease_invoices SET customer = coalesce(NULLIF(NEW.customer, ''), customer), tail_number = NEW.tail_number,
               aircraft_id = aid, period_start = NEW.period_start, period_end = NEW.period_end,
               due_days = coalesce(NEW.due_days, 30), notes = NEW.notes, sent_by_name = left(NEW.sent_by_name, 120), updated_at = now()
         WHERE id = iid;
      ELSE
        INSERT INTO goa.lease_invoices (ref, skyforge_lease_id, customer, tail_number, aircraft_id, period_start, period_end,
                                        due_days, notes, sent_by_name)
        VALUES (left(NEW.ref, 80), NEW.skyforge_lease_id, coalesce(NULLIF(NEW.customer, ''), 'Alaska Skydive Center'), NEW.tail_number,
                aid, NEW.period_start, NEW.period_end, coalesce(NEW.due_days, 30), NEW.notes, left(NEW.sent_by_name, 120))
        RETURNING id INTO iid;
      END IF;
      FOR ln IN SELECT * FROM jsonb_array_elements(NEW.lines) LOOP
        n := n + 1;
        INSERT INTO goa.lease_invoice_lines (invoice_id, sort_order, description, quantity, unit, rate, amount)
        VALUES (iid, n, left(ln->>'description', 300), coalesce((ln->>'quantity')::numeric, 1), left(ln->>'unit', 20),
                coalesce((ln->>'rate')::numeric, 0), round(coalesce((ln->>'amount')::numeric, 0), 2));
        tot := tot + round(coalesce((ln->>'amount')::numeric, 0), 2);
      END LOOP;
      UPDATE goa.lease_invoices SET subtotal = tot, total = tot WHERE id = iid;
      INSERT INTO goa.audit (aircraft_id, tail_number, entity_type, entity_id, action, details, user_name, via)
      VALUES (aid, NEW.tail_number, 'lease_invoice', iid, CASE WHEN inv.id IS NULL THEN 'lease invoice drafted' ELSE 'lease invoice updated' END,
              'Period ' || NEW.period_start || ' to ' || NEW.period_end || ', total ' || tot, coalesce(NEW.sent_by_name, 'SkyForge'), 'skyforge');
      RETURN NEW;
    END $$;
    CREATE TRIGGER lease_invoice_send INSTEAD OF INSERT ON goa_link.lease_invoice_send FOR EACH ROW EXECUTE FUNCTION goa_link.lease_invoice_send();

    DO $$ BEGIN
      IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'skyforge_goa') THEN
        GRANT SELECT ON goa_link.lease_invoices TO skyforge_goa;
        GRANT INSERT ON goa_link.lease_invoice_send TO skyforge_goa;
      END IF;
    END $$;
    """)


def downgrade() -> None:
    op.execute("""
    DROP VIEW IF EXISTS goa_link.lease_invoice_send;
    DROP FUNCTION IF EXISTS goa_link.lease_invoice_send();
    DROP VIEW IF EXISTS goa_link.lease_invoices;
    DROP TABLE IF EXISTS goa.lease_invoice_lines;
    DROP TABLE IF EXISTS goa.lease_invoices;
    DROP SEQUENCE IF EXISTS goa.lease_invoice_no;
    """)
