"""Forge > Embroidery: the ZSK needle map, thread counts in the shared ledger, and who can change them."""

from __future__ import annotations

import pytest
from sqlalchemy import text

from app.database import SessionLocal
from app.embroidery import seed_zsk
from app.embroidery import service as sv
from app.mfg import inventory as inv
from tests.test_forge_north_actions import H, _post
from tests.test_forge_north_live import _FORGE_HOST, _sign_in, _staff_user

URL = "/forge/embroidery"


@pytest.fixture(autouse=True)
def seeded():
    with SessionLocal() as db:  # disposable test database only: the ledger's own guard refuses deletes
        db.execute(text("SET LOCAL session_replication_role = replica"))
        db.execute(text("DELETE FROM mfg_needle_threads"))
        db.execute(text("DELETE FROM mfg_inventory_ledger WHERE item_id IN (SELECT id FROM mfg_inventory_items WHERE item_class='embroidery_thread')"))
        db.execute(text("DELETE FROM mfg_inventory_items WHERE item_class='embroidery_thread'"))
        db.commit()
    seed_zsk.main()
    yield


def _get(number: str) -> dict:
    with SessionLocal() as db:
        return next(r for r in sv.threads(db) if r["number"] == number)


def test_seed_loads_twelve_needles_with_four_cones_and_is_safe_to_repeat():
    seed_zsk.main()
    with SessionLocal() as db:
        o = sv.overview(db)
        assert [n["thread"]["number"] for n in o["needles"]] == seed_zsk.COLORS
        assert [r["cones"] for r in o["threads"]] == [4] * 12
        assert o["off_machine"] == []
        assert inv.balances(db, o["threads"][0]["id"])["on_hand"].startswith("4")


def test_parse_list():
    assert sv.parse_list("1801\n1842 x2, 1758\n#1971: 6") == [("1801", 4), ("1842", 2), ("1758", 4), ("1971", 6)]
    for bad in ("", "red", "9999", "1801 lots"):
        with pytest.raises(ValueError):
            sv.parse_list(bad)


def test_admin_adds_counts_moves_and_removes(client):
    _sign_in(client, _staff_user("mfg_admin"))
    _, page = _post(client, f"{URL}/add", {"colors": "1610\n1842 x2"}, "Celestial Blue")
    new = _get("1610")
    assert new["cones"] == 4 and new["needles"] == []
    assert _get("1842")["cones"] == 2 and _get("1842")["needles"] == [3]
    _post(client, f"{URL}/needles/3", {"item_id": str(new["id"])}, "Needle 3 updated")
    assert _get("1610")["needles"] == [3] and _get("1842")["needles"] == []
    _post(client, f"{URL}/threads/{new['id']}/count", {"cones": "7"}, "Count saved")
    assert _get("1610")["cones"] == 7
    _post(client, f"{URL}/threads/{new['id']}/remove", {}, "Color removed")
    with SessionLocal() as db:
        assert "1610" not in [r["number"] for r in sv.threads(db)]
    _post(client, f"{URL}/add", {"colors": "1610 x3"})
    assert _get("1610")["cones"] == 3


def test_bad_input_changes_nothing(client):
    _sign_in(client, _staff_user("mfg_admin"))
    before = _get("1801")
    for path, data in ((f"/threads/{before['id']}/count", {"cones": "-1"}), ("/needles/13", {"item_id": str(before["id"])}),
                       ("/threads/nope/count", {"cones": "1"}), ("/add", {"colors": "1610\n9999"})):
        assert client.post(URL + path, data=data, headers=H, follow_redirects=False).status_code == 303
        assert "nflash-err" in client.get(URL, headers=_FORGE_HOST).text
    assert _get("1801") == before
    with SessionLocal() as db:
        assert len(sv.threads(db)) == 12


def test_signed_out_and_cross_site_are_refused(client):
    assert client.get(URL, headers=_FORGE_HOST, follow_redirects=False).status_code != 200
    _sign_in(client, _staff_user("mfg_admin"))
    evil = {**_FORGE_HOST, "origin": "https://evil.example"}
    assert client.post(f"{URL}/add", data={"colors": "1610"}, headers=evil, follow_redirects=False).status_code == 403
