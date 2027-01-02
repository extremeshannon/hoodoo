"""The guided shop: what customers and staff see at each step, prices per model, and editing it in Forge."""

from __future__ import annotations

import copy
from decimal import Decimal
from uuid import uuid4

import pytest
from sqlalchemy import delete, select

from app.database import SessionLocal
from app.mfg.models import MfgProduct, MfgProductCategory, MfgProductOption, MfgProductOptionValue
from app.storefront import price_store_line
from app.storefront_guide_default import DEFAULT
from app.storefront_models import StoreListing, StoreSetting
from tests.test_forge_north_actions import H, _post
from tests.test_forge_north_live import _FORGE_HOST, _sign_in, _staff_user
from tests.test_storefront import _customer, _script_json

URL = "/forge/shop-guide"
WING = "RND-WING-COVER-C150"


MINE = (WING, "RND-COVER-BAG")


TOP = ["aircraft", "tactical", "jumpsuits", "apparel", "snow-machines"]


def _no_stages():
    guide = copy.deepcopy(DEFAULT)
    stack = list(guide["lines"])
    while stack:
        n = stack.pop()
        n.pop("stage", None)
        stack += n.get("children") or []
    return guide


@pytest.fixture(autouse=True)
def clean():
    """Start without these products or a saved guide. Copies that came with the database are set aside, then put back."""
    with SessionLocal() as db:
        for p in db.scalars(select(MfgProduct).where(MfgProduct.code.in_(MINE))):
            p.code = f"ASIDE-{p.code}"
        db.execute(delete(StoreSetting).where(StoreSetting.key == "shop_guide"))
        db.add(StoreSetting(key="shop_guide", value={"guide": _no_stages()}))  # patterns finished, so the selling rules show
        db.commit()
    yield
    with SessionLocal() as db:
        db.execute(delete(StoreSetting).where(StoreSetting.key == "shop_guide"))
        for p in db.scalars(select(MfgProduct).where(MfgProduct.code.in_(MINE))).all():
            db.execute(delete(StoreListing).where(StoreListing.product_id == p.id))
            db.delete(p)
        db.flush()
        for p in db.scalars(select(MfgProduct).where(MfgProduct.code.in_([f"ASIDE-{c}" for c in MINE]))):
            p.code = p.code.removeprefix("ASIDE-")
        db.commit()


def _product(code=WING, options=None, price="400.00", in_store=True, prices=None):
    options = {"MODEL": ["150L", "152"], "VG": ["NO", "YES"]} if options is None else options
    with SessionLocal() as db:
        cat = MfgProductCategory(code=f"SG{uuid4().hex[:6].upper()}", name="Guide test")
        db.add(cat)
        db.flush()
        p = MfgProduct(category_id=cat.id, code=code, name=f"Name of {code}", product_type="manufactured", fulfillment_type="made_to_order")
        db.add(p)
        db.flush()
        for o, vals in options.items():
            opt = MfgProductOption(product_id=p.id, code=o, name=o.title())
            db.add(opt)
            db.flush()
            db.add_all([MfgProductOptionValue(option_id=opt.id, code=v, label=v.title(), sort_order=i) for i, v in enumerate(vals)])
        db.add(StoreListing(product_id=p.id, in_store=in_store, price=Decimal(price) if price else None, section="other",
                            option_prices=prices if prices is not None else {"MODEL": {"152": "25.00"}, "VG": {"YES": "60.00"}}, addons=[]))
        db.commit()


def _guide(client, **kw):
    return _script_json(client.get("/js/shop-guide-data.js", **kw).text, "HAK_GUIDE")


def _types(data):
    """Product types with something in them, under every landing page. Links and the dog bag, which was in the store already, don't count."""
    return [k for n in data["lines"] for k in n["children"] if "link" not in k and n["slug"] != "snow-machines"]


def _at(data, path):
    level, node = data["lines"], None
    if path.split("/")[0] not in {n["slug"] for n in level}:
        level = [k for n in level for k in n.get("children") or []]
    for slug in path.split("/"):
        node = next((n for n in level if n["slug"] == slug), None)
        if node is None:
            return None
        level = node.get("children") or []
    return node


def test_public_sees_nothing_until_something_is_for_sale(client):
    assert _types(_guide(client)) == []
    _product(price=None)
    assert _types(_guide(client)) == []
    page = client.get("/shop-guide.html")
    assert page.status_code == 200 and 'id="guide"' in page.text and "js/shop-guide.js" in page.text and "Featured products" not in page.text


