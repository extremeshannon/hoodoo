"""Help Center for each back end side (Forge, Loft, GOA).

Content is plain Python data in app/helpcenter/content/<side>.py (SECTIONS list), one section per menu
item, so it can be read, reviewed and changed like code. Words like {name}, {short} and {label} are
filled from app/backends.py, so a re-branded side (or the same back end sold to another business) shows
its own names. Keep the content in step with the pages: when a rule changes in code, change its help.

Block types in an article body (tuples):
  ("p", text)  ("h", heading)  ("steps", [..])  ("list", [..])  ("tip", text)  ("warn", text)
  ("links", [(label, href), ..])   ("terms", [(term, meaning), ..])
"""
from __future__ import annotations

import importlib
import re

from app.backends import BACKENDS

SIDES = ("forge", "loft", "goa")
_WORD = re.compile(r"[a-z0-9&/+.-]+")


def _fill(text: str, b: dict) -> str:
    if not isinstance(text, str) or "{" not in text:
        return text
    for k in ("name", "short", "label", "division", "home"):
        text = text.replace("{" + k + "}", str(b.get(k) or b.get("name") or ""))
    return text


def _fill_block(block, b: dict):
    kind, val = block[0], block[1]
    if isinstance(val, str):
        return (kind, _fill(val, b))
    out = []
    for it in val:
        if isinstance(it, (tuple, list)):
            out.append(tuple(_fill(x, b) for x in it))
        else:
            out.append(_fill(it, b))
    return (kind, out)


def sections(side: str) -> list[dict]:
    """The side's help sections with brand words filled in."""
    if side not in SIDES:
        return []
    mod = importlib.import_module(f"app.helpcenter.content.{side}")
    b = BACKENDS.get(side, {})
    out = []
    for s in getattr(mod, "SECTIONS", []):
        s2 = {k: _fill(v, b) if isinstance(v, str) else v for k, v in s.items() if k != "articles"}
        s2["articles"] = [
            {"slug": a["slug"], "title": _fill(a["title"], b), "body": [_fill_block(x, b) for x in a.get("body", [])],
             "roles": a.get("roles", "")}
            for a in s.get("articles", [])
        ]
        out.append(s2)
    return out


def section(side: str, key: str) -> dict | None:
    return next((s for s in sections(side) if s["key"] == key), None)


def _text(article: dict) -> str:
    parts = [article["title"]]
    for kind, val in article["body"]:
        if isinstance(val, str):
            parts.append(val)
        else:
            for it in val:
                parts.append(" ".join(it) if isinstance(it, tuple) else str(it))
    return " ".join(parts)


def search(side: str, q: str, limit: int = 30) -> list[dict]:
    """Simple word search over titles and text. Title hits rank first."""
    words = [w for w in _WORD.findall((q or "").lower()) if len(w) > 1]
    if not words:
        return []
    hits = []
    for s in sections(side):
        for a in s["articles"]:
            body = _text(a).lower()
            title = (a["title"] + " " + s["title"]).lower()
            if not all(w in body or w in title for w in words):
                continue
            score = sum(5 for w in words if w in title) + sum(body.count(w) for w in words)
            i = min((body.find(w) for w in words if w in body), default=0)
            raw = _text(a)
            start = max(0, i - 60)
            snip = ("…" if start else "") + raw[start:start + 180].strip() + "…"
            hits.append({"section": s, "article": a, "score": score, "snippet": snip})
    hits.sort(key=lambda h: -h["score"])
    return hits[:limit]


def section_for_path(side: str, path: str) -> str | None:
    """Which help section belongs to a page path (longest matching prefix)."""
    best, best_len = None, -1
    for s in sections(side):
        for p in (s["paths"] if "paths" in s else [s["href"]] if s.get("href") else []):
            if p and (path == p or path.startswith(p.rstrip("/") + "/")) and len(p) > best_len:
                best, best_len = s["key"], len(p)
    return best
