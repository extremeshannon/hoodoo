"""Forge > Products > Shop Guide: edit the steps customers click through, and see what each path still needs to sell."""

from __future__ import annotations

import copy
import re
import unicodedata
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Request
from fastapi.responses import RedirectResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import storefront_guide as sg
from app.database import get_db
from app.forge.north_actions import FLASH_KEY, actor
from app.forge.north_ui import render_page
from app.forge.router import reader
from app.mfg.deps import permission_codes, user_can
from app.models import User
from app.storefront_models import StoreListing, StoreSetting

router = APIRouter(prefix="/forge/shop-guide", include_in_schema=False)
DB = Annotated[Session, Depends(get_db)]
Reader = Annotated[User, Depends(reader)]
Editor = Annotated[User, Depends(actor("mfg.admin"))]
HEX = re.compile(r"^#[0-9a-fA-F]{6}$")


def _slug(text: str) -> str:
    plain = unicodedata.normalize("NFKD", text.replace("’", "").replace("'", "")).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "-", plain.lower()).strip("-")[:60]


PAGE_LINK = re.compile(r"^[a-z0-9-]+\.html(\?[\w=&-]+)?$")


def _back(request: Request, msg: str, kind: str = "ok", at: str = "") -> RedirectResponse:
    request.session[FLASH_KEY] = [kind, msg[:300]]
    return RedirectResponse("/forge/shop-guide" + (f"?open={at}#n-{at.replace('/', '--')}" if at else ""), status_code=303)


def preset_text(preset: dict[str, str]) -> str:
    return ", ".join(f"{k}={v}" for k, v in preset.items())


def parse_preset(text: str) -> dict[str, str]:
    out = {}
    for part in filter(None, (p.strip() for p in text.split(","))):
        option, eq, value = part.partition("=")
        if not eq or not option.strip() or not value.strip():
            raise ValueError(f"Write answers as OPTION=CHOICE, for example MODEL=150L. Couldn't read “{part}”.")
        out[option.strip()] = value.strip()
    return out


def styles_text(styles: dict[str, Any]) -> str:
    rows = []
    for i in styles["items"]:
        row = [" / ".join(i["pick"][d["id"]] for d in styles["dims"]), i["product"]]
        if i.get("preset"):
            row.append(preset_text(i["preset"]))
        rows.append(" | ".join(row))
    return "\n".join(rows)


def parse_styles(text: str, dims: list[dict[str, str]]) -> list[dict[str, Any]]:
    items, seen = [], set()
    for line in filter(None, (x.strip() for x in text.splitlines())):
        cols = [c.strip() for c in line.split("|")]
        picks = [p.strip() for p in cols[0].split(" / ")] if len(dims) > 1 else [cols[0]]  # "3/4" is one answer
        if len(cols) < 2 or len(picks) != len(dims) or not all(picks) or not cols[1]:
            raise ValueError(f"Write each style as {' / '.join(d['label'] for d in dims)} | product code. Couldn't read “{line}”.")
        if tuple(picks) in seen:
            raise ValueError(f"“{cols[0]}” is listed twice.")
        seen.add(tuple(picks))
        item = {"pick": dict(zip((d["id"] for d in dims), picks)), "product": cols[1]}
        if len(cols) > 2 and cols[2]:
            item["preset"] = parse_preset(cols[2])
        items.append(item)
    if not items:
        raise ValueError("Keep at least one style.")
    return items


def parse_colors(text: str, old: list[list[str]]) -> list[list[str]]:
    """One color per line: name then #hex. A color keeps its id when its name stays."""
    ids = {c[1].lower(): c[0] for c in old}
    out, seen = [], set()
    for line in filter(None, (x.strip() for x in text.splitlines())):
        name, _, hexa = line.rpartition(" ")
        name = name.strip(" ,|")
        if not name or not HEX.match(hexa):
            raise ValueError(f"Write each color as a name then its screen color, for example Royal blue #1f55b5. Couldn't read “{line}”.")
        cid = ids.get(name.lower()) or _slug(name)
        if cid in seen:
            raise ValueError(f"{name} is listed twice.")
        seen.add(cid)
        out.append([cid, name, hexa.lower()])
    if not out:
        raise ValueError("Keep at least one color.")
    return out


