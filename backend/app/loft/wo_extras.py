"""Work order photos (staff only) and customer updates ("Reserve packed, ready for pickup") for the loft.

Photos: saved as upright JPEGs with location data stripped (at most 2400 px) under LOFT_WO_PHOTO_DIR.
Updates: a short note the customer sees in My Loft and the HHIO app; it is pushed to their phone right away
and, when asked, emailed (HHIO email "job_update")."""
from __future__ import annotations

import io
import os
import uuid
from pathlib import Path

from sqlalchemy import text
from sqlalchemy.orm import Session

PHOTO_DIR = Path(os.getenv("LOFT_WO_PHOTO_DIR", "/app/data/loft-wo-photos"))
MAX_BYTES = 25 * 1024 * 1024
MAX_PHOTOS = 40

# Quick picks in the Forge app and on the website (staff can type anything).
QUICK = [
    "Reserve packed, ready for pickup",
    "Main packed, ready for pickup",
    "Your rig is ready for pickup",
    "Inspection done, packing now",
    "Waiting on parts",
    "Found something we need to talk about: please call the loft",
]


def available(db: Session) -> bool:
    return bool(db.execute(text("SELECT to_regclass('loft.work_order_updates')")).scalar())


def _rows(db: Session, sql: str, p: dict) -> list[dict]:
    return [dict(r) for r in db.execute(text(sql), p).mappings()]


# ------------------------------------------------------------------ photos
def photos(db: Session, wid: int) -> list[dict]:
    if not available(db):
        return []
    return _rows(db, "SELECT id, caption, by_name, created_at FROM loft.work_order_photos WHERE work_order_id = :w ORDER BY id", {"w": wid})


def add_photo(db: Session, wid: int, data: bytes, filename: str, caption: str, by: str) -> int:
    if not data:
        raise ValueError("No photo was sent.")
    if len(data) > MAX_BYTES:
        raise ValueError("That photo is too large (25 MB at most).")
    n = db.execute(text("SELECT count(*) FROM loft.work_order_photos WHERE work_order_id = :w"), {"w": wid}).scalar() or 0
    if n >= MAX_PHOTOS:
        raise ValueError(f"A work order can hold {MAX_PHOTOS} photos.")
    folder = PHOTO_DIR / str(wid)
    folder.mkdir(parents=True, exist_ok=True)
    name = uuid.uuid4().hex[:16]
    try:
        from PIL import Image, ImageOps
        img = Image.open(io.BytesIO(data))
        img = ImageOps.exif_transpose(img).convert("RGB")
        img.thumbnail((2400, 2400))
        rel = f"{wid}/{name}.jpg"
        img.save(PHOTO_DIR / rel, "JPEG", quality=86)
    except Exception:  # noqa: BLE001 - e.g. HEIC the server can't read: keep the original
        ext = (filename.rsplit(".", 1)[-1] if "." in filename else "").lower()
        if ext not in ("heic", "heif", "jpg", "jpeg", "png", "webp"):
            raise ValueError("That photo couldn't be read. Please take it again or use a JPG.")
        rel = f"{wid}/{name}.{ext}"
        (PHOTO_DIR / rel).write_bytes(data)
    pid = db.execute(text("""INSERT INTO loft.work_order_photos (work_order_id, path, caption, by_name)
                             VALUES (:w, :p, :c, :b) RETURNING id"""),
                     {"w": wid, "p": rel, "c": (caption or "").strip()[:300], "b": by}).scalar()
    _log(db, wid, by, "photo added", (caption or "").strip()[:120])
    db.commit()
    return int(pid)


def photo_file(db: Session, pid: int) -> Path | None:
    rel = db.execute(text("SELECT path FROM loft.work_order_photos WHERE id = :p"), {"p": pid}).scalar() if available(db) else None
    if not rel:
        return None
    p = (PHOTO_DIR / rel).resolve()
    if PHOTO_DIR.resolve() not in p.parents or not p.is_file():
        return None
    return p


