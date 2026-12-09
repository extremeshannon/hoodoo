"""Decoration pricing that staff edit in Forge (Pricing page). The storefront shows it read-only.

Saved as store_settings["decoration_pricing"], a full copy of data/decoration-pricing.json with the staff's numbers.
"""

from __future__ import annotations

import copy
from decimal import Decimal, InvalidOperation
from typing import Any

from sqlalchemy.orm import Session

from app.decoration import clear_pricing_cache, load_pricing
from app.storefront_models import StoreSetting

KEY = "decoration_pricing"

SCALARS = {
    "embroidery": [("digitizingFirst", "Digitizing, first location ($)"), ("digitizingAdditional", "Digitizing, each extra location ($)"),
                   ("digitizingTextOnly", "Digitizing, text only ($)"), ("minStitchesBilled", "Minimum stitches billed"),
                   ("oversizedQuoteAt", "Quote by hand at (stitches)"), ("extraLocationFactor", "Extra location factor (× per-piece)")],
    "screenPrint": [("screenFeePerColor", "Screen fee per color ($)"), ("screenFeeWaivedAtQty", "Screen fee waived at quantity"),
                    ("extraLocationFactor", "Extra location factor (× per-piece)")],
    "dyeSub": [("setup", "Setup fee ($)")],
}


class PricingError(ValueError):
    pass


def current(db: Session) -> dict[str, Any]:
    row = db.get(StoreSetting, KEY)
    return copy.deepcopy(row.value) if row else copy.deepcopy(load_pricing())


def editor(db: Session) -> dict[str, Any]:
    p = current(db)
    tiers = [str(t) for t in p["meta"]["qtyTiers"]]
    tl = p["meta"].get("qtyTierLabels") or {}
    emb, sp, ds = p["embroidery"], p["screenPrint"], p["dyeSub"]
    sections = [
        {"key": "embroidery", "title": "Embroidery", "tables": [
            {"path": "embroidery.perPiece", "title": "Per piece by stitch count", "rows": [(b["id"], b["label"]) for b in emb["stitchBands"]], "data": emb["perPiece"]},
            {"path": "embroidery.hatHoop", "title": "Hat hoop add-on (per piece)", "rows": [("", "Hat hoop")], "data": {"": emb["hatHoop"]}},
            {"path": "embroidery.individualName", "title": "Individual names (per piece)", "rows": [("", "Name")], "data": {"": emb["individualName"]}},
        ]},
        {"key": "screenPrint", "title": "Screen printing", "tables": [
            {"path": "screenPrint.perPiece", "title": "Per piece by ink colors", "rows": [(b["id"], b["label"]) for b in sp["colorBands"]], "data": sp["perPiece"]},
        ]},
        {"key": "dyeSub", "title": "Dye sublimation", "tables": [
            {"path": "dyeSub.perPiece", "title": "Per piece", "rows": [("", "Per piece")], "data": {"": ds["perPiece"]}},
        ]},
    ]
    for s in sections:
        s["scalars"] = [(f"{s['key']}.{k}", label, p[s["key"]].get(k, "")) for k, label in SCALARS[s["key"]]]
    return {"PRICING": sections, "TIERS": tiers, "TIER_LABELS": {t: tl.get(t, t) for t in tiers},
            "WARNINGS": warnings(p), "DISCLAIMER": p["meta"].get("disclaimer", ""), "SAVED": db.get(StoreSetting, KEY) is not None}


def _num(raw: str, where: str) -> float:
    raw = (raw or "").strip().replace("$", "").replace(",", "")
    try:
        v = Decimal(raw)
    except InvalidOperation as e:
        raise PricingError(f"{where}: enter a number") from e
    if v < 0:
        raise PricingError(f"{where}: can't be negative")
    return float(v)


def apply_form(db: Session, form: dict[str, Any], user_id) -> list[str]:
    p = current(db)
    for name, raw in form.items():
        if not name.startswith("p:"):
            continue
        path = name[2:].split(".")
        node: Any = p
        for part in path[:-1]:
            if part == "":
                continue
            if not isinstance(node, dict) or part not in node:
                raise PricingError(f"Unknown price field {name[2:]}")
            node = node[part]
        last = path[-1]
        if not isinstance(node, dict) or last not in node:
            raise PricingError(f"Unknown price field {name[2:]}")
        node[last] = _num(str(raw), name[2:].replace(".", " ").strip())
    if "disclaimer" in form:
        p["meta"]["disclaimer"] = str(form["disclaimer"]).strip()[:600]
    row = db.get(StoreSetting, KEY) or StoreSetting(key=KEY)
    row.value, row.updated_by = p, user_id
    db.add(row)
    db.commit()
    clear_pricing_cache()
    return warnings(p)


def warnings(p: dict[str, Any]) -> list[str]:
    out: list[str] = []
    tiers = [str(t) for t in p["meta"]["qtyTiers"]]
    tl = p["meta"].get("qtyTierLabels") or {}

    def ordered(title: str, bands: list[dict], table: dict) -> None:
        for prev, band in zip(bands, bands[1:]):
            for t in tiers:
                a, b = table[prev["id"]][t], table[band["id"]][t]
                if b < a:
                    out.append(f"{title}: {band['label']} at {tl.get(t, t)} (${b:.2f}) is cheaper than {prev['label']} (${a:.2f}).")

    def falling(title: str, row: dict) -> None:
        for a, b in zip(tiers, tiers[1:]):
            if row[b] > row[a]:
                out.append(f"{title}: price goes up at {tl.get(b, b)}.")

    ordered("Embroidery", p["embroidery"]["stitchBands"], p["embroidery"]["perPiece"])
    ordered("Screen print", p["screenPrint"]["colorBands"], p["screenPrint"]["perPiece"])
    for b in p["embroidery"]["stitchBands"]:
        falling("Embroidery " + b["label"], p["embroidery"]["perPiece"][b["id"]])
    for b in p["screenPrint"]["colorBands"]:
        falling("Screen print " + b["label"], p["screenPrint"]["perPiece"][b["id"]])
    falling("Dye sublimation", p["dyeSub"]["perPiece"])
    return out