def _known(db: Session, codes: list[str]) -> None:
    from app.mfg.models import MfgProduct

    have = set(db.scalars(select(MfgProduct.code).where(MfgProduct.code.in_(codes))))
    gone = [c for c in codes if c not in have]
    if gone:
        raise ValueError(f"There is no product {gone[0]} in Forge. Use the code from the product's page.")


@router.get("")
def index(request: Request, db: DB, user: Reader):
    from app.mfg.models import MfgProduct

    guide = sg.load(db)
    shown = sg.build(db, True)
    rows: list[dict[str, Any]] = []

    def walk(raw, live, depth, line):
        for i, (n, v) in enumerate(zip(raw, live)):
            # Each landing page, and each thing under it, opens on its own. Showing every aircraft at once is far too long.
            head = depth == 0 or not line
            top = line or v["path"]
            leaf = v.get("leaf")
            missing = []
            for item in (leaf or {}).get("items", []):
                pick = " / ".join(item["pick"].values())
                missing += [(f"{pick}: " if pick else "") + m for m in item["missing"]]
            # Say a problem once when every style has it.
            if leaf and len(leaf["items"]) > 1:
                counts: dict[str, int] = {}
                for item in leaf["items"]:
                    for m in item["missing"]:
                        counts[m] = counts.get(m, 0) + 1
                missing = [f"{m} ({c} of {len(leaf['items'])} styles)" if c < len(leaf["items"]) else m for m, c in counts.items()]
            rows.append({"raw": n, "head": head, "path": v["path"], "depth": depth, "line": top, "leaf": bool(leaf), "sale": v["sale"], "from": v.get("from"), "missing": missing,
                         "stage": v.get("stage") or "", "first": i == 0, "last": i == len(raw) - 1, "preset": preset_text(n.get("preset") or {}), "styles": styles_text(n["styles"]) if n.get("styles") else "",
                         "dims": " / ".join(d["label"] for d in (n.get("styles") or {}).get("dims", [])), "codes": [x["product"] for x in sg.leaf_items(n) if x["product"]] if leaf else []})
            walk(n.get("children") or [], v.get("children") or [], depth + 1, "" if n.get("landing") else top)

    walk(guide["lines"], shown["lines"], 0, "")
    for r in rows:
        under = [x for x in rows if x["leaf"] and (x["path"] + "/").startswith(r["path"] + "/")] if r["head"] else []
        r["n"], r["n_sale"], r["asks"] = len(under), sum(x["sale"] for x in under), any(x["stage"] for x in under)
    open_path = sg.full_path(guide, request.query_params.get("open") or "")
    open_line = next((r["line"] for r in rows if r["path"] == open_path), "")
    used = sg.codes(guide)
    outside = db.execute(select(MfgProduct.code, MfgProduct.name).join(StoreListing, StoreListing.product_id == MfgProduct.id)
                         .where(StoreListing.in_store.is_(True), MfgProduct.code.not_in(used)).order_by(MfgProduct.name)).all()
    saved = db.get(StoreSetting, sg.KEY)
    leaves = [r for r in rows if r["leaf"]]
    return render_page(request, "shop_guide", active="products", user=user, ctx={
        "title": "Shop Guide", "ROWS": rows, "PALETTES": guide["palettes"], "OUTSIDE": outside, "OPEN": open_path, "OPEN_LINE": open_line,
        "STAGES": sg.STAGES, "STAGE_TEXT": sg.STAGE_TEXT | (guide.get("stage_text") or {}), "N_ASK": sum(bool(r["stage"]) for r in leaves), "N_PATHS": len(leaves), "N_SALE": sum(r["sale"] for r in leaves), "CAN_UNDO": bool(saved and (saved.value or {}).get("previous")),
        "CODES": db.execute(select(MfgProduct.code, MfgProduct.name).where(MfgProduct.status != "archived").order_by(MfgProduct.code)).all(),
        "CAN_EDIT": user_can(permission_codes(db, user.id), "mfg.admin")})


