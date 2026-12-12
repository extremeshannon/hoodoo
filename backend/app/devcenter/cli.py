"""Dev Center command line, for Claude's morning check and for seeding.

  python -m app.devcenter.cli queue [--side forge|loft]        Ready-for-Claude items with full history (JSON)
  python -m app.devcenter.cli list  [--side ...] [--all]       open items, one line each
  python -m app.devcenter.cli show ID
  python -m app.devcenter.cli reply ID "text" [--status S]     Claude's reply on an item (optionally move status)
  python -m app.devcenter.cli status ID S ["note"]
  python -m app.devcenter.cli update ID --field next_text --value "..."   (title|area|summary|done_text|next_text|links)
  python -m app.devcenter.cli add SIDE "title" [--area A] [--status S] [--summary T] [--next T] [--done T] [--links T]
  python -m app.devcenter.cli seed FILE.json                   adds items whose slug isn't there yet (never changes existing)
"""
from __future__ import annotations

import argparse
import json
import sys

from sqlalchemy import text

from app.database import SessionLocal
from app.devcenter import store as st

CLAUDE = "Claude"


def _get(db, item_id: int) -> dict:
    side = db.execute(text("SELECT side FROM dev_items WHERE id = :i"), {"i": item_id}).scalar()
    it = st.item(db, side, item_id) if side else None
    if not it:
        sys.exit(f"No item {item_id}")
    return it


def main(argv=None) -> None:
    p = argparse.ArgumentParser(prog="devcenter")
    sub = p.add_subparsers(dest="cmd", required=True)
    q = sub.add_parser("queue"); q.add_argument("--side")
    ls = sub.add_parser("list"); ls.add_argument("--side"); ls.add_argument("--all", action="store_true")
    sh = sub.add_parser("show"); sh.add_argument("id", type=int)
    rp = sub.add_parser("reply"); rp.add_argument("id", type=int); rp.add_argument("body"); rp.add_argument("--status")
    ss = sub.add_parser("status"); ss.add_argument("id", type=int); ss.add_argument("status"); ss.add_argument("note", nargs="?", default="")
    up = sub.add_parser("update"); up.add_argument("id", type=int); up.add_argument("--field", required=True, choices=st.FIELDS); up.add_argument("--value", required=True)
    ad = sub.add_parser("add"); ad.add_argument("side"); ad.add_argument("title")
    for f in ("area", "status", "summary", "next", "done", "links"):
        ad.add_argument(f"--{f}", default="")
    sd = sub.add_parser("seed"); sd.add_argument("file")
    a = p.parse_args(argv)

    with SessionLocal() as db:
        if a.cmd == "queue":
            print(json.dumps(st.queue(db, a.side), default=str, indent=1))
        elif a.cmd == "list":
            sides = [a.side] if a.side else [r[0] for r in db.execute(text("SELECT DISTINCT side FROM dev_items ORDER BY 1"))]
            for s in sides:
                for r in st.items(db, s, include_removed=a.all):
                    if a.all or r["status"] not in ("Done",):
                        print(f"{r['ref']:<8} {r['status']:<19} {(r['approval'] or ''):<18} [{r['area'] or ''}] {r['title']}")
        elif a.cmd == "show":
            it = _get(db, a.id)
            it["events"] = st.events(db, a.id)
            print(json.dumps(it, default=str, indent=1))
        elif a.cmd == "reply":
            it = _get(db, a.id)
            if a.status and a.status not in st.STATUSES:
                sys.exit(f"Status must be one of {st.STATUSES}")
            st.comment(db, it, a.body, None, CLAUDE, a.status, kind="claude")
            print(f"Replied on {it['ref']}" + (f", now {a.status}" if a.status else ""))
        elif a.cmd == "status":
            it = _get(db, a.id)
            st.set_status(db, it, a.status, None, CLAUDE, a.note)
            print(f"{it['ref']} -> {a.status}")
        elif a.cmd == "update":
            it = _get(db, a.id)
            print(st.edit(db, it, {a.field: a.value}, None, CLAUDE) or "nothing changed")
        elif a.cmd == "add":
            i = st.create(db, a.side, title=a.title, area=a.area, summary=a.summary, next_text=a.next, done_text=a.done,
                          links=a.links, status=a.status or "Idea", user_name=CLAUDE)
            print(f"Added {st.ref({'id': i, 'side': a.side})}")
        elif a.cmd == "seed":
            data = json.load(open(a.file, encoding="utf-8"))
            have = {r[0] for r in db.execute(text("SELECT slug FROM dev_items WHERE slug IS NOT NULL"))}
            n = 0
            for d in data:
                if d["slug"] in have:
                    continue
                st.create(db, d["side"], slug=d["slug"], title=d["title"], area=d.get("area", ""), summary=d.get("summary", ""),
                          done_text=d.get("done", ""), next_text=d.get("next", ""), links=d.get("links", ""),
                          status=d.get("status", "Idea"), priority=d.get("priority", 2), user_name=CLAUDE,
                          note="Added when the Dev Center was set up.")
                n += 1
            print(f"Seeded {n} new item(s); {len(data) - n} already there.")


if __name__ == "__main__":
    main()
