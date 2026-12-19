"""Phone push for the Hoodoo apps (Hoodoo Forge staff app, HHIO loft customer app, Hoodoo AK store app).

Phones send their Expo push token to POST /api/push/register (any signed-in account, bearer token). Sends go
through Expo's push service in a background thread, so a slow network never holds up a page.

Alerts (Shannon 2026-12-18 feature list):
  staff (Forge app)      new web store order, new website inquiry, new HHIO service request or message
  store customer         their web order changes status (confirmed, ready, shipped, ...)
  loft customer (HHIO)   their loft job moves stage (Received, Scheduled, In the works, Ready for pickup);
                         repack / AAD reminders the nightly reminder run emails them
push_log keeps one row per alert so the same alert never goes out twice.

Jobs (cron every 5 minutes): python -m app.push stages
"""
from __future__ import annotations

import json
import logging
import os
import re
import sys
import threading
import urllib.request

from sqlalchemy import text
from sqlalchemy.orm import Session

logger = logging.getLogger(__name__)

EXPO_PUSH_URL = "https://exp.host/--/api/v2/push/send"
TOKEN_RE = re.compile(r"^(Exponent|Expo)PushToken\[[A-Za-z0-9_-]{10,200}\]$")
STAFF_ROLES = ("staff", "admin")


def enabled() -> bool:
    return os.environ.get("EXPO_PUSH_ENABLED", "1").strip().lower() not in ("0", "false", "no", "off")


def available(db: Session) -> bool:
    return bool(db.execute(text("SELECT to_regclass('public.push_tokens')")).scalar())


# ------------------------------------------------------------------ tokens
def register(db: Session, user_id, token: str, app_id: str | None) -> None:
    token = token.strip()
    db.execute(text("DELETE FROM push_tokens WHERE token = :t"), {"t": token})
    db.execute(text("INSERT INTO push_tokens (user_id, token, app) VALUES (CAST(:u AS uuid), :t, :a)"),
               {"u": str(user_id), "t": token, "a": (app_id or "")[:120]})
    db.commit()


def unregister(db: Session, user_id, token: str) -> None:
    db.execute(text("DELETE FROM push_tokens WHERE user_id = CAST(:u AS uuid) AND token = :t"),
               {"u": str(user_id), "t": (token or "").strip()})
    db.commit()


def staff_ids(db: Session) -> list[str]:
    return [str(r[0]) for r in db.execute(text(
        "SELECT id FROM users WHERE role = ANY(:r) AND is_active"), {"r": list(STAFF_ROLES)}).fetchall()]


def _tokens(db: Session, user_ids) -> list[str]:
    ids = sorted({str(u) for u in user_ids if u})
    if not ids or not available(db):
        return []
    rows = db.execute(text("SELECT DISTINCT token FROM push_tokens WHERE user_id = ANY(CAST(:ids AS uuid[]))"),
                      {"ids": ids}).fetchall()
    return [r[0] for r in rows if TOKEN_RE.match(r[0] or "")]


def claim(db: Session, key: str) -> bool:
    """True the first time a key is claimed."""
    got = db.execute(text("INSERT INTO push_log (key) VALUES (:k) ON CONFLICT DO NOTHING RETURNING key"),
                     {"k": key[:160]}).first() is not None
    db.commit()
    return got


# ------------------------------------------------------------------ sending
def _post(tokens: list[str], title: str, body: str, data: dict) -> None:
    dead = []
    msgs = [{"to": t, "title": title[:180], "body": (body or "")[:900], "data": data, "sound": "default", "priority": "high"}
            for t in tokens]
    for i in range(0, len(msgs), 100):
        chunk = msgs[i:i + 100]
        try:
            req = urllib.request.Request(EXPO_PUSH_URL, data=json.dumps(chunk).encode(), method="POST",
                                         headers={"Content-Type": "application/json", "Accept": "application/json"})
            with urllib.request.urlopen(req, timeout=15) as r:
                tickets = (json.loads(r.read() or b"{}") or {}).get("data") or []
            for m, t in zip(chunk, tickets):
                if t.get("status") != "ok":
                    if (t.get("details") or {}).get("error") == "DeviceNotRegistered":
                        dead.append(m["to"])
                    else:
                        logger.warning("[push] %s", t.get("message") or t)
        except Exception as e:  # noqa: BLE001
            logger.warning("[push] send failed: %s", e)
    if dead:
        try:
            from app.database import SessionLocal
            with SessionLocal() as s:
                s.execute(text("DELETE FROM push_tokens WHERE token = ANY(:t)"), {"t": dead})
                s.commit()
        except Exception:  # noqa: BLE001
            pass
    logger.info("[push] %s -> %d phones", title, len(tokens))


def notify(db: Session, user_ids, title: str, body: str, data: dict | None = None, *, wait: bool = False) -> int:
    """Push to every phone of these accounts. Never raises. Returns how many phones were tried."""
    try:
        tokens = _tokens(db, user_ids)
    except Exception as e:  # noqa: BLE001
        logger.warning("[push] token lookup failed: %s", e)
        try:
            db.rollback()
        except Exception:  # noqa: BLE001
            pass
        return 0
    if not tokens:
        return 0
    if not enabled():
        logger.info("[push][off] %s: %s (%d phones)", title, body, len(tokens))
        return 0
    if wait:
        _post(tokens, title, body, data or {})
    else:
        threading.Thread(target=_post, args=(tokens, title, body, data or {}), daemon=True).start()
    return len(tokens)


