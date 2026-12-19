"""Coming-due reminder emails for loft customers (nightly), and the dropzone digest.

What counts as coming due, per active rig:
  * reserve repack due (loft records, 180-day cycle)
  * everything dated that the compliance engine knows (app/loft/compliance/engine.py): AAD service life, AAD battery /
    maintenance / cutter, other component service-life limits, and open ADs/SBs that definitely apply, need action and have
    a due date. Undated findings (missing data, "before next jump" with no compliance recorded) are for the rigger, not emailed.
Each item has stages: one per lead time (e.g. 30 and 7 days before) and "overdue". An item + due date + stage is sent
once (loft.email_items). Overdue items are only sent when they went overdue within the overdue window (default 30 days);
older ones are "held": they show in the preview and never go out (the winter backlog).

One email per customer per run, listing all of their items that are coming due. Dropzone-owned rigs go together in one
digest to the dropzone customer (Loft Financials > Settings). Inactive customers and rigs, customers without an email,
and customers who opted out get nothing.

  python -m app.hhio.reminders preview            what the next run would send (and what is held), sends nothing
  python -m app.hhio.reminders run                send due reminders (the nightly cron)
  python -m app.hhio.reminders test <email>       send one sample of every customer email type to <email>
"""
from __future__ import annotations

import json
import sys
from datetime import date

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.hhio import emails as em

CAT_SETTING = {"repack": "remind_repack_days", "aad_life": "remind_aad_life_days", "aad_battery": "remind_aad_battery_days",
               "other": "remind_other_days", "adsb": "remind_adsb_days"}


def _stage(days: int | None, leads: list[int]) -> tuple[str, str] | None:
    """(stage key, label) for days left, or None when not yet inside the first lead time."""
    if days is None:
        return "now", "Needs action"
    if days < 0:
        return "overdue", f"Overdue {-days} day{'s' if days != -1 else ''}"
    for n in sorted(leads):
        if days <= n:
            return f"d{n}", ("Due today" if days == 0 else f"Due in {days} day{'s' if days != 1 else ''}")
    return None


def _tone(stage: str, days: int | None) -> str:
    return "bad" if stage in ("overdue", "now") else ("warn" if days is not None and days <= 14 else "info")


def _rig_desc(r: dict) -> str:
    bits = [r.get("container") or "", f"s/n {r['container_sn']}" if r.get("container_sn") else ""]
    return " · ".join(b for b in bits if b)


def rig_items(db: Session, r: dict, cfg: dict, t: date, names=None, docs=None, rules=None) -> list[dict]:
    """Every dated item on one rig, with its stage (or None when not due yet)."""
    from app.loft.compliance import engine as en
    out: list[dict] = []

    def add(cat: str, ref: str, what: str, due: date | None, detail: str = ""):
        leads = em.days_list(cfg.get(CAT_SETTING[cat], ""))
        if not leads or due is None:  # lead list cleared = this kind is off; undated findings are loft paperwork, not reminders
            return
        days = (due - t).days if due else None
        st = _stage(days, leads)
        if not st:
            return
        out.append({"cat": cat, "ref": ref, "what": what, "due": due, "days": days, "stage": st[0], "stage_label": st[1],
                    "tone": _tone(st[0], days), "detail": detail, "rig_id": r["id"],
                    "key": f"{cat}:{r['id']}:{ref}:{due.isoformat() if due else '-'}:{st[0]}"})

    if r.get("reserve_due"):
        add("repack", "reserve", "Reserve repack due", r["reserve_due"], "Reserve inspection & repack (180-day cycle).")
    if en.available(db):
        res = en.check_rig(db, r, names, docs, rules)
        for i in res["items"]:
            if i["level"] in ("info",) or i.get("kind") in ("data", "advisory", None):
                continue
            slot = em_slot = i.get("slot")
            slot_name = en.SLOT_NAME.get(slot, slot or "")
            due = date.fromisoformat(i["due"]) if i.get("due") else None
            kind = i["kind"]
            if kind == "adsb":
                # Only bulletins that definitely apply, are verified, still open (not "check applicability") and have a date
                # (at the next repack or by a date). "Before next jump" ones with nothing recorded are for the rigger to clear.
                if not (i.get("verified") and i.get("certainty") == "definite" and str(i.get("state", "")).startswith("Open")
                        and "unsure" not in (i.get("why") or "")):
                    continue
                add("adsb", f"{slot}:{i['ref']}", f"{i.get('doc_type') or 'Bulletin'} {i['title']}"[:160], due,
                    (i.get("action") or i.get("message") or "")[:300])
                continue
            if i["level"] == "ok" and due is None:
                continue
            if kind == "life" and em_slot == "aad":
                add("aad_life", f"aad:{i.get('ref')}", "AAD service life ends", due, i.get("message") or "")
            elif kind in ("battery", "cutter_life", "maintenance") and em_slot == "aad":
                what = {"battery": "AAD battery replacement due", "cutter_life": "AAD cutter replacement due"}.get(kind, f"AAD {i['title'].lower()} due")
                add("aad_battery", f"aad:{i.get('ref')}:{kind}", what, due, i.get("message") or "")
            elif kind in ("life", "maintenance", "cutter_life", "battery"):
                add("other", f"{slot}:{i.get('ref')}:{kind}", f"{slot_name}: {i['title']}", due, i.get("message") or "")
    return out


