"""Loft AD/SB and service-life compliance (operational; owner-authorized 2026-12-13).

New tables in the loft schema, all prefixed cmp_. Additive only: nothing existing is changed. The one existing column
the system writes is loft.rigs.out_of_service (+ reason/at), and only when the owner's auto-out-of-service setting is on.

Revision ID: d1f3a5c7e9b2
Revises: c9e1a3b5d7f9
"""
from __future__ import annotations

from alembic import op

revision = "d1f3a5c7e9b2"
down_revision = "c9e1a3b5d7f9"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
    CREATE TABLE IF NOT EXISTS loft.cmp_aliases (
      id SERIAL PRIMARY KEY,
      kind VARCHAR(10) NOT NULL,          -- mfr | model
      slot VARCHAR(10) NOT NULL DEFAULT '*',
      raw VARCHAR(160) NOT NULL,
      mfr VARCHAR(120) NOT NULL,
      model VARCHAR(120),
      created_by VARCHAR(120),
      created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
      UNIQUE (kind, slot, raw, mfr)
    );
    CREATE TABLE IF NOT EXISTS loft.cmp_life_rules (
      ref VARCHAR(40) PRIMARY KEY,
      slot VARCHAR(10) NOT NULL,
      mfr VARCHAR(120) NOT NULL,
      models TEXT[] NOT NULL DEFAULT '{}',
      kind VARCHAR(20) NOT NULL,           -- life | battery | cutter_life | maintenance
      months INTEGER,
      ages INTEGER[],
      window_months INTEGER,
      from_field VARCHAR(20) NOT NULL DEFAULT 'dom',
      dom_from DATE, dom_to DATE,
      mandatory BOOLEAN NOT NULL DEFAULT true,
      warn_months INTEGER, warn_from_months INTEGER,
      before_next_repack BOOLEAN NOT NULL DEFAULT false,
      text TEXT, source TEXT, source_url TEXT,
      status VARCHAR(20) NOT NULL DEFAULT 'Needs review',
      updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
    );
    CREATE TABLE IF NOT EXISTS loft.cmp_docs (
      id SERIAL PRIMARY KEY,
      ref VARCHAR(20) NOT NULL UNIQUE,
      issuer VARCHAR(160), doc_type VARCHAR(80), number VARCHAR(120), title TEXT NOT NULL,
      issue_date DATE, effective_date DATE, revision VARCHAR(80), category VARCHAR(80), regulatory_status TEXT,
      source_url TEXT, file_path TEXT,
      status VARCHAR(30) NOT NULL DEFAULT 'Needs review',   -- Verified | Needs review | Superseded | Withdrawn
      mandatory BOOLEAN NOT NULL DEFAULT false,
      slot VARCHAR(10), mfr VARCHAR(120), models TEXT[] NOT NULL DEFAULT '{}',
      dom_from DATE, dom_to DATE, cutter_dom_from DATE, cutter_dom_to DATE,
      sn_prefix VARCHAR(20), sn_from BIGINT, sn_to BIGINT, sn_list TEXT,
      also_slot VARCHAR(10), also_mfr VARCHAR(120),
      certainty VARCHAR(10) NOT NULL DEFAULT 'possible',     -- definite | possible
      deadline_kind VARCHAR(20) NOT NULL DEFAULT 'next_repack',  -- before_next_jump | next_repack | date | none
      deadline_date DATE,
      action TEXT, life_rule VARCHAR(40), notes TEXT, superseded_by TEXT,
      origin VARCHAR(10) NOT NULL DEFAULT 'manual',          -- seed | manual | watch
      created_by VARCHAR(120), created_at TIMESTAMPTZ NOT NULL DEFAULT now(), updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
      verified_by VARCHAR(120), verified_at TIMESTAMPTZ
    );
    CREATE TABLE IF NOT EXISTS loft.cmp_doc_history (
      id SERIAL PRIMARY KEY,
      ref VARCHAR(20) NOT NULL, action VARCHAR(30) NOT NULL, detail TEXT, user_name VARCHAR(120),
      created_at TIMESTAMPTZ NOT NULL DEFAULT now()
    );
    CREATE TABLE IF NOT EXISTS loft.cmp_compliance (
      id SERIAL PRIMARY KEY,
      rig_id INTEGER NOT NULL REFERENCES loft.rigs(id) ON DELETE CASCADE,
      slot VARCHAR(10) NOT NULL, component_sn VARCHAR(80) NOT NULL DEFAULT '',
      doc_ref VARCHAR(20) NOT NULL,
      disposition VARCHAR(30) NOT NULL,   -- Complied | Not applicable | Reopened
      note TEXT, done_on DATE, rigger VARCHAR(160), user_name VARCHAR(120),
      created_at TIMESTAMPTZ NOT NULL DEFAULT now()
    );
    CREATE INDEX IF NOT EXISTS ix_cmp_compliance_rig ON loft.cmp_compliance (rig_id, slot, doc_ref, created_at DESC);
    CREATE TABLE IF NOT EXISTS loft.cmp_events (
      id SERIAL PRIMARY KEY,
      rig_id INTEGER NOT NULL REFERENCES loft.rigs(id) ON DELETE CASCADE,
      slot VARCHAR(10) NOT NULL, component_sn VARCHAR(80) NOT NULL DEFAULT '',
      kind VARCHAR(30) NOT NULL,          -- maintenance | battery_replaced | cutter_replaced
      done_on DATE NOT NULL, next_due DATE, note TEXT, user_name VARCHAR(120),
      created_at TIMESTAMPTZ NOT NULL DEFAULT now()
    );
    CREATE INDEX IF NOT EXISTS ix_cmp_events_rig ON loft.cmp_events (rig_id, slot, kind, done_on DESC);
    CREATE TABLE IF NOT EXISTS loft.cmp_results (
      rig_id INTEGER PRIMARY KEY REFERENCES loft.rigs(id) ON DELETE CASCADE,
      level VARCHAR(10) NOT NULL, n_ground INTEGER NOT NULL DEFAULT 0, n_action INTEGER NOT NULL DEFAULT 0,
      n_warn INTEGER NOT NULL DEFAULT 0, summary TEXT, items JSONB NOT NULL DEFAULT '[]',
      checked_at TIMESTAMPTZ NOT NULL DEFAULT now()
    );
    CREATE TABLE IF NOT EXISTS loft.cmp_log (
      id SERIAL PRIMARY KEY, rig_id INTEGER, action VARCHAR(30) NOT NULL, detail TEXT,
      created_at TIMESTAMPTZ NOT NULL DEFAULT now()
    );
    CREATE TABLE IF NOT EXISTS loft.cmp_sources (
      id SERIAL PRIMARY KEY, name VARCHAR(160) NOT NULL, kind VARCHAR(20) NOT NULL, url TEXT NOT NULL UNIQUE,
      is_active BOOLEAN NOT NULL DEFAULT true, last_checked TIMESTAMPTZ, last_error TEXT, known JSONB NOT NULL DEFAULT '[]'
    );
    CREATE TABLE IF NOT EXISTS loft.cmp_watch_hits (
      id SERIAL PRIMARY KEY, source_id INTEGER REFERENCES loft.cmp_sources(id) ON DELETE SET NULL,
      url TEXT NOT NULL, title TEXT, published DATE, status VARCHAR(20) NOT NULL DEFAULT 'New', doc_ref VARCHAR(20),
      found_at TIMESTAMPTZ NOT NULL DEFAULT now(), handled_by VARCHAR(120), handled_at TIMESTAMPTZ,
      UNIQUE (url)
    );
    INSERT INTO loft.settings (key, value) VALUES ('compliance_auto_oos', 'off') ON CONFLICT (key) DO NOTHING;
    """)


def downgrade() -> None:
    # Kept on purpose: compliance records must not be silently discarded.
    pass