@router.post("/step")
async def save_step(request: Request, db: DB, user: Editor):
    f = await request.form()
    path = str(f.get("path") or "")
    guide = sg.load(db)
    _, node = sg.find(guide, path)
    if node is None:
        return _back(request, "That step isn't there any more. Nothing was changed.", "err")
    try:
        title = str(f.get("title") or "").strip()[:80]
        if not title:
            raise ValueError("A step needs a name.")
        node["title"] = title
        node["blurb"] = str(f.get("blurb") or "").strip()[:120]
        if "prompt" in f:
            node["prompt"] = str(f.get("prompt") or "").strip()[:80]
        if "hint" in f:
            node["hint"] = str(f.get("hint") or "").strip()[:160]
        if node.get("landing") and "intro" in f:
            node["intro"] = str(f.get("intro") or "").strip()[:400]
        if node.get("link"):
            link = str(f.get("link") or "").strip()
            if not PAGE_LINK.match(link):
                raise ValueError("Write the store page's address, for example paw-covers.html.")
            node["link"] = link
        if f.get("hidden"):
            node["hidden"] = True
        else:
            node.pop("hidden", None)
        leaf = sg.is_leaf(node)
        if leaf:
            stage = str(f.get("stage") or "")
            if stage in sg.STAGES:
                node["stage"] = stage
            else:
                node.pop("stage", None)
        if node.get("styles"):
            items = parse_styles(str(f.get("styles") or ""), node["styles"]["dims"])
            _known(db, [i["product"] for i in items])
            node["styles"]["items"] = items
        elif leaf:
            code = str(f.get("product") or "").strip()
            if code or not node.get("stage"):
                if not code:
                    raise ValueError("Pick the Forge product, or mark it No pattern yet.")
                _known(db, [code])
            node["product"], node["preset"] = code, parse_preset(str(f.get("preset") or ""))
    except ValueError as e:
        return _back(request, str(e), "err", path)
    sg.save(db, guide, user.id)
    return _back(request, f"Saved {title}.", at=path)


@router.post("/add")
async def add_step(request: Request, db: DB, user: Editor):
    """A new choice beside or under an existing one. It copies the 3D view of the choice next to it."""
    f = await request.form()
    path = str(f.get("path") or "")
    guide = sg.load(db)
    _, parent = sg.find(guide, path)
    if parent is None or sg.is_leaf(parent) or parent.get("link"):
        return _back(request, "Pick the step the new choice goes under.", "err")
    try:
        title, code, stage = str(f.get("title") or "").strip()[:80], str(f.get("product") or "").strip(), str(f.get("stage") or "")
        slug = _slug(title)
        if not slug:
            raise ValueError("Give the new choice a name.")
        kids = parent.setdefault("children", [])
        if any(k["slug"] == slug for k in kids):
            raise ValueError(f"There is already a choice called {title} here.")
        like = next((k for k in kids if sg.is_leaf(k)), None) or {}
        node: dict[str, Any] = {"slug": slug, "title": title}
        if code:
            _known(db, [code])
            node |= {"product": code, "preset": parse_preset(str(f.get("preset") or ""))}
            if "scene" in like:
                node["scene"] = copy.deepcopy(like["scene"])
        elif stage in sg.STAGES:
            pass
        else:
            node |= {"prompt": "Which one?", "children": []}
        if stage in sg.STAGES:
            node["stage"] = stage
        kids.append(node)
    except ValueError as e:
        return _back(request, str(e), "err", path)
    sg.save(db, guide, user.id)
    return _back(request, f"Added {title}." + ("" if code or stage in sg.STAGES else " Customers won't see it until something under it is for sale."), at=f"{path}/{slug}")


