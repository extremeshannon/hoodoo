"""Load legacy data/catalog.json into PostgreSQL."""

from __future__ import annotations

import json
from decimal import Decimal
from pathlib import Path

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.models import (
    Category,
    Product,
    ProductAddon,
    ProductOptionChoice,
    ProductOptionGroup,
    ProductVariant,
)

# These placeholder retail products are not real Hoodoo products.
REMOVED_SLUGS = {"upc-pro", "upc-trail", "upc-lite"}


def _catalog_products(products: list) -> list:
    return [product for product in products if product.get("id") not in REMOVED_SLUGS]


def retire_removed_products(db: Session) -> None:
    """Drop the placeholder paw covers if a seed or an old catalog put them back."""
    rows = list(db.scalars(select(Product).where(Product.slug.in_(REMOVED_SLUGS))).all())
    if not rows:
        return
    ids = [row.id for row in rows]
    variant_ids = list(db.scalars(select(ProductVariant.id).where(ProductVariant.product_id.in_(ids))).all())
    if variant_ids:
        from app.mfg.models import MfgVariantRetailLink

        db.execute(delete(MfgVariantRetailLink).where(MfgVariantRetailLink.retail_variant_id.in_(variant_ids)))
    from app.mfg.business_models import MfgRetailStockPolicy
    from app.mfg.models import MfgProductRetailLink
    from app.models import CartItem, Garment3dAsset, OrderLine

    db.execute(delete(MfgProductRetailLink).where(MfgProductRetailLink.retail_product_id.in_(ids)))
    db.execute(delete(MfgRetailStockPolicy).where(MfgRetailStockPolicy.product_id.in_(ids)))
    db.execute(delete(CartItem).where(CartItem.product_id.in_(ids)))
    db.execute(delete(Garment3dAsset).where(Garment3dAsset.product_id.in_(ids)))
    db.execute(delete(OrderLine).where(OrderLine.product_id.in_(ids)))
    group_ids = list(db.scalars(select(ProductOptionGroup.id).where(ProductOptionGroup.product_id.in_(ids))).all())
    if group_ids:
        db.execute(delete(ProductOptionChoice).where(ProductOptionChoice.option_group_id.in_(group_ids)))
    db.execute(delete(ProductOptionGroup).where(ProductOptionGroup.product_id.in_(ids)))
    db.execute(delete(ProductAddon).where(ProductAddon.product_id.in_(ids)))
    db.execute(delete(ProductVariant).where(ProductVariant.product_id.in_(ids)))
    db.execute(delete(Product).where(Product.id.in_(ids)))
    db.commit()


def seed_from_catalog_json(db: Session, path: Path) -> None:
    data = json.loads(path.read_text(encoding="utf-8"))
    categories = data.get("categories") or []
    for ci, cat in enumerate(categories):
        c = Category(
            slug=cat["id"],
            name=cat["name"],
            subtitle=cat.get("subtitle") or None,
            description=cat.get("description") or None,
            featured=bool(cat.get("featured")),
            sort_order=ci,
        )
        db.add(c)
        db.flush()
        for pi, p in enumerate(_catalog_products(cat.get("products") or [])):
            pricing = p["pricingModel"]
            prod = Product(
                slug=p["id"],
                category_id=c.id,
                sku=p.get("sku") or p["id"].upper(),
                name=p["name"],
                summary=p.get("summary"),
                pricing_model=pricing,
                base_price=Decimal(str(p["basePrice"])) if pricing == "options" else None,
                sort_order=pi,
            )
            db.add(prod)
            db.flush()
            if pricing == "variants":
                for vi, v in enumerate(p.get("variants") or []):
                    db.add(
                        ProductVariant(
                            product_id=prod.id,
                            variant_slug=v["id"],
                            label=v["label"],
                            price=Decimal(str(v["price"])),
                            inventory=int(v.get("inventory") or 0),
                            sort_order=vi,
                        )
                    )
                for ai, a in enumerate(p.get("addons") or []):
                    db.add(
                        ProductAddon(
                            product_id=prod.id,
                            addon_key=a["id"],
                            label=a["label"],
                            price=Decimal(str(a["price"])),
                            inventory=int(a.get("inventory") or 0),
                            sort_order=ai,
                        )
                    )
            elif pricing == "options":
                for gi, g in enumerate(p.get("optionGroups") or []):
                    og = ProductOptionGroup(
                        product_id=prod.id,
                        group_key=g["id"],
                        label=g["label"],
                        required=bool(g.get("required", True)),
                        sort_order=gi,
                    )
                    db.add(og)
                    db.flush()
                    for ci2, ch in enumerate(g.get("choices") or []):
                        db.add(
                            ProductOptionChoice(
                                option_group_id=og.id,
                                choice_key=ch["id"],
                                label=ch["label"],
                                price_adjust=Decimal(str(ch.get("priceAdjust") or 0)),
                                inventory=int(ch.get("inventory") or 0),
                                sort_order=ci2,
                            )
                        )
                for ai, a in enumerate(p.get("addons") or []):
                    db.add(
                        ProductAddon(
                            product_id=prod.id,
                            addon_key=a["id"],
                            label=a["label"],
                            price=Decimal(str(a["price"])),
                            inventory=int(a.get("inventory") or 0),
                            sort_order=ai,
                        )
                    )
    db.commit()


def seed_if_empty(db: Session, catalog_path: Path) -> bool:
    n = db.scalar(select(func.count()).select_from(Category))
    if n and n > 0:
        sync_catalog_layout(db, catalog_path)
        ensure_missing_categories(db, catalog_path)
        retire_removed_products(db)
        return False
    if not catalog_path.is_file():
        return False
    seed_from_catalog_json(db, catalog_path)
    retire_removed_products(db)
    return True


