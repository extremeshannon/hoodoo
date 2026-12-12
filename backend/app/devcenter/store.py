"""Dev Center storage: a work tracker the owner reviews, approves and comments on, and Claude works from.

Two tables (see alembic c4e6a8b0d2f3_dev_center):
  dev_items   one row per piece of work, holds its current state (status, approval, text fields).
  dev_events  append-only history: every comment, status change, approval, edit, removal and Claude reply.
              Nothing ever updates or deletes an event; removing an item only sets its status to Removed.

The store doesn't know about any back end's look or login. `side` is a free key ("forge", "loft", or any
other tenant), so this file can be copied into another app unchanged.
"""
from __future__ import annotations

from collections import Counter

from sqlalchemy import text
from sqlalchemy.orm import Session

STATUSES = ["Idea", "Planned", "Waiting on Shannon", "Ready for Claude", "In progress", "Preview", "Live", "Done", "Removed"]
OPEN_ORDER = ["Ready for Claude", "Waiting on Shannon", "In progress", "Preview", "Planned", "Idea", "Live", "Done"]
TONE = {"Idea": "muted", "Planned": "info", "Waiting on Shannon": "warn", "Ready for Claude": "claude", "In progress": "info",
        "Preview": "warn", "Live": "ok", "Done": "ok", "Removed": "muted"}
HELP = {
    "Idea": "Not planned yet.",
    "Planned": "Agreed, not started.",
    "Waiting on Shannon": "Claude needs an answer, a file or a test from you.",
    "Ready for Claude": "In Claude's queue. Picked up at the morning check, or when you say go.",
    "In progress": "Claude is working on it.",
    "Preview": "Built; needs your look before it's called done.",
    "Live": "Running in production.",
    "Done": "Finished and checked.",
    "Removed": "Taken off the list (kept here so it can be restored).",
}
DECISIONS = ["Approved", "Changes requested"]
PREFIX = {"forge": "FRG", "loft": "LFT", "skyforge": "SKY"}
FIELDS = ("title", "area", "summary", "done_text", "next_text", "links")


def ref(item: dict) -> str:
    return f"{PREFIX.get(item['side'], item['side'][:3].upper())}-{item['id']}"


def available(db: Session) -> bool:
    return bool(db.execute(text("SELECT to_regclass('public.dev_items')")).scalar())


def _rows(db: Session, q: str, **p) -> list[dict]:
    return [dict(r._mapping) for r in db.execute(text(q), p)]


def items(db: Session, side: str, include_removed: bool = True) -> list[dict]:
    rows = _rows(db, """
        SELECT i.*, COALESCE(c.n, 0) AS n_comments, l.kind AS last_kind, l.user_name AS last_by, l.created_at AS last_at
        FROM dev_items i
        LEFT JOIN (SELECT item_id, count(*) n FROM dev_events WHERE kind IN ('comment','claude') GROUP BY item_id) c ON c.item_id = i.id
        LEFT JOIN LATERAL (SELECT kind, user_name, created_at FROM dev_events e WHERE e.item_id = i.id
                           ORDER BY created_at DESC, id DESC LIMIT 1) l ON true
        WHERE i.side = :side""", side=side)
    if not include_removed:
        rows = [r for r in rows if r["status"] != "Removed"]
    order = {s: n for n, s in enumerate(OPEN_ORDER + ["Removed"])}
    rows.sort(key=lambda r: (order.get(r["status"], 99), r["priority"] or 2, -(r["last_at"] or r["updated_at"]).timestamp()))
    for r in rows:
        r["ref"] = ref(r)
    return rows


def counts(rows: list[dict]) -> Counter:
    return Counter(r["status"] for r in rows)


def item(db: Session, side: str, item_id: int) -> dict | None:
    rows = _rows(db, "SELECT * FROM dev_items WHERE id = :i AND side = :s", i=item_id, s=side)
    if not rows:
        return None
    r = rows[0]
    r["ref"] = ref(r)
    return r


def events(db: Session, item_id: int) -> list[dict]:
    return _rows(db, "SELECT * FROM dev_events WHERE item_id = :i ORDER BY created_at, id", i=item_id)


def _event(db: Session, item_id: int, kind: str, user_id, user_name: str, body: str = "", from_status=None,
           to_status=None, decision=None) -> None:
    db.execute(text("""INSERT INTO dev_events (item_id, kind, body, from_status, to_status, decision, user_id, user_name)
                       VALUES (:i, :k, :b, :f, :t, :d, :u, :un)"""),
               {"i": item_id, "k": kind, "b": (body or "").strip()[:8000] or None, "f": from_status, "t": to_status,
                "d": decision, "u": str(user_id) if user_id is not None else None, "un": user_name})