def collect(db: Session, t: date | None = None) -> dict:
    """Work out the next run without sending: emails per recipient, held overdue items, and who is skipped (why)."""
    from app.loft import service as sv
    from app.loft.compliance import engine as en
    t = t or sv.today()
    cfg = em.settings(db)
    window = int(cfg.get("remind_overdue_window") or 30)
    names = docs = rules = None
    if en.available(db):
        names = en.Names(db)
        docs = en._rows(db, "SELECT * FROM loft.cmp_docs WHERE status IN ('Verified','Needs review') ORDER BY ref")
        rules = en._rows(db, "SELECT * FROM loft.cmp_life_rules ORDER BY ref")
    sent = {k for (k,) in db.execute(text("SELECT item_key FROM loft.email_items")).all()}
    dz_id = sv.dz_customer_id(db)
    custs = {c["id"]: c for c in sv._rows(db, "SELECT * FROM loft.customers")}
    groups: dict[int, dict] = {}
    held, skipped = [], []
    for r in sv.rigs(db, active_only=True):
        items = rig_items(db, r, cfg, t, names, docs, rules)
        if not items:
            continue
        if r.get("is_dz_rig"):
            cid, kind = dz_id, "dz_digest"
        else:
            cid, kind = r.get("owner_id"), "reminder"
        c = custs.get(cid) if cid else None
        why = None
        if not c:
            why = "no dropzone customer set" if kind == "dz_digest" else "no owner"
        elif not c["is_active"]:
            why = "customer inactive"
        elif not (c.get("email") or "").strip():
            why = "no email on file"
        elif c.get("email_opt_out"):
            why = "opted out of loft emails"
        for i in items:
            i.update({"rig_label": r["label"], "rig_desc": _rig_desc(r), "owner": (c or {}).get("name") or r.get("owner")})
            i["sent_before"] = i["key"] in sent
            i["held"] = i["stage"] == "overdue" and i["days"] is not None and -i["days"] > window
        if why:
            skipped += [dict(i, why=why) for i in items if not i["held"]]
            held += [i for i in items if i["held"]]
            continue
        for i in items:
            if i["held"]:
                held.append(i)
                continue
            g = groups.setdefault(c["id"], {"customer_id": c["id"], "name": c["name"], "email": c["email"].strip(), "kind": kind,
                                            "rigs": {}, "items": []})
            g["items"].append(i)
            g["rigs"].setdefault(r["id"], {"rig_label": r["label"], "rig_desc": _rig_desc(r), "items": []})["items"].append(i)
    emails = []
    for g in groups.values():
        new = [i for i in g["items"] if not i["sent_before"]]
        g["new"] = len(new)
        g["will_send"] = bool(new) and em.is_on(g["kind"], db)
        g["groups"] = list(g["rigs"].values())
        emails.append(g)
    emails.sort(key=lambda g: (not g["will_send"], g["name"]))
    held.sort(key=lambda i: (i["days"] or 0))
    return {"today": t, "emails": emails, "held": held, "skipped": skipped, "window": window,
            "n_send": sum(1 for g in emails if g["will_send"]), "n_items": sum(g["new"] for g in emails if g["will_send"])}


