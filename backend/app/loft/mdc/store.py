"""Content and review storage for the Maintenance Development Center.

Checklist and requirement documents are structured JSON files in ``content/`` (the versioned source of truth, kept in
git). Owner review statuses, feedback and approvals are append-only rows in two database tables, so nothing a reviewer
enters is ever overwritten. None of this is operational: nothing here reads or writes rigs, jump counts, manifest,
holds or inspections.
"""
from __future__ import annotations

import copy
import json
import re
import string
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
    q = "SELECT * FROM mdc_reviews" + (" WHERE doc_id = :d" if doc_id else " WHERE doc_id <> 'MDC-TODO'") + " ORDER BY created_at DESC, id DESC"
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
    ds = merged_docs(db)
    rv = reviews(db)
    st = current_status(rv)
    ap = approvals(db)
    per_doc = {}
    totals = Counter()
    for d in ds:
        c = Counter()
        fs = fresh_status([r for r in rv if r["doc_id"] == d["id"]], d)
        for _, it in items(d):
            c[fs[it["id"]]["status"] if it["id"] in fs else "Pending review"] += 1
        n = item_count(d)
        reviewed = n - c["Pending review"]
        per_doc[d["id"]] = {"n": n, "c": c, "reviewed": reviewed, "pct": round(reviewed * 100 / n) if n else 0,
                            "approval": approval_state(ap, d),
                            "mfr_flags": sum(1 for _, it in items(d) if "Manufacturer verification required" in it.get("flags", []))}
        totals.update(c)
    lib = adsb()["entries"]
    verified = sum(1 for e in lib if e["research_status"].startswith("Verified"))
    checklists = [d for d in ds if d["kind"] == "checklist" and not d.get("retired")]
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
    for d in merged_docs(db):
        if q in d["id"].lower() or q in d["title"].lower():
            hits.append({"kind": "Document", "ref": d["id"], "text": d["title"], "href": f"/loft/mdc/doc/{d['id']}"})
        for field in ("purpose", "applicable_equipment", "interval", "qualifications"):
            if q in (d.get(field) or "").lower():
                hits.append({"kind": field.replace("_", " ").title(), "ref": d["id"], "text": d[field], "href": f"/loft/mdc/doc/{d['id']}"})
        for n in d.get("notes", []):
            if q in n.lower():
                hits.append({"kind": "Note", "ref": d["id"], "text": n, "href": f"/loft/mdc/doc/{d['id']}"})
        for s, it in items(d):
            if q in it["id"].lower() or q in it["text"].lower() or q in (it.get("note") or "").lower() or q in s["title"].lower():
                hits.append({"kind": "Item", "ref": it["id"], "text": f"{s['key']}. {s['title']} — {it['text']}", "href": f"/loft/mdc/doc/{d['id']}#{it['id']}"})
    for e in adsb()["entries"]:
        blob = " ".join(str(v) for v in e.values()).lower()
        if q in blob:
            hits.append({"kind": "AD/SB", "ref": e["ref"], "text": f"{e['manufacturer']} {e['number']} — {e['title']}", "href": f"/loft/mdc/adsb#{e['ref']}"})
    for m in manufacturers()["manufacturers"]:
        if q in (m["name"] + " " + m["aliases"]).lower():
            hits.append({"kind": "Manufacturer", "ref": m["name"], "text": ", ".join(m["categories"]), "href": "/loft/mdc/manufacturers"})
    for r in reviews(db):
        if q in (r.get("comment") or "").lower():
            hits.append({"kind": "Feedback", "ref": r["target"], "text": r["comment"], "href": f"/loft/mdc/doc/{r['doc_id']}#{r['target']}"})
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


# ---------------------------------------------------------------- owner additions (items, sections, to-dos)
ADDED_FLAG = "Owner-proposed addition"
TODO_DOC = "MDC-TODO"


def additions_ready(db: Session) -> bool:
    return bool(db.execute(text("SELECT to_regclass('public.mdc_additions')")).scalar())


def additions(db: Session, doc_id: str | None = None, kind: str | None = None) -> list[dict]:
    if not additions_ready(db):
        return []
    q, w = "SELECT * FROM mdc_additions", []
    if doc_id:
        w.append("doc_id = :d")
    if kind:
        w.append("kind = :k")
    q += (" WHERE " + " AND ".join(w) if w else "") + " ORDER BY id"
    return [dict(r._mapping) for r in db.execute(text(q), {"d": doc_id, "k": kind})]