def _insert_product(db: Session, category_id: int, p: dict, sort_order: int) -> None:
    pricing = p["pricingModel"]
    prod = Product(
        slug=p["id"],
        category_id=category_id,
        sku=p.get("sku") or p["id"].upper(),
        name=p["name"],
        summary=p.get("summary"),
        pricing_model=pricing,
        base_price=Decimal(str(p["basePrice"])) if pricing == "options" else None,
        sort_order=sort_order,
    )
    db.add(prod)
    db.flush()
    if pricing == "variants":
        for vi, v in enumerate(p.get("variants") or []):
            db.add(
                ProductVariant(
                    product_id=prod.id,
                    variant_slug=v["id"],
                    label=v["label"],
                    price=Decimal(str(v["price"])),
                    inventory=int(v.get("inventory") or 0),
                    sort_order=vi,
                )
            )
    elif pricing == "options":
        for gi, g in enumerate(p.get("optionGroups") or []):
            og = ProductOptionGroup(
                product_id=prod.id,
                group_key=g["id"],
                label=g["label"],
                required=bool(g.get("required", True)),
                sort_order=gi,
            )
            db.add(og)
            db.flush()
            for chi, ch in enumerate(g.get("choices") or []):
                db.add(
                    ProductOptionChoice(
                        option_group_id=og.id,
                        choice_key=ch["id"],
                        label=ch["label"],
                        price_adjust=Decimal(str(ch.get("priceAdjust") or 0)),
                        inventory=int(ch.get("inventory") or 0),
                        sort_order=chi,
                    )
                )
    for ai, a in enumerate(p.get("addons") or []):
        db.add(
            ProductAddon(
                product_id=prod.id,
                addon_key=a["id"],
                label=a["label"],
                price=Decimal(str(a["price"])),
                inventory=int(a.get("inventory") or 0),
                sort_order=ai,
            )
        )


def _insert_category_with_products(db: Session, cat: dict, sort_order: int) -> None:
    c = Category(
        slug=cat["id"],
        name=cat["name"],
        subtitle=cat.get("subtitle") or None,
        description=cat.get("description") or None,
        featured=bool(cat.get("featured")),
        sort_order=sort_order,
    )
    db.add(c)
    db.flush()
    for pi, p in enumerate(_catalog_products(cat.get("products") or [])):
        _insert_product(db, c.id, p, pi)


def ensure_missing_categories(db: Session, catalog_path: Path) -> None:
    """Insert categories/products from JSON that are not already in the DB (no wipe)."""
    if not catalog_path.is_file():
        return
    data = json.loads(catalog_path.read_text(encoding="utf-8"))
    existing = {c.slug for c in db.scalars(select(Category)).all()}
    incoming = [c for c in (data.get("categories") or []) if c.get("id") not in existing]
    start = db.scalar(select(func.count()).select_from(Category)) or 0
    for ci, cat in enumerate(incoming):
        _insert_category_with_products(db, cat, start + ci)
    # Also add new products under categories that already exist (e.g. jumpsuit SKUs).
    cats_by_slug = {c.slug: c for c in db.scalars(select(Category)).all()}
    existing_products = {p.slug for p in db.scalars(select(Product)).all()}
    for cat in data.get("categories") or []:
        db_cat = cats_by_slug.get(cat.get("id"))
        if not db_cat:
            continue
        for pi, p in enumerate(_catalog_products(cat.get("products") or [])):
            if p.get("id") in existing_products:
                continue
            _insert_product(db, db_cat.id, p, pi)
            existing_products.add(p["id"])
    db.commit()


def sync_catalog_layout(db: Session, catalog_path: Path) -> None:
    """Match live categories to catalog.json: Apparel, UPC, Skydiving jumpsuits."""
    if not catalog_path.is_file():
        return
    data = json.loads(catalog_path.read_text(encoding="utf-8"))
    desired = data.get("categories") or []
    if not desired:
        return

    cats = {c.slug: c for c in db.scalars(select(Category)).all()}

    if "ultimate-paw" in cats and "upc" not in cats:
        row = cats["ultimate-paw"]
        row.slug = "upc"
        db.flush()
        cats = {c.slug: c for c in db.scalars(select(Category)).all()}

    for i, cat in enumerate(desired):
        row = cats.get(cat["id"])
        if not row:
            row = Category(
                slug=cat["id"],
                name=cat["name"],
                subtitle=cat.get("subtitle") or None,
                description=cat.get("description") or None,
                featured=bool(cat.get("featured")),
                sort_order=i,
            )
            db.add(row)
            db.flush()
            cats[row.slug] = row
        else:
            row.name = cat["name"]
            row.subtitle = cat.get("subtitle") or None
            row.description = cat.get("description") or None
            row.featured = bool(cat.get("featured"))
            row.sort_order = i

    products = {p.slug: p for p in db.scalars(select(Product)).all()}
    for cat in desired:
        db_cat = cats.get(cat["id"])
        if not db_cat:
            continue
        for pi, pjson in enumerate(cat.get("products") or []):
            prod = products.get(pjson.get("id"))
            if not prod:
                continue
            prod.category_id = db_cat.id
            prod.sort_order = pi

    db.flush()
    keep = {c["id"] for c in desired}
    for row in list(db.scalars(select(Category)).all()):
        if row.slug in keep:
            continue
        leftover = db.scalar(select(func.count()).select_from(Product).where(Product.category_id == row.id)) or 0
        if leftover == 0:
            db.delete(row)
    db.commit()