def _ctx(g: dict) -> dict:
    for rg in g["groups"]:
        rg["items"].sort(key=lambda i: (i["due"] or date.min))
    return {"first": g["name"] if g["kind"] == "dz_digest" else em.first_name(g["name"]), "name": g["name"],
            "groups": g["groups"], "n_items": len(g["items"])}


def run(db: Session, *, by: str = "nightly") -> dict:
    plan = collect(db)
    out = {"sent": 0, "failed": 0, "items": 0, "held": len(plan["held"]), "skipped": len(plan["skipped"])}
    for g in plan["emails"]:
        if not g["will_send"]:
            continue
        ok, lid = em.send(db, g["kind"], to=g["email"], ctx=_ctx(g), customer_id=g["customer_id"], by=by,
                          detail={"items": [{k: i[k] for k in ("key", "what", "rig_label", "due", "stage")} for i in g["items"]]})
        if ok:
            out["sent"] += 1
            if g["kind"] != "dz_digest" and g.get("customer_id"):
                try:
                    from app import push
                    push.reminder(db, g["customer_id"], [f"{i.get('rig_label') or 'Your rig'}: {i.get('what')}" for i in g["items"]])
                except Exception:  # noqa: BLE001
                    pass
            for i in g["items"]:
                if em.mark_once(db, i["key"], g["kind"], rig_id=i["rig_id"], customer_id=g["customer_id"], due=i["due"], stage=i["stage"], log_id=lid):
                    out["items"] += 1
        else:
            out["failed"] += 1
    return out


def test_all(db: Session, to: str, by: str = "test") -> list[tuple[str, bool]]:
    """One sample of every customer email type to `to` (subject starts with [TEST])."""
    res = []
    for t in em.TYPES:
        if t.staff:
            continue
        ctx = t.sample()
        if t.optout:
            ctx["unsubscribe_url"] = em.SITE + "/unsubscribe?c=0&t=sample"
        ok, _ = em.send(db, t.key, to=to, ctx=ctx, test=True, by=by)
        res.append((t.key, ok))
    return res


def main(argv=None) -> None:
    from app.database import SessionLocal
    a = argv if argv is not None else sys.argv[1:]
    if not a:
        sys.exit(__doc__)
    with SessionLocal() as db:
        if a[0] == "preview":
            p = collect(db)
            print(f"{p['today']}: {p['n_send']} email(s) would go, {p['n_items']} new item(s). Held (overdue > {p['window']} days): "
                  f"{len(p['held'])}. Skipped: {len(p['skipped'])}.")
            for g in p["emails"]:
                print(f"  {'SEND' if g['will_send'] else 'wait'} {g['kind']:10} {g['name']} <{g['email']}>: "
                      + "; ".join(f"{i['rig_label']} {i['what']} {i['due'] or ''} [{i['stage']}{'' if not i['sent_before'] else ', sent before'}]" for i in g["items"]))
            for i in p["skipped"]:
                print(f"  skip  {i['owner'] or '-'} · {i['rig_label']} {i['what']} {i['due']} ({i['why']})")
            if "--held" in a:
                for i in p["held"]:
                    print(f"  held  {i['owner'] or '-'} · {i['rig_label']} {i['what']} {i['due']} ({-i['days']} days overdue)")
        elif a[0] == "run":
            print(json.dumps({"at": str(date.today()), **run(db)}))
        elif a[0] == "test" and len(a) > 1:
            for k, ok in test_all(db, a[1]):
                print(f"{'ok ' if ok else 'FAIL'} {k}")
        else:
            sys.exit(__doc__)


if __name__ == "__main__":
    main()
