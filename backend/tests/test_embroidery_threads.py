"""Forge > Embroidery: the ZSK needle map, thread counts in the shared ledger, and who can change them."""

from __future__ import annotations

import pytest
from sqlalchemy import text

from app.database import SessionLocal
from app.embroidery import seed_shelf, seed_zsk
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
        assert o["shelf"] == []
        assert inv.balances(db, o["threads"][0]["id"])["on_hand"].startswith("4")


def test_shelf_list_adds_to_the_machine_count():
    seed_shelf.main()
    seed_shelf.main()
    with SessionLocal() as db:
        o = sv.overview(db)
    t = {r["number"]: (r["on_machine"], r["sealed"], r["open"], r["cones"]) for r in o["threads"]}
    assert len(t) == 34 and len(o["shelf"]) == 23
    assert t["1918"] == (4, 3, 1, 8)
    assert t["1901"] == (0, 4, 4, 8) and t["1803"] == (0, 4, 0, 4) and t["1841"] == (0, 0, 4, 4) and t["1801"] == (4, 0, 0, 4)
    assert o["total_cones"] == 48 + 96 and o["sealed_cones"] == 4 + 3 + 7 * 4


def test_parse_list():
    assert sv.parse_list("1801\n1842 x2, 1758 sealed\n#1971: 6\n1901 4 sealed 4 not\n1918 3 sealed, 1 open\n1734 2 not sealed") == [
        ("1801", 0, 4), ("1842", 0, 2), ("1758", 4, 0), ("1971", 0, 6), ("1901", 4, 4), ("1918", 3, 1), ("1734", 0, 2)]
    for bad in ("", "red", "9999", "1801 lots", "1801 2 3", "1801\n1801 x2"):
        with pytest.raises(ValueError):
            sv.parse_list(bad)


def test_admin_adds_counts_swaps_and_removes(client):
    _sign_in(client, _staff_user("mfg_admin"))
    _post(client, f"{URL}/add", {"colors": "1610 3 sealed 1 open\n1842 x2"}, "Celestial Blue")
    new = _get("1610")
    assert (new["cones"], new["sealed"], new["open"], new["needles"]) == (4, 3, 1, [])
    assert _get("1842")["cones"] == 6 and _get("1842")["on_machine"] == 4
    # swapping moves cones between the shelf and the needle; totals do not change
    _post(client, f"{URL}/needles/3", {"item_id": str(new["id"]), "cones": "2"}, "Needle 3 updated")
    r = _get("1610")
    assert (r["cones"], r["on_machine"], r["sealed"], r["open"]) == (4, 2, 2, 0)
    r = _get("1842")
    assert (r["cones"], r["on_machine"], r["open"], r["needles"]) == (6, 0, 6, [])
    # same color, different number of cones: the total is corrected
    _post(client, f"{URL}/needles/3", {"item_id": str(new["id"]), "cones": "1"})
    assert _get("1610")["cones"] == 3 and _get("1610")["sealed"] == 2
    _post(client, f"{URL}/threads/{new['id']}/count", {"sealed": "5", "open": "2"}, "Count saved")
    r = _get("1610")
    assert (r["cones"], r["on_machine"], r["sealed"], r["open"]) == (8, 1, 5, 2)
    _post(client, f"{URL}/threads/{new['id']}/remove", {}, "Color removed")
    with SessionLocal() as db:
        assert "1610" not in [x["number"] for x in sv.threads(db)]
    _post(client, f"{URL}/add", {"colors": "1610 x3"})
    assert _get("1610")["cones"] == 3 and _get("1610")["sealed"] == 0


def test_bad_input_changes_nothing(client):
    _sign_in(client, _staff_user("mfg_admin"))
    before, other = _get("1801"), _get("1800")
    for path, data in ((f"/threads/{before['id']}/count", {"sealed": "-1", "open": "0"}), ("/needles/13", {"item_id": str(before["id"])}),
                       ("/threads/nope/count", {"sealed": "1", "open": "1"}), ("/add", {"colors": "1610\n9999"}),
                       ("/needles/1", {"item_id": str(other["id"]), "cones": "4"})):
        assert client.post(URL + path, data=data, headers=H, follow_redirects=False).status_code == 303
        assert "nflash-err" in client.get(URL, headers=_FORGE_HOST).text
    assert _get("1801") == before and _get("1800") == other
    with SessionLocal() as db:
        assert len(sv.threads(db)) == 12


def test_signed_out_and_cross_site_are_refused(client):
    assert client.get(URL, headers=_FORGE_HOST, follow_redirects=False).status_code != 200
    _sign_in(client, _staff_user("mfg_admin"))
    evil = {**_FORGE_HOST, "origin": "https://evil.example"}
    assert client.post(f"{URL}/add", data={"colors": "1610"}, headers=evil, follow_redirects=False).status_code == 403
