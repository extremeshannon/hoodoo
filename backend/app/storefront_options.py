"""Product options (sizes, colors, cuts...) edited on the Forge product page.

Options and values live in the existing mfg_product_options / mfg_product_option_values tables, so variants,
the store listing (option price changes) and orders all read the same records. Every change is audited.
"""

from __future__ import annotations

import re
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.mfg.models import MfgProduct, MfgProductAudit, MfgProductOption, MfgProductOptionValue, MfgVariantOptionValue

ADULT_SIZES = [("XS", "XS"), ("S", "S"), ("M", "M"), ("L", "L"), ("XL", "XL"), ("2XL", "2XL"), ("3XL", "3XL"), ("4XL", "4XL"), ("5XL", "5XL")]
YOUTH_SIZES = [("YXS", "Youth XS (7–8)"), ("YS", "Youth S (10)"), ("YM", "Youth M (12)"), ("YL", "Youth L (14–16)"), ("YXL", "Youth XL (18–20)")]
PRESETS = {"adult": ("Adult sizes XS–5XL", ADULT_SIZES), "youth": ("Youth sizes YXS–YXL", YOUTH_SIZES)}


class OptionError(ValueError):
    pass


def _audit(db: Session, product: MfgProduct, actor_id, action: str, detail: dict) -> None:
    db.add(MfgProductAudit(product_id=product.id, actor_id=actor_id, action=action, detail=detail))


def code_from(text: str) -> str:
    code = re.sub(r"[^A-Za-z0-9]+", "-", (text or "").strip()).strip("-").upper()[:40]
    if not code:
        raise OptionError("Enter a name")
    return code


def _option(db: Session, product: MfgProduct, code: str) -> MfgProductOption:
    row = db.scalar(select(MfgProductOption).where(MfgProductOption.product_id == product.id, func.upper(MfgProductOption.code) == code.upper()))
    if row is None:
        raise OptionError("Option not found")
    return row


def _value(db: Session, option: MfgProductOption, code: str) -> MfgProductOptionValue:
    row = db.scalar(select(MfgProductOptionValue).where(MfgProductOptionValue.option_id == option.id, func.upper(MfgProductOptionValue.code) == code.upper()))
    if row is None:
        raise OptionError("Value not found")
    return row


def editor(db: Session, product: MfgProduct) -> dict[str, Any]:
    from app.mfg.models import MfgProductSizing

    opts = []
    for o in sorted(product.options, key=lambda x: (x.sort_order, x.name)):
        used = set(db.scalars(select(MfgVariantOptionValue.option_value_id).where(MfgVariantOptionValue.option_id == o.id)).all())
        opts.append({"code": o.code, "name": o.name,
                     "vals": [{"code": v.code, "label": v.label, "used": v.id in used} for v in sorted(o.values, key=lambda v: (v.sort_order, v.label))],
                     "used": bool(used)})
    chart = db.get(MfgProductSizing, product.id)
    presets = [(k, v[0]) for k, v in PRESETS.items()]
    if chart is not None and chart.sizes:
        presets.insert(0, ("chart", f"This product's sizing chart ({', '.join(map(str, chart.sizes))})"))
    return {"options": opts, "presets": presets}


def add_option(db: Session, product: MfgProduct, name: str, actor_id) -> MfgProductOption:
    name = (name or "").strip()[:80]
    code = code_from(name)
    if db.scalar(select(MfgProductOption.id).where(MfgProductOption.product_id == product.id, func.upper(MfgProductOption.code) == code)):
        raise OptionError(f"{product.code} already has a {name} option")
    nxt = (db.scalar(select(func.max(MfgProductOption.sort_order)).where(MfgProductOption.product_id == product.id)) or 0) + 1
    row = MfgProductOption(product_id=product.id, code=code, name=name, sort_order=nxt)
    db.add(row)
    _audit(db, product, actor_id, "option_added", {"code": code, "name": name})
    db.commit()
    return row


def add_values(db: Session, product: MfgProduct, option_code: str, labels: list[tuple[str, str]], actor_id) -> int:
    """labels: [(code, label)]. Values already on the option are skipped. Returns how many were added."""
    opt = _option(db, product, option_code)
    have = {v.code.upper() for v in opt.values}
    nxt = max([v.sort_order for v in opt.values] or [0]) + 1
    added = 0
    for code, label in labels:
        code = code_from(code or label)
        label = (label or "").strip()[:80]
        if not label or code in have:
            continue
        db.add(MfgProductOptionValue(option_id=opt.id, code=code, label=label, sort_order=nxt))
        have.add(code)
        nxt += 1
        added += 1
    if added:
        _audit(db, product, actor_id, "option_values_added", {"option": opt.code, "count": added})
    db.commit()
    return added