def merged(d: dict, adds: list[dict]) -> dict:
    """The document as stored in git plus the owner's additions not yet folded into a revision."""
    rows = [a for a in adds if a["doc_id"] == d["id"] and a["kind"] in ("item", "section")]
    if not rows:
        return d
    d = copy.deepcopy(d)
    have = {s["key"] for s in d["sections"]} | {it["id"] for _, it in items(d)} | {r["id"] for r in d.get("removed_items", [])}
    for a in rows:
        if a["ref"] in have or (a["kind"] == "section" and a["section_key"] in have):
            continue  # already folded into a revision
        meta = {"by": a["user_name"], "at": a["created_at"], "rev": a["doc_revision"]}
        if a["kind"] == "section":
            d["sections"].append({"key": a["section_key"], "title": a["text"], "items": [], "added": meta})
            have.add(a["section_key"])
            continue
        sec = next((s for s in d["sections"] if s["key"] == a["section_key"]), None)
        if sec is None:
            continue
        it = {"text": a["text"], "note": a["note"] or "", "flags": [ADDED_FLAG], "id": a["ref"], "status": "active", "added": meta}
        pos = next((i + 1 for i, x in enumerate(sec["items"]) if x["id"] == a["after_ref"]), len(sec["items"]))
        sec["items"].insert(pos, it)
        have.add(a["ref"])
    d["pending_additions"] = [a for a in rows]
    return d


def merged_docs(db: Session) -> list[dict]:
    adds = additions(db)
    return [merged(d, adds) for d in docs()]


def _used(d: dict, adds: list[dict]):
    """Every section key and item id this document has ever used (current, removed, archived, additions)."""
    versions = [d] + list(archived(d["id"]).values())
    keys, ids = set(), set()
    for v in versions:
        for s in v["sections"]:
            keys.add(s["key"])
            ids.update(it["id"] for it in s["items"])
        ids.update(r["id"] for r in v.get("removed_items", []))
    for a in adds:
        if a["doc_id"] == d["id"]:
            ids.add(a["ref"])
            if a["section_key"]:
                keys.add(a["section_key"])
    return keys, ids


def next_item_id(d: dict, adds: list[dict], key: str) -> str:
    _, ids = _used(d, adds)
    pre = f"{d['id']}-{key}-"
    nums = [int(i[len(pre):]) for i in ids if i.startswith(pre) and i[len(pre):].isdigit()]
    return f"{pre}{max(nums, default=0) + 1:03d}"


def next_section_key(d: dict, adds: list[dict]) -> str | None:
    keys, _ = _used(d, adds)
    for c in string.ascii_uppercase:
        if c not in keys and all(c > k for k in keys if len(k) == 1):
            return c
    return None


def add_addition(db: Session, *, kind: str, ref: str, doc_id: str | None, section_key: str | None, after_ref: str | None,
                 text_: str, note: str, revision: str | None, user_id, user_name: str) -> None:
    db.execute(text("""INSERT INTO mdc_additions (kind, ref, doc_id, section_key, after_ref, text, note, doc_revision, user_id, user_name)
                       VALUES (:k, :r, :d, :s, :a, :t, :n, :rev, :u, :un)"""),
               {"k": kind, "r": ref, "d": doc_id, "s": section_key, "a": after_ref, "t": text_, "n": note or None,
                "rev": revision, "u": str(user_id) if user_id is not None else None, "un": user_name})
    db.commit()


def todos(db: Session, doc_id: str | None = None) -> list[dict]:
    rows = additions(db, kind="todo")
    if doc_id:
        rows = [r for r in rows if r["doc_id"] == doc_id]
    st = current_status(reviews(db, TODO_DOC))
    for r in rows:
        s = st.get(r["ref"])
        r["done"] = bool(s and s["status"] == "Done")
        r["done_row"] = s if r["done"] else None
    return sorted(rows, key=lambda r: (r["done"], r["id"]))


def next_todo_ref(db: Session) -> str:
    n = [int(r["ref"].rsplit("-", 1)[1]) for r in additions(db, kind="todo") if r["ref"].rsplit("-", 1)[1].isdigit()]
    return f"{TODO_DOC}-{max(n, default=0) + 1:03d}"


def fresh_status(rows: list[dict], d: dict) -> dict[str, dict]:
    """Latest status per target, ignoring statuses given to an earlier wording of an item changed in this revision."""
    revs = archived(d["id"])
    changed = set()
    if revs:
        prev = revs[sorted(revs)[-1]]
        changed = {c["id"] for c in compare(prev, d) if c["change"] != "Removed"}
    return current_status([r for r in rows if r["target"] not in changed or r["doc_revision"] == d["revision"]])
