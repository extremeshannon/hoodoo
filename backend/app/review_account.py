"""The sample customer Apple's reviewers sign in with (HHIO and Hoodoo phone apps share one sign-in).

  docker exec -it hoodoo_api python -m app.review_account make     asks for a password, makes the login + sample gear
  docker exec -it hoodoo_api python -m app.review_account off      turns it off again and hides the sample gear

Everything it makes is labelled as a sample. It sends no email and makes no invoice, so the money totals don't change.
If a reviewer deletes the account while testing that feature, run "make" again.
"""
from __future__ import annotations

import getpass
import sys
from datetime import timedelta

from sqlalchemy import select, text

from app import forgeid
from app.database import SessionLocal
from app.hhio import service as hs
from app.loft import service as sv
from app.models import User

EMAIL = "appreview@heres-hopin-it-opens.com"
FIRST, LAST, NOTE = "Sample", "Jumper", "SAMPLE for Apple app review. Not a real customer or rig."
RIG = {"rig_label": "Sample Rig", "harness_mfr": "United Parachute Technologies", "harness_model": "Vector 3", "harness_sn": "SAMPLE-H1",
       "main_mfr": "Performance Designs", "main_model": "Sabre3", "main_size_sqft": "170", "reserve_mfr": "Performance Designs",
       "reserve_model": "Optimum", "reserve_size_sqft": "160", "reserve_sn": "SAMPLE-R1", "aad_mfr": "Airtec", "aad_model": "Cypres 2",
       "aad_sn": "SAMPLE-A1", "notes": NOTE}


def make(password: str) -> None:
    with SessionLocal() as db:
        if db.scalar(select(User.id).where(User.email == EMAIL)):
            raise SystemExit(f"{EMAIL} already exists. Run 'off' first to start over.")
        # an earlier sample customer (the reviewer deleted the login) is hidden so the new one starts clean
        _hide(db)
        user = hs.register(db, first=FIRST, last=LAST, email=EMAIL, phone="", password=password)
        cust = hs.customer_for(db, user.id)
        if not cust or cust["portal_status"] != "linked":
            raise SystemExit("The login was made but its loft record isn't linked. Check Loft > Website Inbox.")
        cid = cust["id"]
        db.execute(text("UPDATE loft.customers SET notes = :n, email_opt_out = true, email_opt_out_at = now() WHERE id = :id"), {"n": NOTE, "id": cid})
        rig = sv.save_rig(db, None, dict(RIG), cid, False)
        t = sv.today()
        for days, kind in ((221, "reserve"), (44, "reserve")):
            sv.add_record(db, rig_id=rig, kind=kind, pack_date=t - timedelta(days=days), by_name="Sample Rigger", by_cert="", service="",
                          notes=NOTE, user_name="the app review tool")
        wid = sv.create_work_order(db, customer_id=cid, rig_id=rig, services=["inspection"], priority="low", due=t + timedelta(days=60),
                                   rigger_id=None, notes=NOTE, price_cents=None, user_name="App review tool")
        sv.set_wo_status(db, wid, "in_progress")
    print(f"Ready. Sign-in email: {EMAIL}")


def _hide(db) -> None:
    for (cid,) in db.execute(text("SELECT id FROM loft.customers WHERE notes = :n AND is_active"), {"n": NOTE}).all():
        db.execute(text("UPDATE loft.work_orders SET status = 'cancelled', updated_at = now() WHERE customer_id = :c AND status <> 'completed'"), {"c": cid})
        db.execute(text("UPDATE loft.rigs SET is_active = false, updated_at = now() WHERE owner_id = :c"), {"c": cid})
        db.execute(text("UPDATE loft.customers SET is_active = false, email = NULL, updated_at = now() WHERE id = :c"), {"c": cid})
    db.commit()


def off() -> None:
    with SessionLocal() as db:
        user = db.scalar(select(User).where(User.email == EMAIL))
        if user:
            forgeid.delete_own_account(db, user)
        _hide(db)
    print("Turned off.")


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    if cmd == "make":
        pw = getpass.getpass("Choose a password for Apple's reviewers (12 or more characters): ")
        if len(pw) < 12:
            raise SystemExit("Too short. Use 12 or more characters.")
        if pw != getpass.getpass("Type it again: "):
            raise SystemExit("Those didn't match. Nothing was made.")
        make(pw)
    elif cmd == "off":
        off()
    else:
        raise SystemExit(__doc__)