def apply_preset(db: Session, product: MfgProduct, preset: str, actor_id) -> str:
    from app.mfg.models import MfgProductSizing

    if preset == "chart":
        chart = db.get(MfgProductSizing, product.id)
        if chart is None or not chart.sizes:
            raise OptionError("This product has no sizing chart")
        sizes = [(str(s), str(s)) for s in chart.sizes]
        title = "sizing chart"
    elif preset in PRESETS:
        title, sizes = PRESETS[preset][0], PRESETS[preset][1]
    else:
        raise OptionError("Unknown size set")
    if not db.scalar(select(MfgProductOption.id).where(MfgProductOption.product_id == product.id, func.upper(MfgProductOption.code) == "SIZE")):
        add_option(db, product, "Size", actor_id)
    n = add_values(db, product, "SIZE", sizes, actor_id)
    return f"Added {n} size{'s' if n != 1 else ''} from {title}" if n else "Those sizes are already on this product"


def move_value(db: Session, product: MfgProduct, option_code: str, value_code: str, direction: str, actor_id) -> None:
    opt = _option(db, product, option_code)
    vals = sorted(opt.values, key=lambda v: (v.sort_order, v.label))
    i = next((i for i, v in enumerate(vals) if v.code.upper() == value_code.upper()), None)
    if i is None:
        raise OptionError("Value not found")
    j = i - 1 if direction == "up" else i + 1
    if 0 <= j < len(vals):
        vals[i], vals[j] = vals[j], vals[i]
        for n, v in enumerate(vals, 1):
            v.sort_order = n
        _audit(db, product, actor_id, "option_values_reordered", {"option": opt.code})
    db.commit()


def move_option(db: Session, product: MfgProduct, option_code: str, direction: str, actor_id) -> None:
    opts = sorted(product.options, key=lambda o: (o.sort_order, o.name))
    i = next((i for i, o in enumerate(opts) if o.code.upper() == option_code.upper()), None)
    if i is None:
        raise OptionError("Option not found")
    j = i - 1 if direction == "up" else i + 1
    if 0 <= j < len(opts):
        opts[i], opts[j] = opts[j], opts[i]
        for n, o in enumerate(opts, 1):
            o.sort_order = n
        _audit(db, product, actor_id, "options_reordered", {})
    db.commit()


def rename_value(db: Session, product: MfgProduct, option_code: str, value_code: str, label: str, actor_id) -> None:
    opt = _option(db, product, option_code)
    v = _value(db, opt, value_code)
    label = (label or "").strip()[:80]
    if not label:
        raise OptionError("Enter a label")
    v.label = label
    _audit(db, product, actor_id, "option_value_renamed", {"option": opt.code, "code": v.code, "label": label})
    db.commit()


def delete_value(db: Session, product: MfgProduct, option_code: str, value_code: str, actor_id) -> None:
    opt = _option(db, product, option_code)
    v = _value(db, opt, value_code)
    if db.scalar(select(MfgVariantOptionValue.variant_id).where(MfgVariantOptionValue.option_value_id == v.id).limit(1)):
        raise OptionError(f"{v.label} is used by a variant. Remove it from the variant first.")
    db.delete(v)
    _drop_price(db, product, opt.code, v.code)
    _audit(db, product, actor_id, "option_value_removed", {"option": opt.code, "code": v.code})
    db.commit()


def delete_option(db: Session, product: MfgProduct, option_code: str, actor_id) -> None:
    opt = _option(db, product, option_code)
    if db.scalar(select(MfgVariantOptionValue.variant_id).where(MfgVariantOptionValue.option_id == opt.id).limit(1)):
        raise OptionError(f"{opt.name} is used by variants. Remove it from the variants first.")
    _drop_price(db, product, opt.code, None)
    db.delete(opt)
    _audit(db, product, actor_id, "option_removed", {"code": opt.code})
    db.commit()


def _drop_price(db: Session, product: MfgProduct, option_code: str, value_code: str | None) -> None:
    from app.storefront_models import StoreListing

    listing = db.get(StoreListing, product.id)
    if listing is None or not listing.option_prices:
        return
    prices = {k: dict(v) for k, v in listing.option_prices.items()}
    if value_code is None:
        prices.pop(option_code, None)
    else:
        (prices.get(option_code) or {}).pop(value_code, None)
    listing.option_prices = prices
