"""Remove records that the Forge North pytest files wrote into a real database.

Run from backend/ with the app's normal environment (DATABASE_URL):

    python scripts/forge_remove_test_records.py            # dry run: counts only, changes nothing
    python scripts/forge_remove_test_records.py --apply    # one transaction; rolls back on any error

What it touches (exact test patterns only; every pattern ends in the tests' random hex suffix):
- Test staff logins north-live-<hex>@example.com: deactivated, sessions revoked, Forge roles removed.
  Users are deactivated, not deleted, so audit rows that point at them stay valid.
- Test customers, products, categories, materials, inventory items, suppliers, equipment, purchase
  orders, work orders, quotes, sales orders, invoices, tax rules, saved reports, Forge agents and
  Command Center assignments, plus every row that depends on them (payments, lines, ledger, events...).

Dependent rows are found from the database's own foreign keys. The dry run prints every table and
row count it would delete; nothing outside that list is touched.
"""

from __future__ import annotations

import argparse
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import text  # noqa: E402

from app.database import engine  # noqa: E402

HEX6U = "[0-9A-F]{6}"
HEX6L = "[0-9a-f]{6}"

ROOTS: list[tuple[str, str, str]] = [
    ("mfg_customers", "name", rf"^(North Test Customer|Action Customer) {HEX6U}$"),
    ("mfg_quotes", "number", rf"^NQ-{HEX6U}$"),
    ("mfg_sales_orders", "number", rf"^NSO-{HEX6U}$"),
    ("mfg_invoices", "number", rf"^NINVC-{HEX6U}$"),
    ("mfg_work_orders", "number", rf"^NWO-{HEX6U}$"),
    ("mfg_purchase_orders", "number", rf"^NPO-{HEX6U}$"),
    ("mfg_products", "code", rf"^(NL-{HEX6U}-[0-2]|ACT-{HEX6U}|ACTNEW-{HEX6U})$"),
    ("mfg_product_categories", "code", rf"^(north|act)-{HEX6L}$"),
    ("mfg_materials", "code", rf"^NCL-{HEX6U}$"),
    ("mfg_material_categories", "code", rf"^ncl-{HEX6L}$"),
    ("mfg_inventory_items", "code", rf"^NINV-{HEX6U}$"),
    ("mfg_suppliers", "name", rf"^North Test Supplier {HEX6U}$"),
    ("mfg_equipment", "code", rf"^(NEQ|AEQ)-{HEX6U}$"),
    ("mfg_tax_rules", "jurisdiction", rf"^AKT-{HEX6U}$"),
    ("mfg_saved_reports", "name", rf"^Report {HEX6U}$"),
    ("forge_agents", "agent_id", rf"^ws-{HEX6L}$"),
    ("forge_command_assignments", "key", rf"^job-{HEX6L}$"),
]
IMMUTABLE = {
    "mfg_inventory_ledger",
    "mfg_file_versions",
    "mfg_file_associations",
    "mfg_file_relations",
    "mfg_registry_products",
    "mfg_registry_provisional",
}
# Test records that cannot be deleted (posted inventory, for example) are switched off instead.
RETIRE = {"mfg_inventory_items": "active = false", "mfg_suppliers": "active = false"}
TEST_USERS = r"^north-live-[0-9a-f]{8}@example\.com$"


def _fks(conn) -> dict[str, list[tuple[str, str, str, str]]]:
    """referenced table -> [(child table, child column, referenced column, delete rule)]"""
    rows = conn.execute(
        text(
            """
            SELECT kcu.table_name, kcu.column_name, ccu.table_name, ccu.column_name, rc.delete_rule
            FROM information_schema.referential_constraints rc
            JOIN information_schema.key_column_usage kcu
              ON kcu.constraint_name = rc.constraint_name AND kcu.constraint_schema = rc.constraint_schema
            JOIN information_schema.constraint_column_usage ccu
              ON ccu.constraint_name = rc.unique_constraint_name AND ccu.constraint_schema = rc.unique_constraint_schema
            WHERE kcu.table_schema = 'public'
            """
        )
    ).all()
    out: dict[str, list] = defaultdict(list)
    for child, col, parent, pcol, rule in rows:
        out[parent].append((child, col, pcol, rule))
    return out


def _table_exists(conn, table: str) -> bool:
    return bool(conn.execute(text("SELECT to_regclass(:t)"), {"t": f"public.{table}"}).scalar())