def test_shop_page_gets_only_the_first_step(client):
    _product()
    data = _script_json(client.get("/js/shop-guide-data.js?top=1").text, "HAK_GUIDE")
    assert [n["slug"] for n in data["lines"]] == TOP and data["lines"][0]["from"] == 400 and not any(n["children"] for n in data["lines"])
    assert 'js/shop-guide-data.js?top=1' in client.get("/shop.html").text and "?top=1" not in client.get("/shop-guide.html").text


def test_path_ends_at_the_model_with_its_own_base_price(client):
    _product()
    data = _guide(client)
    assert [n["slug"] for n in _types(data)] == ["wing-covers"] and data["lines"][0]["from"] == 400
    assert _at(data, "wing-covers/cessna-206-207") is None
    a, b = (_at(data, f"wing-covers/cessna-150-152/{m}")["leaf"]["items"][0] for m in ("150l", "152"))
    assert (a["base"], b["base"]) == (400, 425) and a["sel"] == {"MODEL": "150L"}
    assert [g["id"] for g in a["groups"]] == ["VG"]  # the model isn't asked twice
    assert _at(data, "wing-covers/cessna-150-152/152")["leaf"]["noun"] == "Wing Covers"
    assert "missing" not in a and "sample" not in str(data)
    with SessionLocal() as db:  # the order is priced the same way
        unit = price_store_line(db, WING, {"option_selections": b["sel"] | {"VG": "YES"}})[2]
    assert unit == Decimal("485.00")


def test_options_without_a_pattern_are_refused_at_checkout(client):
    from app.storefront import StorePricingError

    _product(options={"MODEL": ["150L"], "STOL": ["NONE", "SPORTSMAN"]}, prices={})
    assert _at(_guide(client), "wing-covers/cessna-150-152/150l")["leaf"]["quote_if"] == {"STOL": ["ROBERTSON", "SPORTSMAN"], "TIP": ["DROOPED"]}
    with SessionLocal() as db:
        assert price_store_line(db, WING, {"option_selections": {"MODEL": "150L", "STOL": "NONE"}})[2] == 400
        with pytest.raises(StorePricingError, match="needs a quote"):
            price_store_line(db, WING, {"option_selections": {"MODEL": "150L", "STOL": "SPORTSMAN"}})


def test_an_extra_without_a_price_is_quote_only_until_forge_has_one(client):
    from app.storefront import StorePricingError

    def yes():
        item = _at(_guide(client), "wing-covers/cessna-150-152/152")["leaf"]["items"][0]
        return next(c for g in item["groups"] if g["id"] == "VG" for c in g["choices"] if c["id"] == "YES")

    _product(prices={"VG": {"YES": "0.00"}})
    assert yes()["quote"] is True
    with SessionLocal() as db:
        assert price_store_line(db, WING, {"option_selections": {"MODEL": "152", "VG": "NO"}})[2] == 400
        with pytest.raises(StorePricingError, match="needs a quote"):
            price_store_line(db, WING, {"option_selections": {"MODEL": "152", "VG": "YES"}})
        listing = db.scalar(select(StoreListing).join(MfgProduct, MfgProduct.id == StoreListing.product_id).where(MfgProduct.code == WING))
        listing.option_prices = {"VG": {"YES": "60.00"}}
        db.commit()
        assert price_store_line(db, WING, {"option_selections": {"MODEL": "152", "VG": "YES"}})[2] == 460
    assert "quote" not in yes()


def test_product_page_and_staff_preview_flag_the_same_choices_as_checkout(client):
    from app.forge.north_live import product_by_code
    from app.storefront import storefront_catalog
    from app.storefront_preview import preview_catalog

    def flagged(data):
        entry = next(p for p in data["products"] if p["id"] == WING)
        return {(g["id"], c["id"]) for g in entry["groups"] for c in g["choices"] if c.get("quote")}

    want = {("MODEL", "150L"), ("STOL", "ROBERTSON"), ("TIP", "DROOPED"), ("VG", "YES")}
    _default_guide()  # 150L is still in testing there
    _product(options={"MODEL": ["150L", "OTHER"], "STOL": ["NONE", "ROBERTSON"], "TIP": ["STANDARD", "DROOPED"], "VG": ["NO", "YES"]}, prices={})
    with SessionLocal() as db:
        assert flagged(storefront_catalog(db)) == want
        listing = db.scalar(select(StoreListing).join(MfgProduct, MfgProduct.id == StoreListing.product_id).where(MfgProduct.code == WING))
        listing.in_store = False
        listing.option_prices = {"VG": {"YES": "60.00"}}
        db.commit()
        assert flagged(preview_catalog(db, product_by_code(db, WING))) == want - {("VG", "YES")}