def add_many(level: list[dict[str, Any]], text: str) -> int:
    """One per line, "Group > Model" or just "Model". Each new one is marked No pattern yet. Ones already there are left alone."""
    rows = [[p.strip()[:80] for p in line.split(">") if p.strip()] for line in text.splitlines() if line.strip()]
    if len(rows) > 400:
        raise ValueError("Add up to 400 at a time.")
    n = 0
    for parts in rows:
        if not parts or len(parts) > 3 or not all(_slug(p) for p in parts):
            raise ValueError(f"Write each line as Group > Model. Couldn't read “{' > '.join(parts)}”.")
        here = level
        for i, title in enumerate(parts):
            node = next((k for k in here if k["slug"] == _slug(title) or k["title"].lower() == title.lower()), None)
            last = i == len(parts) - 1
            if node is None:
                node = {"slug": _slug(title), "title": title} | ({"stage": "measure"} if last else {"prompt": "Which model?", "children": []})
                here.append(node)
                n += last
            elif not last and sg.is_leaf(node):
                raise ValueError(f"{title} is already a product, so nothing can go under it.")
            if not last:
                here = node.setdefault("children", [])
    return n


@router.post("/add-many")
async def add_many_steps(request: Request, db: DB, user: Editor):
    f = await request.form()
    guide = sg.load(db)
    paths = [str(p) for p in f.getlist("path")]
    try:
        if not paths:
            raise ValueError("Tick at least one product type to add them to.")
        total = 0
        for path in paths:
            _, node = sg.find(guide, path)
            if node is None or sg.is_leaf(node) or node.get("link"):
                raise ValueError("That product type isn't there any more.")
            total += add_many(node.setdefault("children", []), str(f.get("names") or ""))
        if not total:
            raise ValueError("Those are all in the guide already. Nothing was added.")
    except ValueError as e:
        return _back(request, str(e), "err")
    sg.save(db, guide, user.id)
    return _back(request, f"Added {total} models marked No pattern yet.")


@router.post("/wording")
async def save_wording(request: Request, db: DB, user: Editor):
    f = await request.form()
    guide = sg.load(db)
    guide["stage_text"] = {k: str(f.get(k) or "").strip()[:500] or sg.STAGE_TEXT[k] for k in sg.STAGES}
    sg.save(db, guide, user.id)
    return _back(request, "Saved the wording.")


@router.post("/move")
async def move_step(request: Request, db: DB, user: Editor):
    f = await request.form()
    path = str(f.get("path") or "")
    guide = sg.load(db)
    level, node = sg.find(guide, path)
    if node is None:
        return _back(request, "That step isn't there any more.", "err")
    i = level.index(node)
    j = i + (-1 if f.get("dir") == "up" else 1)
    if 0 <= j < len(level):
        level[i], level[j] = level[j], level[i]
        sg.save(db, guide, user.id)
    return _back(request, f"Moved {node['title']}.", at=path)


@router.post("/remove")
async def remove_step(request: Request, db: DB, user: Editor):
    f = await request.form()
    guide = sg.load(db)
    level, node = sg.find(guide, str(f.get("path") or ""))
    if node is None:
        return _back(request, "That step isn't there any more.", "err")
    level.remove(node)
    sg.save(db, guide, user.id)
    return _back(request, f"Took {node['title']} out of the guide. The product itself is unchanged. Use Undo last change to put it back.")


@router.post("/colors")
async def save_colors(request: Request, db: DB, user: Editor):
    f = await request.form()
    guide = sg.load(db)
    p = guide["palettes"].get(str(f.get("key") or ""))
    if p is None:
        return _back(request, "That color list isn't there any more.", "err")
    try:
        p["colors"] = parse_colors(str(f.get("colors") or ""), p["colors"])
    except ValueError as e:
        return _back(request, str(e), "err")
    p["sample"] = not f.get("real")
    sg.save(db, guide, user.id)
    return _back(request, f"Saved {p['label']}: {len(p['colors'])} colors.")


@router.post("/undo")
async def undo(request: Request, db: DB, user: Editor):
    if not sg.undo(db, user.id):
        return _back(request, "There is nothing to undo.", "err")
    return _back(request, "Put the guide back to how it was before the last change. Press Undo again to go forward.")
