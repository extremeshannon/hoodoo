"""Content and review storage for the Maintenance Development Center.

Checklist and requirement documents are structured JSON files in ``content/`` (the versioned source of truth, kept in
git). Owner review statuses, feedback and approvals are append-only rows in two database tables, so nothing a reviewer
enters is ever overwritten. None of this is operational: nothing here reads or writes rigs, jump counts, manifest,
holds or inspections.
"""
from __future__ import annotations

import json
import re
from collections import Counter, defaultdict
from pathlib import Path

from sqlalchemy import text
from sqlalchemy.orm import Session

CONTENT = Path(__file__).resolve().parent / "content"

DEV_STATUSES = ["Pending review", "Approved", "Change requested", "Remove", "Manufacturer verification required", "Additional research required"]
STATUS_TONE = {"Pending review": "muted", "Approved": "ok", "Change requested": "warn", "Remove": "bad",
               "Manufacturer verification required": "info", "Additional research required": "info"}

SECTIONS = [
    ("overview", "Overview", "house", "Master development dashboard"),
    ("25-jump", "25-Jump Inspections", "clipboard-check", "All dropzone 25-jump checklists"),
    ("additional-dz", "Additional DZ Inspections", "calendar-days", "Daily, seasonal and unscheduled inspections"),
    ("loft", "Loft Inspections", "search", "Detailed component inspection procedures"),
    ("reserve-packing", "Reserve Packing", "package-check", "Sport and tandem reserve packing checklists"),
    ("adsb", "AD/SB Library", "shield-check", "Manufacturer and regulatory compliance"),
    ("manufacturers", "Manufacturer Library", "factory", "Manufacturers, models and reference documents"),
    ("equipment", "Equipment Management", "package", "Proposed equipment records"),
    ("components", "Component Management", "boxes", "Serialized component tracking"),
    ("gear-room", "Gear Room", "warehouse", "Packing and jump-count requirements"),
    ("photography", "Photography", "camera", "Equipment and component photography"),
    ("work-orders", "Work Orders", "clipboard-list", "Proposed loft workflows"),
    ("quality-control", "Quality Control", "badge-check", "Inspection and release requirements"),
    ("integration", "Integration", "network", "Hoodoo Forge and SkyForge integration"),
    ("revisions", "Revision History", "history", "All document changes"),
    ("approvals", "Approvals", "award", "Owner approval register"),
    ("implementation", "Implementation Plan", "workflow", "Future production implementation"),
]
SECTION = {s[0]: s for s in SECTIONS}

_cache: dict = {}


def _load(path: Path):
    key = str(path)
    m = path.stat().st_mtime
    hit = _cache.get(key)
    if hit and hit[0] == m:
        return hit[1]
    data = json.loads(path.read_text(encoding="utf-8"))
    _cache[key] = (m, data)
    return data


def docs() -> list[dict]:
    out = [_load(p) for p in sorted((CONTENT / "docs").glob("*.json"))]
    order = {s[0]: i for i, s in enumerate(SECTIONS)}
    return sorted(out, key=lambda d: (order.get(d["section"], 99), d["kind"] != "checklist", d["id"]))


def doc(doc_id: str) -> dict | None:
    if not re.fullmatch(r"[A-Z0-9-]{3,40}", doc_id or ""):
        return None
    p = CONTENT / "docs" / f"{doc_id}.json"
    return _load(p) if p.is_file() else None


def archived(doc_id: str) -> dict[str, dict]:
    d = CONTENT / "archive" / doc_id
    if not re.fullmatch(r"[A-Z0-9-]{3,40}", doc_id or "") or not d.is_dir():
        return {}
    return {p.stem.replace("rev-", ""): _load(p) for p in sorted(d.glob("rev-*.json"))}


def project() -> dict:
    return _load(CONTENT / "project.json")


def adsb() -> dict:
    return _load(CONTENT / "adsb_library.json")


def manufacturers() -> dict:
    return _load(CONTENT / "manufacturers.json")


def procedure() -> str:
    return (CONTENT / "UPDATE_PROCEDURE.md").read_text(encoding="utf-8")


def items(d: dict):
    for s in d["sections"]:
        for it in s["items"]:
            yield s, it


def item_count(d: dict) -> int:
    return sum(len(s["items"]) for s in d["sections"])


def find_item(item_id: str):
    m = re.fullmatch(r"([A-Z]+-[A-Z]+-\d{3})-([A-Z]+)-(\d{3}|R\d{2})", item_id or "")
    if not m:
        return None, None
    d = doc(m.group(1))
    if not d:
        return None, None
    for s, it in items(d):
        if it["id"] == item_id:
            return d, it
    return d, None


# ---------------------------------------------------------------- database (append-only)
def available(db: Session) -> bool:
    return bool(db.execute(text("SELECT to_regclass('public.mdc_reviews')")).scalar())


def reviews(db: Session, doc_id: str | None = None, limit: int | None = None) -> list[dict]:
    if not available(db):
        return []
    q = "SELECT * FROM mdc_reviews" + (" WHERE doc_id = :d" if doc_id else "") + " ORDER BY created_at DESC, id DESC"
    if limit:
        q += f" LIMIT {int(limit)}"
    return [dict(r._mapping) for r in db.execute(text(q), {"d": doc_id})]