def delete_photo(db: Session, pid: int, by: str) -> int | None:
    r = db.execute(text("DELETE FROM loft.work_order_photos WHERE id = :p RETURNING work_order_id, path"), {"p": pid}).first()
    if not r:
        return None
    _log(db, r[0], by, "photo removed", "")
    db.commit()
    try:
        p = (PHOTO_DIR / r[1]).resolve()
        if PHOTO_DIR.resolve() in p.parents:
            p.unlink(missing_ok=True)
    except OSError:
        pass
    return int(r[0])


# ------------------------------------------------------------------ customer updates
def updates(db: Session, wid: int) -> list[dict]:
    if not available(db):
        return []
    return _rows(db, "SELECT id, body, by_name, pushed, emailed, created_at FROM loft.work_order_updates WHERE work_order_id = :w ORDER BY id DESC",
                 {"w": wid})


def latest_for(db: Session, wids: list[int]) -> dict[int, dict]:
    if not wids or not available(db):
        return {}
    return {r["work_order_id"]: r for r in _rows(db, """SELECT DISTINCT ON (work_order_id) work_order_id, body, created_at
        FROM loft.work_order_updates WHERE work_order_id = ANY(:ids) ORDER BY work_order_id, id DESC""", {"ids": wids})}


def add_update(db: Session, wid: int, body: str, by: str, *, email: bool = True) -> dict:
    """Save a note for the customer, push it to their phone and (when asked) email it. Returns what went out."""
    from app.loft import service as sv
    body = " ".join((body or "").split())[:500]
    if not body:
        raise ValueError("Write the update first.")
    w = sv.work_order(db, wid)
    if not w:
        raise ValueError("Work order not found")
    c = sv.customer(db, w["customer_id"]) if w.get("customer_id") else None
    uid = db.execute(text("""INSERT INTO loft.work_order_updates (work_order_id, body, by_name) VALUES (:w, :b, :by) RETURNING id"""),
                     {"w": wid, "b": body, "by": by}).scalar()
    _log(db, wid, by, "customer update", body[:200])
    db.commit()
    pushed = 0
    if c and c.get("portal_user_id") and c.get("portal_status") == "linked":
        from app import push
        rig = w.get("rig_label")
        pushed = push.notify(db, [c["portal_user_id"]], f"{w['no']}{' · ' + rig if rig else ''}", body,
                             {"type": "loft_job", "work_order_id": wid}, wait=True)
    emailed = False
    why = ""
    if email:
        if not c or not (c.get("email") or "").strip():
            why = "no email on file"
        else:
            try:
                from app.hhio import emails as em
                ctx = {"first": em.first_name(c["name"]), "wo": w["no"], "rig_label": w.get("rig_label") or "your gear", "update": body,
                       "services": w.get("service_labels") or ""}
                emailed, _ = em.send(db, "job_update", to=c["email"], ctx=ctx, customer_id=c["id"], rig_id=w.get("rig_id"), wo_id=wid,
                                     by=by, detail={"wo": w["no"]})
                if not emailed:
                    why = "email is switched off or didn't send"
            except Exception:  # noqa: BLE001 - email must never break the loft
                why = "email didn't send"
    db.execute(text("UPDATE loft.work_order_updates SET pushed = :p, emailed = :e WHERE id = :id"), {"p": pushed, "e": emailed, "id": uid})
    db.commit()
    return {"id": uid, "pushed": pushed, "emailed": emailed, "email_note": why,
            "linked": bool(c and c.get("portal_status") == "linked")}


def summary(r: dict) -> str:
    parts = []
    if r["pushed"]:
        parts.append(f"pushed to {r['pushed']} phone{'s' if r['pushed'] != 1 else ''}")
    if r["emailed"]:
        parts.append("emailed")
    elif r.get("email_note"):
        parts.append(f"not emailed ({r['email_note']})")
    if not r["linked"]:
        parts.append("customer has no My Loft login, so it shows only where they can see it after linking")
    return "Update saved" + (": " + ", ".join(parts) if parts else "") + "."


def _log(db: Session, wid: int, by: str, action: str, detail: str) -> None:
    try:
        from app.loft import billing as bl
        if bl.available(db):
            bl.log(db, wid, by, action, detail)
    except Exception:  # noqa: BLE001
        pass
