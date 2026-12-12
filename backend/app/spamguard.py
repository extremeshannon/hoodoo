"""Invisible spam checks for public forms (no third-party service).

Used the same way in Hoodoo (heres-hopin-it-opens.com, hoodooak.com store, the HHIO app) and SkyForge (public booking).

- form_token() makes a signed time stamp for a hidden field; check() reads it back. A form sent back sooner than
  MIN_SECONDS after the page was made was filled by a script, not a person.
- content_reasons() scores the text for the marks of sales pitches and link spam (SEO, lead generation, "I just
  used your contact form", lots of links, foreign scripts...).
- check() returns a reason string when the submission looks like spam, else None. Callers keep the submission and
  put it in a Spam folder: nothing is silently deleted, and staff can move it back.

The honeypot field (a hidden input called "website") is still handled by each form: a filled honeypot is always a bot.
"""
from __future__ import annotations

import hashlib
import hmac
import os
import re
import time

MIN_SECONDS = 3  # nobody types a real message in under 3 seconds
MAX_SECONDS = 60 * 60 * 24 * 2  # page left open up to two days is fine
THRESHOLD = 3


def _key() -> bytes:
    raw = os.getenv("SPAM_FORM_KEY") or os.getenv("JWT_SECRET") or os.getenv("SECRET_KEY") or "spamguard-dev-key"
    return hashlib.sha256(("spamguard:" + raw).encode()).digest()


def form_token(now: float | None = None) -> str:
    ts = str(int(now if now is not None else time.time()))
    sig = hmac.new(_key(), ts.encode(), hashlib.sha256).hexdigest()[:20]
    return f"{ts}.{sig}"


def token_age(tok: str | None, now: float | None = None) -> float | None:
    """Seconds since the token was made, or None when it is missing or forged."""
    if not tok or "." not in tok:
        return None
    ts, sig = tok.split(".", 1)
    if not ts.isdigit():
        return None
    good = hmac.new(_key(), ts.encode(), hashlib.sha256).hexdigest()[:20]
    if not hmac.compare_digest(good, sig):
        return None
    return (now if now is not None else time.time()) - int(ts)


# Phrases from cold sales pitches and link spam. Each hit adds to the score.
_STRONG = [  # one of these is enough on its own
    r"(just|recently) (used|filled( out)?|came across) your (contact|web)? ?form",
    r"reading this because",
    r"(first|1st|top) page (of|on) google",
    r"\bseo\b.{0,40}\b(services?|agency|expert|ranking|audit)",
    r"\b(back ?links?|guest posts?|link building)\b",
    r"\blead ?gen(eration)?\b",
    r"\bfirstleadgen\b",
    r"\b(unsubscribe|opt[- ]out)\b.{0,60}\b(reply|respond|send|email)",
    r"reply (with )?[\"']?(stop|no|remove|unsubscribe)[\"']?",
    r"\b(crypto(currency)?|bitcoin|forex|binary options|casino|viagra|cialis|porn|escort)\b",
    r"\[url=|<a\s+href=",
    r"\b(web(site)? (design|redesign|development) (services|agency|company))\b",
    r"\b(virtual assistant|outsourc(e|ing) (your|team))\b",
]
_SOFT = [  # common in pitches but also in real messages: need two or more
    r"\b(leads?|appointments?|clients?) (for|to) (your|you)\b",
    r"\b(more|new|qualified) (leads|customers|clients|traffic|sales)\b",
    r"\b(grow|scale|boost|increase) your (business|revenue|sales|traffic|ranking)",
    r"\b(marketing|advertising|ads) (campaign|agency|services|strategy)\b",
    r"\b(google|search) (ranking|results|maps|business profile)\b",
    r"\bfree (trial|audit|consultation|quote for your website)\b",
    r"\b(book|schedule) a (quick |short )?(call|demo|meeting)\b",
    r"\b(calendly|zoom\.us|wa\.me|t\.me|telegram|whatsapp)\b",
    r"\bno (obligation|commitment|strings)\b",
    r"\b(roi|kpi|conversion rate|funnel|b2b)\b",
    r"\bwould you be (open|interested)\b",
    r"\bworth a (quick )?(chat|call)\b",
    r"\bdear (sir|madam|business owner|website owner)\b",
    r"\byour (website|site) (is|could|needs|has)\b",
]
_URL = re.compile(r"(https?://|www\.)\S+|\b[a-z0-9-]+\.(com|net|org|io|co|biz|info|xyz|ru|cn|top|site|online|shop)\b/?\S*", re.I)
_SHORTENER = re.compile(r"\b(bit\.ly|tinyurl\.com|goo\.gl|t\.co|ow\.ly|is\.gd|cutt\.ly|rebrand\.ly)\b", re.I)
_FOREIGN = re.compile(r"[Ѐ-ӿ一-鿿฀-๿؀-ۿ]")


def content_reasons(fields: dict[str, str], *, own_domains: tuple[str, ...] = ()) -> tuple[int, list[str]]:
    """Score the submitted text. Returns (score, reasons)."""
    body = "\n".join(str(v or "") for v in fields.values())
    low = body.lower()
    name = str(fields.get("name") or fields.get("first") or "") + " " + str(fields.get("last") or "")
    score, why = 0, []
    for p in _STRONG:
        m = re.search(p, low)
        if m:
            score += 3
            why.append(f'"{m.group(0)[:40]}"')
    soft = [re.search(p, low) for p in _SOFT]
    soft = [m.group(0)[:30] for m in soft if m]
    if len(soft) >= 2:
        score += len(soft)
        why.append("sales pitch wording (" + ", ".join(soft[:3]) + ")")
    no_email = "\n".join(str(v or "") for k, v in fields.items() if "email" not in k.lower())
    no_email = re.sub(r"\S+@\S+", " ", no_email)  # an email address is not a link
    links = [m.group(0) for m in _URL.finditer(no_email) if not any(d in m.group(0).lower() for d in own_domains)]
    if len(links) >= 3:
        score += 3
        why.append(f"{len(links)} links")
    elif links:
        score += 1
        why.append("contains a link")
    if _SHORTENER.search(no_email):
        score += 2
        why.append("short link")
    if _URL.search(name) or re.search(r"[<>\[\]{}]|https?:", name):
        score += 3
        why.append("link in the name")
    if len(_FOREIGN.findall(no_email)) >= 5:
        score += 3
        why.append("foreign script")
    return score, why


def check(fields: dict[str, str], *, token: str | None = None, require_token: bool = False,
          own_domains: tuple[str, ...] = ()) -> str | None:
    """None when the submission looks fine, else a short reason to show staff in the Spam folder."""
    why: list[str] = []
    score = 0
    age = token_age(token)
    if token or require_token:
        if age is None:
            score += THRESHOLD
            why.append("form check missing (sent by a script)")
        elif age < MIN_SECONDS:
            score += THRESHOLD
            why.append(f"sent {age:.0f}s after the page opened")
        elif age > MAX_SECONDS:
            score += 1
            why.append("old form")
    s, w = content_reasons(fields, own_domains=own_domains)
    score += s
    why += w
    if score >= THRESHOLD:
        return ("; ".join(why))[:300] or "looks like spam"
    return None