def approvals(db: Session, doc_id: str | None = None) -> list[dict]:
    if not available(db):
        return []
    q = "SELECT * FROM mdc_approvals" + (" WHERE doc_id = :d" if doc_id else "") + " ORDER BY created_at DESC, id DESC"
    return [dict(r._mapping) for r in db.execute(text(q), {"d": doc_id})]


def current_status(rows: list[dict]) -> dict[str, dict]:
    """Latest status row per target (rows are newest first)."""
    out: dict[str, dict] = {}
    for r in rows:
        if r.get("status") and r["target"] not in out:
            out[r["target"]] = r
    return out


def threads(rows: list[dict]) -> dict[str, list[dict]]:
    out: dict[str, list[dict]] = defaultdict(list)
    for r in reversed(rows):
        if (r.get("comment") or "").strip():
            out[r["target"]].append(r)
    return out


def approval_state(rows: list[dict], d: dict) -> dict:
    """Approval of the document's CURRENT revision only. Rows are newest first."""
    for r in rows:
        if r["doc_id"] == d["id"] and r["doc_revision"] == d["revision"]:
            return r
    return {}


def add_review(db: Session, *, doc_id: str, target: str, target_kind: str, status: str | None, comment: str, kind: str,
               revision: str, user_id: int, user_name: str) -> None:
    db.execute(text("""INSERT INTO mdc_reviews (doc_id, target, target_kind, status, comment, kind, doc_revision, user_id, user_name)
                       VALUES (:doc, :t, :tk, :s, :c, :k, :rev, :u, :un)"""),
               {"doc": doc_id, "t": target, "tk": target_kind, "s": status or None, "c": comment or None, "k": kind,
                "rev": revision, "u": user_id, "un": user_name})
    db.commit()


def add_approval(db: Session, *, doc_id: str, revision: str, decision: str, note: str, user_id: int, user_name: str) -> None:
    db.execute(text("""INSERT INTO mdc_approvals (doc_id, doc_revision, decision, note, user_id, user_name)
                       VALUES (:d, :r, :x, :n, :u, :un)"""),
               {"d": doc_id, "r": revision, "x": decision, "n": note or None, "u": user_id, "un": user_name})
    db.commit()


def summary(db: Session) -> dict:
    ds = docs()
    rv = reviews(db)
    st = current_status(rv)
    ap = approvals(db)
    per_doc = {}
    totals = Counter()
    for d in ds:
        c = Counter()
        for _, it in items(d):
            c[st[it["id"]]["status"] if it["id"] in st else "Pending review"] += 1
        n = item_count(d)
        reviewed = n - c["Pending review"]
        per_doc[d["id"]] = {"n": n, "c": c, "reviewed": reviewed, "pct": round(reviewed * 100 / n) if n else 0,
                            "approval": approval_state(ap, d),
                            "mfr_flags": sum(1 for _, it in items(d) if "Manufacturer verification required" in it.get("flags", []))}
        totals.update(c)
    lib = adsb()["entries"]
    verified = sum(1 for e in lib if e["research_status"].startswith("Verified"))
    checklists = [d for d in ds if d["kind"] == "checklist"]
    approved = [d for d in ds if per_doc[d["id"]]["approval"].get("decision") == "Approved"]
    return {"docs": ds, "checklists": checklists, "per_doc": per_doc, "totals": totals, "n_items": sum(p["n"] for p in per_doc.values()),
            "reviews": rv, "approvals": ap, "status": st, "n_approved": len(approved),
            "n_checklists_approved": sum(1 for d in checklists if per_doc[d["id"]]["approval"].get("decision") == "Approved"),
            "adsb_total": len(lib), "adsb_verified": verified, "mfr_flags": sum(p["mfr_flags"] for p in per_doc.values())}


# ---------------------------------------------------------------- compare and search
def compare(old: dict, new: dict) -> list[dict]:
    def flat(d):
        return {it["id"]: (s["key"] + ". " + s["title"], it["text"]) for s in d["sections"] for it in s["items"]}
    a, b = flat(old), flat(new)
    out = []
    for k in list(a) + [k for k in b if k not in a]:
        if k in a and k not in b:
            out.append({"id": k, "change": "Removed", "old": a[k][1], "new": "", "section": a[k][0]})
        elif k in b and k not in a:
            out.append({"id": k, "change": "Added", "old": "", "new": b[k][1], "section": b[k][0]})
        elif a[k][1] != b[k][1]:
            out.append({"id": k, "change": "Changed", "old": a[k][1], "new": b[k][1], "section": b[k][0]})
    return out