def test_cover_product_pages_offer_the_guide_colors(client):
    from app.forge.north_live import product_by_code
    from app.storefront import storefront_catalog
    from app.storefront_preview import missing_for_customer

    _product()
    with SessionLocal() as db:
        p = next(p for p in storefront_catalog(db)["products"] if p["id"] == WING)
        assert [(c["zone"], c["default"]) for c in p["colors"]] == [("main", "black"), ("tips", "black")]
        assert p["colors"][0]["colors"] and p["guide"] == "shop-guide.html?p=aircraft/wing-covers/cessna-150-152"
        assert any("colors are examples" in m for m in missing_for_customer(db, product_by_code(db, WING)))


def test_landing_pages_always_show_and_are_edited_in_forge(client):
    data = _guide(client)
    assert [n["slug"] for n in data["lines"]] == TOP and all(n["landing"] and n["intro"] for n in data["lines"])
    assert next(n for n in data["lines"] if n["slug"] == "snow-machines")["children"][0]["link"] == "paw-covers.html"
    _sign_in(client, _staff_user("mfg_admin"))
    page = client.get(f"{URL}?open=aircraft", headers=_FORGE_HOST).text
    assert "Text on its landing page" in page and "open=aircraft/wing-covers" in page and "Cessna 150L" not in page
    _post(client, f"{URL}/step", {"path": "aircraft", "title": "Aircraft", "prompt": "What needs a cover?", "intro": "Hello pilots."}, "Saved Aircraft")
    paw = "snow-machines/ultimate-paw-covers"
    bad = client.post(f"{URL}/step", data={"path": paw, "title": "Paw Covers", "link": "https://evil.example"}, headers=H, follow_redirects=False)
    assert "store page" in client.get(bad.headers["location"], headers=_FORGE_HOST).text
    _post(client, f"{URL}/step", {"path": paw, "title": "Paw Covers", "link": "paw-covers.html"}, "Saved Paw Covers")
    client.cookies.clear()
    data = _guide(client)
    assert data["lines"][0]["intro"] == "Hello pilots." and _at(data, paw)["title"] == "Paw Covers"
    _sign_in(client, _staff_user("mfg_admin"))
    _post(client, f"{URL}/step", {"path": "tactical", "title": "Tactical", "hidden": "1"}, "Saved Tactical")
    client.cookies.clear()
    assert [n["slug"] for n in _guide(client)["lines"]] == [t for t in TOP if t != "tactical"]


def test_unlisted_or_unfinished_products_stay_hidden_but_staff_see_why(client):
    _product(options={"SET": ["A", "B"]}, in_store=False)
    assert _types(_guide(client)) == []
    _, h = _customer(client)
    assert _types(_guide(client, headers=h)) == []
    client.cookies.clear()
    _sign_in(client, _staff_user())
    data = _guide(client, headers=_FORGE_HOST)
    item = _at(data, "wing-covers/cessna-150-152/150l")["leaf"]["items"][0]
    assert data["staff"] and not item["sale"] and item["groups"] == []
    text = " ".join(item["missing"])
    assert "Not turned on in the store" in text and "MODEL" in text and "SET" in text
    assert [n["slug"] for n in data["lines"]] == TOP
    assert [n["slug"] for n in data["lines"][0]["children"]] == ["wing-covers", "cowl-covers", "windscreen-covers", "tail-covers", "other-covers"]
    assert [n["slug"] for n in _at(data, "other-covers")["children"]] == ["float-covers", "spinner-covers", "prop-covers", "tire-covers", "spoiler-strips"]
    assert [n["slug"] for n in data["lines"][1]["children"]] == ["plate-carriers", "seat-covers"]


def test_missing_option_is_never_sold_as_the_wrong_model(client):
    _product(options={"VG": ["NO", "YES"]})
    assert _types(_guide(client)) == []


def test_accessory_offered_only_when_it_is_for_sale(client):
    _product()
    _product("RND-COVER-BAG", options={}, price="30.00", in_store=False)
    leaf = _at(_guide(client), "wing-covers/cessna-150-152/150l")["leaf"]
    assert leaf["accessories"] == []
    with SessionLocal() as db:
        p = db.scalar(select(MfgProduct).where(MfgProduct.code == "RND-COVER-BAG"))
        db.get(StoreListing, p.id).in_store = True
        db.commit()
    leaf = _at(_guide(client), "wing-covers/cessna-150-152/150l")["leaf"]
    assert [a["product"] for a in leaf["accessories"]] == ["RND-COVER-BAG"]