def plan(conn, exclude: set | None = None):
    """Collect ids to delete per table (roots + everything that depends on them), and a delete order.

    Returns (found, order, nonid, conflicts). A conflict is a root whose dependents include a row of a
    root table that does not itself match a test pattern (for example a real product filed under a
    test category). Such roots are reported and must be excluded, so real records are never deleted.
    """
    exclude = exclude or set()
    fks = _fks(conn)
    found: dict[str, set] = defaultdict(set)
    origin: dict[tuple, tuple] = {}
    matched: dict[str, set] = defaultdict(set)
    queue: list[tuple[str, set]] = []
    for table, col, pattern in ROOTS:
        if not _table_exists(conn, table):
            continue
        ids = {r[0] for r in conn.execute(text(f'SELECT id FROM "{table}" WHERE "{col}" ~ :p'), {"p": pattern})}
        ids = {i for i in ids if (table, i) not in exclude}
        matched[table] |= ids
        if ids:
            found[table] |= ids
            for i in ids:
                origin[(table, i)] = (table, i)
            queue.append((table, ids))
    edges: dict[str, set] = defaultdict(set)  # parent -> children that must be deleted before it
    nonid: dict[str, set] = defaultdict(set)  # parent -> {(link table, column)} without an id column
    # Master records. Reaching one that does not match a test pattern means a real record hangs off a
    # test row (e.g. a real product filed under a test category): that test row is kept instead.
    # Transactions (quotes, invoices...) reached from a test customer or product are test data.
    root_tables = {
        "users", "mfg_files", "mfg_customers", "mfg_products", "mfg_product_categories", "mfg_materials",
        "mfg_material_categories", "mfg_inventory_items", "mfg_suppliers", "mfg_equipment",
    }
    # Append-only or permanent tables (database triggers refuse deletes). A root that reaches these is
    # left in place and retired instead (see RETIRE).
    conflicts: set[tuple] = set()
    while queue:
        table, ids = queue.pop()
        for child, col, pcol, rule in fks.get(table, []):
            if pcol != "id" or rule in ("SET NULL", "SET DEFAULT"):
                continue
            if child == table and col == "id":
                continue
            if not _has_id(conn, child):
                # Link tables keyed by the parent id: deleted by column just before the parent.
                if rule != "CASCADE":
                    nonid[table].add((child, col))
                continue
            pairs = conn.execute(
                text(f'SELECT id, "{col}" FROM "{child}" WHERE "{col}" = ANY(:ids)'), {"ids": list(ids)}
            ).all()
            new = set()
            for cid, pid in pairs:
                if child in IMMUTABLE or (child in root_tables and cid not in matched[child]):
                    conflicts.add(origin[(table, pid)])
                    continue
                if cid not in found[child]:
                    found[child].add(cid)
                    origin[(child, cid)] = origin[(table, pid)]
                    new.add(cid)
            if pairs and rule != "CASCADE":
                edges[table].add(child)
            if new:
                queue.append((child, new))
    order: list[str] = []
    seen: set[str] = set()

    def visit(t: str, stack: tuple = ()) -> None:
        if t in seen or t in stack:
            return
        for c in edges.get(t, ()):
            visit(c, stack + (t,))
        seen.add(t)
        order.append(t)

    for t in list(found):
        visit(t)
    return found, order, nonid, conflicts


def safe_plan(conn):
    """Plan, dropping any root that would reach a real record, until no conflicts remain."""
    exclude: set = set()
    while True:
        found, order, nonid, conflicts = plan(conn, exclude)
        if not conflicts:
            return found, order, nonid, exclude
        exclude |= conflicts


_ID_CACHE: dict[str, bool] = {}


def _has_id(conn, table: str) -> bool:
    if table not in _ID_CACHE:
        _ID_CACHE[table] = bool(
            conn.execute(
                text("SELECT 1 FROM information_schema.columns WHERE table_schema='public' AND table_name=:t AND column_name='id'"),
                {"t": table},
            ).first()
        )
    return _ID_CACHE[table]


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--apply", action="store_true", help="make the changes (default is a dry run)")
    args = ap.parse_args()

    with engine.connect() as conn:
        trans = conn.begin()
        try:
            users = conn.execute(text("SELECT id, email, is_active FROM users WHERE email ~ :p"), {"p": TEST_USERS}).all()
            found, order, nonid, skipped = safe_plan(conn)
            print(f"Test staff logins: {len(users)} (to deactivate and strip of Forge roles)")
            for _, email, active in users:
                print(f"  {email}  active={active}")
            total = 0
            print("Rows to delete (dependents first):")
            for t in order:
                for child, col in sorted(nonid.get(t, ())):
                    n = conn.execute(text(f'SELECT count(*) FROM "{child}" WHERE "{col}" = ANY(:ids)'), {"ids": list(found[t])}).scalar()
                    if n:
                        total += n
                        print(f"  {child:40s} {n}  (links to {t})")
                n = len(found[t])
                if n:
                    total += n
                    print(f"  {t:40s} {n}")
            print(f"Total rows: {total}")
            if skipped:
                print(f"Kept {len(skipped)} test record(s) that something permanent depends on (posted inventory,")
                print("files, registry) or that a non-test record uses:")
                for t, i in sorted(skipped, key=str):
                    print(f"  {t} {i}" + ("  -> will be deactivated" if t in RETIRE else ""))
            if not args.apply:
                print("\nDry run only. Nothing changed. Re-run with --apply to make these changes.")
                trans.rollback()
                return 0
            ids = [u[0] for u in users]
            if ids:
                conn.execute(text("DELETE FROM mfg_user_roles WHERE user_id = ANY(:ids)"), {"ids": ids})
                conn.execute(
                    text("UPDATE users SET is_active = false, credential_version = credential_version + 1 WHERE id = ANY(:ids)"),
                    {"ids": ids},
                )
            for t, i in skipped:
                if t in RETIRE:
                    conn.execute(text(f'UPDATE "{t}" SET {RETIRE[t]} WHERE id = :i'), {"i": i})
            for t in order:
                if found[t]:
                    for child, col in nonid.get(t, ()):
                        conn.execute(text(f'DELETE FROM "{child}" WHERE "{col}" = ANY(:ids)'), {"ids": list(found[t])})
                    conn.execute(text(f'DELETE FROM "{t}" WHERE id = ANY(:ids)'), {"ids": list(found[t])})
            trans.commit()
            print("\nApplied.")
        except Exception:
            trans.rollback()
            print("\nFailed; nothing was changed (rolled back).", file=sys.stderr)
            raise
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
