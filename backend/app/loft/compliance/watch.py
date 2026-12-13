"""Weekly update check for new ADs and service bulletins.

* FAA ADs: the Federal Register API, searching FAA final rules that are airworthiness directives and mention parachutes.
* Manufacturer / PIA pages: the page is fetched and every bulletin-looking link (PDFs, "bulletin", "PSB", "SB", "AD"...)
  is compared with the links seen last time. The first check of a page only records what is there.

New finds land in loft.cmp_watch_hits as "New" for the owner to review. Nothing is added to the library or verified
automatically.
"""
from __future__ import annotations

import json
import re
import urllib.parse
import urllib.request
from datetime import date, timedelta
from html import unescape

from sqlalchemy import text
from sqlalchemy.orm import Session

UA = "Mozilla/5.0 (compatible; HHIO-Loft-Compliance/1.0)"
LINK_HINT = re.compile(r"\.pdf($|\?)|bulletin|psb|service-notice|safety-notice|airworthiness|advisory|recall", re.I)


def _get(url: str, timeout: int = 30) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "*/*"})
    with urllib.request.urlopen(req, timeout=timeout) as r:  # noqa: S310 (fixed, owner-approved source list)
        return r.read(3_000_000).decode("utf-8", errors="replace")


def _rows(db: Session, sql: str, p: dict | None = None) -> list[dict]:
    return [dict(r._mapping) for r in db.execute(text(sql), p or {})]


def _federal_register(src: dict, since: date, in_library: str) -> list[dict]:
    q = {"conditions[term]": "parachute", "conditions[agencies][]": "federal-aviation-administration", "conditions[type][]": "RULE",
         "conditions[publication_date][gte]": since.isoformat(), "per_page": "100", "order": "newest",
         "fields[]": ["title", "publication_date", "html_url", "document_number", "abstract"]}
    url = src["url"] + "?" + urllib.parse.urlencode(q, doseq=True)
    data = json.loads(_get(url))
    hits = []
    for d in data.get("results", []):
        t = (d.get("title") or "")
        # Parachute ADs only (the search also returns airplane ADs that just mention parachutes), and not ones already in the library.
        if "airworthiness directive" in t.lower() and "parachute" in t.lower() and (d.get("document_number") or "~") not in in_library:
            hits.append({"url": d["html_url"], "title": t, "published": d.get("publication_date")})
    return hits


def _page_links(src: dict) -> list[dict]:
    html = _get(src["url"])
    out, seen = [], set()
    for m in re.finditer(r'<a\b[^>]*href="([^"#]+)"[^>]*>(.*?)</a>', html, re.I | re.S):
        href = urllib.parse.urljoin(src["url"], unescape(m.group(1)).strip())
        label = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", unescape(m.group(2)))).strip()
        if not LINK_HINT.search(href + " " + label) or href in seen:
            continue
        seen.add(href)
        out.append({"url": href, "title": label[:300] or href.rsplit("/", 1)[-1]})
    return out


def check(db: Session) -> dict:
    res = {"sources": 0, "new": 0, "errors": []}
    for src in _rows(db, "SELECT * FROM loft.cmp_sources WHERE is_active ORDER BY id"):
        res["sources"] += 1
        try:
            if src["kind"] == "federal_register":
                since = (src["last_checked"].date() - timedelta(days=14)) if src["last_checked"] else date(2000, 1, 1)
                lib = " ".join(x["u"] or "" for x in _rows(db, "SELECT coalesce(source_url,'') || ' ' || coalesce(number,'') AS u FROM loft.cmp_docs"))
                found, baseline = _federal_register(src, since, lib), False
            else:
                found = _page_links(src)
                baseline = src["last_checked"] is None
            known = set(src["known"] or [])
            new = [f for f in found if f["url"] not in known]
            if not baseline:
                for f in new:
                    n = db.execute(text("""INSERT INTO loft.cmp_watch_hits (source_id, url, title, published)
                        VALUES (:s, :u, :t, :p) ON CONFLICT (url) DO NOTHING"""),
                        {"s": src["id"], "u": f["url"], "t": f["title"], "p": f.get("published")}).rowcount
                    res["new"] += n
            known |= {f["url"] for f in found}
            db.execute(text("UPDATE loft.cmp_sources SET last_checked = now(), last_error = NULL, known = CAST(:k AS jsonb) WHERE id = :id"),
                       {"k": json.dumps(sorted(known)), "id": src["id"]})
        except Exception as e:  # noqa: BLE001 - one bad source must not stop the others
            db.rollback()
            db.execute(text("UPDATE loft.cmp_sources SET last_checked = now(), last_error = :e WHERE id = :id"),
                       {"e": f"{type(e).__name__}: {e}"[:500], "id": src["id"]})
            res["errors"].append(f"{src['name']}: {e}")
        db.commit()
    db.execute(text("INSERT INTO loft.cmp_log (action, detail) VALUES ('update_check', :d)"),
               {"d": f"{res['sources']} sources checked, {res['new']} new item(s)" + (f", {len(res['errors'])} error(s)" if res["errors"] else "")})
    db.commit()
    return res


def hits(db: Session, status: str = "New") -> list[dict]:
    return _rows(db, """SELECT h.*, s.name AS source_name FROM loft.cmp_watch_hits h LEFT JOIN loft.cmp_sources s ON s.id = h.source_id
                        WHERE (:st = '' OR h.status = :st) ORDER BY h.found_at DESC, h.id DESC LIMIT 300""", {"st": status})


def sources(db: Session) -> list[dict]:
    return _rows(db, "SELECT id, name, kind, url, is_active, last_checked, last_error, jsonb_array_length(known) AS n_known FROM loft.cmp_sources ORDER BY id")