def test_maintenance_covers_the_guide(client):
    from app import storefront_mode

    _product()
    with SessionLocal() as db:
        storefront_mode.save(db, True, "Back soon.", None)
    try:
        assert client.get("/shop-guide.html").status_code == 503
        assert client.get("/api/store/guide").json()["lines"] == []
        _sign_in(client, _staff_user())
        assert client.get("/shop-guide.html", headers=_FORGE_HOST).status_code == 200
    finally:
        with SessionLocal() as db:
            storefront_mode.save(db, False, "", None)
    assert _types(client.get("/api/store/guide").json())[0]["slug"] == "wing-covers"


def test_editing_needs_permission_and_other_sites_are_refused(client):
    assert client.get(URL, headers=_FORGE_HOST, follow_redirects=False).status_code != 200
    _sign_in(client, _staff_user())
    page = client.get(f"{URL}?open=wing-covers", headers=_FORGE_HOST)
    assert page.status_code == 200 and "Cessna 150L" in page.text and 'action="/forge/shop-guide/step"' not in page.text
    data = {"path": "wing-covers", "title": "X"}
    assert client.post(f"{URL}/step", data=data, headers=H, follow_redirects=False).status_code in (302, 303, 401, 403, 404)
    client.cookies.clear()
    _sign_in(client, _staff_user("mfg_admin"))
    assert client.post(f"{URL}/step", data=data, headers={**H, "origin": "https://evil.example"}, follow_redirects=False).status_code == 403
    client.cookies.clear()
    _product()
    assert _at(_guide(client), "wing-covers")["title"] == "Wing Covers"


def test_edit_add_move_hide_remove_undo(client):
    _product()
    _sign_in(client, _staff_user("mfg_admin"))

    def public():
        with SessionLocal() as db:
            from app.storefront_guide import build

            return build(db, False)

    series = "wing-covers/cessna-150-152"
    _post(client, f"{URL}/step", {"path": series, "title": "150 and 152", "blurb": "", "prompt": "Which one?"}, "Saved 150 and 152")
    assert _at(public(), series)["title"] == "150 and 152"
    _post(client, f"{URL}/add", {"path": series, "title": "Cessna 152 II", "product": WING, "preset": "model=152"}, "Added Cessna 152 II")
    new = _at(public(), f"{series}/cessna-152-ii")
    assert new["leaf"]["items"][0]["base"] == 425 and new["leaf"]["scene"]["kind"] == "plane"
    for _ in range(2):  # past the 150M, which this product has no choice for
        _post(client, f"{URL}/move", {"path": f"{series}/152", "dir": "up"}, "Moved")
    assert [n["slug"] for n in _at(public(), series)["children"]][:2] == ["152", "150l"]
    _post(client, f"{URL}/step", {"path": f"{series}/152", "title": "Cessna 152", "product": WING, "preset": "MODEL=152", "hidden": "1"}, "Hidden")
    assert _at(public(), f"{series}/152") is None
    _post(client, f"{URL}/remove", {"path": "wing-covers"}, "Took Wing Covers out")
    assert _types(public()) == []
    _post(client, f"{URL}/undo", {}, "Put the guide back")
    assert _at(public(), f"{series}/cessna-152-ii")


def test_bad_edits_change_nothing(client):
    _sign_in(client, _staff_user("mfg_admin"))
    leaf = "wing-covers/cessna-150-152/150l"
    _product()
    for path, data, words in [
        ("step", {"path": leaf, "title": "A", "product": "NO-SUCH", "preset": ""}, "no product NO-SUCH"),
        ("step", {"path": leaf, "title": "A", "product": WING, "preset": "150L"}, "OPTION=CHOICE"),
        ("step", {"path": leaf, "title": " ", "product": WING, "preset": ""}, "needs a name"),
        ("step", {"path": "nope", "title": "A"}, "there any more"),
        ("add", {"path": leaf, "title": "A"}, "goes under"),
        ("colors", {"key": "cover", "colors": "Red red"}, "screen color"),
    ]:
        r = client.post(f"{URL}/{path}", data=data, headers=H, follow_redirects=False)
        assert r.status_code == 303
        assert words in client.get(r.headers["location"], headers=_FORGE_HOST).text, words
    with SessionLocal() as db:
        assert db.get(StoreSetting, "shop_guide").value == {"guide": _no_stages()}