def create(db: Session, side: str, *, title: str, area: str = "", summary: str = "", done_text: str = "",
           next_text: str = "", links: str = "", status: str = "Idea", priority: int = 2, slug: str | None = None,
           user_id=None, user_name: str = "", note: str = "") -> int:
    status = status if status in STATUSES else "Idea"
    new_id = db.execute(text("""INSERT INTO dev_items (side, slug, area, title, summary, done_text, next_text, links, status,
                                priority, created_by) VALUES (:side, :slug, :area, :title, :summary, :done, :next, :links,
                                :status, :prio, :by) RETURNING id"""),
                        {"side": side, "slug": slug, "area": area.strip()[:80] or None, "title": title.strip()[:200],
                         "summary": summary.strip() or None, "done": done_text.strip() or None,
                         "next": next_text.strip() or None, "links": links.strip() or None, "status": status,
                         "prio": priority, "by": user_name}).scalar()
    _event(db, new_id, "created", user_id, user_name, note, to_status=status)
    db.commit()
    return new_id


def set_status(db: Session, it: dict, status: str, user_id, user_name: str, note: str = "", kind: str = "status") -> None:
    if status not in STATUSES:
        raise ValueError("Unknown status")
    if status == it["status"] and not note:
        return
    db.execute(text("UPDATE dev_items SET status = :s, updated_at = now() WHERE id = :i"), {"s": status, "i": it["id"]})
    _event(db, it["id"], kind, user_id, user_name, note, from_status=it["status"], to_status=status)
    db.commit()


def comment(db: Session, it: dict, body: str, user_id, user_name: str, to_status: str | None = None, kind: str = "comment") -> None:
    """A comment (owner) or reply (kind='claude'), optionally moving the item to a new status in the same step."""
    new = to_status if to_status in STATUSES and to_status != it["status"] else None
    if new:
        db.execute(text("UPDATE dev_items SET status = :s, updated_at = now() WHERE id = :i"), {"s": new, "i": it["id"]})
    else:
        db.execute(text("UPDATE dev_items SET updated_at = now() WHERE id = :i"), {"i": it["id"]})
    _event(db, it["id"], kind, user_id, user_name, body, from_status=it["status"] if new else None, to_status=new)
    db.commit()


def decide(db: Session, it: dict, decision: str, note: str, user_id, user_name: str) -> str | None:
    """Owner approval. Approving or asking for changes puts the item in Claude's queue unless it's already live/done."""
    if decision not in DECISIONS:
        raise ValueError("Unknown decision")
    new = None
    if decision == "Approved" and it["status"] in ("Idea", "Planned", "Waiting on Shannon"):
        new = "Ready for Claude"
    elif decision == "Changes requested" and it["status"] != "Removed":
        new = "Ready for Claude"
    db.execute(text("UPDATE dev_items SET approval = :a, status = COALESCE(:s, status), updated_at = now() WHERE id = :i"),
               {"a": decision, "s": new, "i": it["id"]})
    _event(db, it["id"], "approval", user_id, user_name, note, from_status=it["status"] if new else None,
           to_status=new, decision=decision)
    db.commit()
    return new


def edit(db: Session, it: dict, changes: dict, user_id, user_name: str) -> list[str]:
    changed = []
    for f in FIELDS:
        if f not in changes:
            continue
        v = (changes[f] or "").strip()
        if f == "title" and not v:
            continue
        if (it.get(f) or "") != v:
            changed.append(f)
            db.execute(text(f"UPDATE dev_items SET {f} = :v WHERE id = :i"), {"v": v or None, "i": it["id"]})
    if "priority" in changes and changes["priority"] in (1, 2, 3) and changes["priority"] != it["priority"]:
        changed.append("priority")
        db.execute(text("UPDATE dev_items SET priority = :v WHERE id = :i"), {"v": changes["priority"], "i": it["id"]})
    if changed:
        db.execute(text("UPDATE dev_items SET updated_at = now() WHERE id = :i"), {"i": it["id"]})
        labels = {"done_text": "done so far", "next_text": "what's next", "summary": "description"}
        _event(db, it["id"], "edit", user_id, user_name, "Changed " + ", ".join(labels.get(c, c) for c in changed))
        db.commit()
    return changed


def queue(db: Session, side: str | None = None) -> list[dict]:
    """Everything waiting for Claude, with the full history, for the morning check."""
    q = "SELECT * FROM dev_items WHERE status = 'Ready for Claude'" + (" AND side = :s" if side else "") + " ORDER BY priority, updated_at"
    out = []
    for r in _rows(db, q, s=side):
        r["ref"] = ref(r)
        r["events"] = events(db, r["id"])
        out.append(r)
    return out