def search(db: Session, q: str) -> list[dict]:
    q = (q or "").strip().lower()
    if len(q) < 2:
        return []
    hits = []
    for d in docs():
        if q in d["id"].lower() or q in d["title"].lower():
            hits.append({"kind": "Document", "ref": d["id"], "text": d["title"], "href": f"/forge/loft/mdc/doc/{d['id']}"})
        for field in ("purpose", "applicable_equipment", "interval", "qualifications"):
            if q in (d.get(field) or "").lower():
                hits.append({"kind": field.replace("_", " ").title(), "ref": d["id"], "text": d[field], "href": f"/forge/loft/mdc/doc/{d['id']}"})
        for n in d.get("notes", []):
            if q in n.lower():
                hits.append({"kind": "Note", "ref": d["id"], "text": n, "href": f"/forge/loft/mdc/doc/{d['id']}"})
        for s, it in items(d):
            if q in it["id"].lower() or q in it["text"].lower() or q in (it.get("note") or "").lower() or q in s["title"].lower():
                hits.append({"kind": "Item", "ref": it["id"], "text": f"{s['key']}. {s['title']} — {it['text']}", "href": f"/forge/loft/mdc/doc/{d['id']}#{it['id']}"})
    for e in adsb()["entries"]:
        blob = " ".join(str(v) for v in e.values()).lower()
        if q in blob:
            hits.append({"kind": "AD/SB", "ref": e["ref"], "text": f"{e['manufacturer']} {e['number']} — {e['title']}", "href": f"/forge/loft/mdc/adsb#{e['ref']}"})
    for m in manufacturers()["manufacturers"]:
        if q in (m["name"] + " " + m["aliases"]).lower():
            hits.append({"kind": "Manufacturer", "ref": m["name"], "text": ", ".join(m["categories"]), "href": "/forge/loft/mdc/manufacturers"})
    for r in reviews(db):
        if q in (r.get("comment") or "").lower():
            hits.append({"kind": "Feedback", "ref": r["target"], "text": r["comment"], "href": f"/forge/loft/mdc/doc/{r['doc_id']}#{r['target']}"})
    return hits[:300]


# ---------------------------------------------------------------- markdown export
def to_markdown(d: dict) -> str:
    L = [f"# {d['id']} — {d['title']}", "", "**DEVELOPMENT DOCUMENTATION — NOT APPROVED FOR OPERATIONAL USE**", "",
         f"- Revision: {d['revision']}", f"- Status: {d['status']}", f"- Organization: {d['organization']}"]
    for k, label in (("applicable_equipment", "Applicable equipment"), ("purpose", "Purpose"), ("interval", "Inspection interval"), ("qualifications", "Qualifications")):
        if d.get(k):
            L.append(f"- {label}: {d[k]}")
    if d.get("notes"):
        L += ["", "## Notes"] + [f"- {n}" for n in d["notes"]]
    if d.get("references"):
        L += ["", "## References"] + [f"- {r['title']} ({r['publisher']}){' — ' + r['url'] if r.get('url') else ''} — {r['verification']}" for r in d["references"]]
    for s in d["sections"]:
        L += ["", f"## {s['key']}. {s['title']}", ""]
        for it in s["items"]:
            extra = (" — " + it["note"]) if it.get("note") else ""
            flags = (" [" + "; ".join(it["flags"]) + "]") if it.get("flags") else ""
            L.append(f"- `{it['id']}` {it['text']}{extra}{flags}")
    if d.get("removed_items"):
        L += ["", "## Removed items"] + [f"- `{r['id']}` {r['text']} — removed in rev {r['removed_in']}: {r['reason']}" for r in d["removed_items"]]
    L += ["", "## Revision history"] + [f"- Rev {h['rev']} ({h['date']}): {h['summary']} — {h['approval']}" for h in d.get("history", [])]
    return "\n".join(L) + "\n"


def md_to_html(md: str) -> str:
    """Tiny markdown renderer for the update procedure (headings, lists, code blocks, paragraphs)."""
    from markupsafe import escape
    out, in_code, in_list = [], False, False
    for raw in md.splitlines():
        if raw.startswith("```"):
            if in_list:
                out.append("</ul>"); in_list = False
            out.append("</pre>" if in_code else "<pre class='code'>")
            in_code = not in_code
            continue
        if in_code:
            out.append(str(escape(raw)))
            continue
        line = str(escape(raw))
        line = re.sub(r"`([^`]+)`", r"<code>\1</code>", line)
        line = re.sub(r"\*\*([^*]+)\*\*", r"<b>\1</b>", line)
        if raw.startswith("#"):
            if in_list:
                out.append("</ul>"); in_list = False
            n = len(raw) - len(raw.lstrip("#"))
            out.append(f"<h{min(n + 1, 4)}>{line.lstrip('#').strip()}</h{min(n + 1, 4)}>")
        elif raw.lstrip().startswith(("- ", "* ")) or re.match(r"\s*\d+\. ", raw):
            if not in_list:
                out.append("<ul>"); in_list = True
            out.append("<li>" + re.sub(r"^\s*(?:[-*]|\d+\.)\s+", "", line) + "</li>")
        elif not raw.strip():
            if in_list:
                out.append("</ul>"); in_list = False
        else:
            out.append(f"<p>{line}</p>")
    if in_list:
        out.append("</ul>")
    return "\n".join(out)