def test_styles_and_colors_round_trip(client):
    from app.storefront_guide_pages import parse_colors, parse_styles, styles_text

    n = 0
    stack = list(DEFAULT["lines"])
    while stack:
        node = stack.pop()
        stack += node.get("children") or []
        if node.get("styles"):
            n += 1
            assert parse_styles(styles_text(node["styles"]), node["styles"]["dims"]) == [
                {k: v for k, v in i.items() if v} for i in node["styles"]["items"]]
    assert n > 10
    for p in DEFAULT["palettes"].values():
        assert parse_colors("\n".join(f"{c[1]} {c[2]}" for c in p["colors"]), p["colors"]) == p["colors"]


def _default_guide():
    with SessionLocal() as db:
        db.execute(delete(StoreSetting).where(StoreSetting.key == "shop_guide"))
        db.commit()


def test_models_without_a_finished_pattern_invite_contact_and_never_sell(client):
    from app.storefront import StorePricingError

    _default_guide()
    _product()  # priced and in the store, but the pattern isn't finished
    data = _guide(client)
    a, b = (_at(data, f"wing-covers/cessna-150-152/{m}") for m in ("150l", "152"))
    assert a["stage"] == "testing" and "still fitting" in a["leaf"]["ask"]["text"]
    assert b["stage"] == "measure" and "don’t have a wing cover pattern" in b["leaf"]["ask"]["text"]
    for n in (a, b):
        assert n["leaf"]["items"] == [] and n["from"] is None and not n["sale"]
    assert "400" not in str(data["lines"][0])
    with SessionLocal() as db, pytest.raises(StorePricingError, match="needs a quote"):
        price_store_line(db, WING, {"option_selections": {"MODEL": "152", "VG": "NO"}})
    ends, stack = [], list(data["lines"][:1])
    while stack:
        n = stack.pop()
        stack += n.get("children") or []
        if "leaf" in n:
            ends.append(n)
    assert len(ends) == 4 * 211 and {n["stage"] for n in ends} == {"testing", "measure"}
    assert sorted(n["path"] for n in ends if n["stage"] == "testing") == [
        "aircraft/wing-covers/cessna-150-152/150l", "aircraft/wing-covers/cessna-206-207/p206b", "aircraft/wing-covers/cessna-206-207/u206f"]
    assert len({n["path"] for n in ends}) == len(ends)


def test_stage_wording_and_many_models_from_forge(client):
    _default_guide()
    _product()
    _sign_in(client, _staff_user("mfg_admin"))

    def public():
        with SessionLocal() as db:
            from app.storefront_guide import build

            return build(db, False)

    _post(client, f"{URL}/step", {"path": "wing-covers/cessna-150-152/152", "title": "Cessna 152", "product": WING, "preset": "MODEL=152", "stage": ""}, "For sale")
    assert _at(public(), "wing-covers/cessna-150-152/152")["from"] == 425
    names = "Test Cub\nTest 72 > 72N\nTest 72 > 72S\nCessna 150 / 152 > Cessna 150L"
    _post(client, f"{URL}/add-many", {"path": ["wing-covers", "cowl-covers"], "names": names}, "Added 6 models")
    data = public()
    cub = _at(data, "cowl-covers/test-cub")
    assert cub["stage"] == "measure" and cub["leaf"]["ask"]["text"].startswith("We don’t have a cowl cover pattern")
    assert [n["title"] for n in _at(data, "wing-covers/test-72")["children"]] == ["72N", "72S"]
    assert _at(data, "wing-covers/cessna-150-152/150l")["stage"] == "testing"  # left alone
    _post(client, f"{URL}/step", {"path": "cowl-covers/test-cub", "title": "Test Cub", "product": "", "preset": "", "stage": "testing"}, "Saved Test Cub")
    _post(client, f"{URL}/wording", {"measure": "Bring us your airplane for a {item}.", "testing": ""}, "Saved the wording")
    assert _at(public(), "wing-covers/test-72/72n")["leaf"]["ask"]["text"] == "Bring us your airplane for a wing cover."
    r = client.post(f"{URL}/step", data={"path": "cowl-covers/test-cub", "title": "Test Cub", "product": "", "stage": ""}, headers=H, follow_redirects=False)
    assert "mark it No pattern yet" in client.get(r.headers["location"], headers=_FORGE_HOST).text