def notify_bg(fn, *args) -> None:
    """Run fn(db, *args) in its own thread and session (for hooks inside request handlers)."""
    def run():
        from app.database import SessionLocal
        try:
            with SessionLocal() as s:
                fn(s, *args)
        except Exception:  # noqa: BLE001
            logger.exception("push hook %s failed", getattr(fn, "__name__", fn))
    threading.Thread(target=run, daemon=True).start()


# ------------------------------------------------------------------ hooks
def _staff(db: Session, title: str, body: str, data: dict) -> None:
    notify(db, staff_ids(db), title, body, data, wait=True)


def staff_alert(title: str, body: str, data: dict) -> None:
    notify_bg(_staff, title, body, data)


ORDER_TEXT = {
    "confirmed": "Your order is confirmed.",
    "artwork": "Your order is in artwork.",
    "in_production": "Your order is in production.",
    "qc": "Your order is in final quality check.",
    "ready_pickup": "Your order is ready for pickup.",
    "ready_ship": "Your order has shipped.",
    "completed": "Your order is complete. Thank you!",
    "cancelled": "Your order was cancelled.",
}


def _order_status(db: Session, user_id: str, order_id: str, number: str, status: str, method: str) -> None:
    key = status if status != "ready" else ("ready_pickup" if (method or "pickup") == "pickup" else "ready_ship")
    if key not in ORDER_TEXT or not claim(db, f"order:{order_id}:{key}"):
        return
    notify(db, [user_id], f"Order {number}", ORDER_TEXT[key], {"type": "order", "order_id": order_id}, wait=True)


def order_status(user_id, order_id, number: str, status: str, method: str) -> None:
    notify_bg(_order_status, str(user_id), str(order_id), number, status, method)


# ------------------------------------------------------------------ loft jobs: stage changes (cron)
STAGE_TEXT = {
    0: "We have your gear and your job is in the queue.",
    1: "Your job is scheduled.",
    2: "A rigger is working on your gear now.",
    3: "Your gear is ready for pickup.",
}


def stages(db: Session) -> dict:
    """Push each linked HHIO customer when one of their loft jobs moves to a new stage.
    The first run only records where every job is (no pushes for old news)."""
    from app.hhio import intake as ik

    first = not db.execute(text("SELECT 1 FROM push_log WHERE key LIKE 'wo-stage:%' LIMIT 1")).first()
    rows = [dict(r) for r in db.execute(text("""
        SELECT w.id, w.status, w.updated_at, c.portal_user_id, r.rig_label
        FROM loft.work_orders w
        JOIN loft.customers c ON c.id = w.customer_id
        LEFT JOIN loft.rigs r ON r.id = w.rig_id
        WHERE c.portal_user_id IS NOT NULL AND c.portal_status = 'linked'
          AND w.updated_at > now() - interval '60 days'""")).mappings()]
    # inspections change the stage too (checklist started), so look at every recent job
    ik.add_stages(db, rows)
    sent = 0
    for w in rows:
        st = w.get("stage")
        if st is None or not claim(db, f"wo-stage:{w['id']}:{st}"):
            continue
        if first:
            continue
        rig = f" ({w['rig_label']})" if w.get("rig_label") else ""
        title = f"{ik.STAGES[st]}{rig}"
        notify(db, [w["portal_user_id"]], title, STAGE_TEXT.get(st, ""), {"type": "loft_job", "work_order_id": w["id"]}, wait=True)
        sent += 1
    return {"jobs": len(rows), "sent": sent, "first_run": first}


def reminder(db: Session, customer_id: int, lines: list[str]) -> None:
    """The nightly reminder run emailed a loft customer: same news to their HHIO app."""
    u = db.execute(text("SELECT portal_user_id FROM loft.customers WHERE id = :c AND portal_status = 'linked'"),
                   {"c": customer_id}).scalar()
    if not u or not lines:
        return
    title = lines[0] if len(lines) == 1 else f"{len(lines)} items due at the loft"
    notify(db, [u], title, "; ".join(lines[1:6]) if len(lines) > 1 else "Tap to see your gear.", {"type": "loft_due"}, wait=True)


if __name__ == "__main__":
    from app.database import SessionLocal

    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    with SessionLocal() as s:
        if cmd == "stages":
            print(stages(s))
        elif cmd == "test" and len(sys.argv) > 2:
            ids = [str(r[0]) for r in s.execute(text("SELECT id FROM users WHERE lower(email) = lower(:e) OR lower(username) = lower(:e)"),
                                                 {"e": sys.argv[2]}).fetchall()]
            print("phones:", notify(s, ids, "Test from Hoodoo", "Push notifications are working.", {"type": "test"}, wait=True))
        else:
            print("usage: python -m app.push stages | test <email or username>")
