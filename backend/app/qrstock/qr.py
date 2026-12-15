"""QR code images for labels (inline SVG; uses the vendored segno, app/vendor/segno, BSD licence)."""
from __future__ import annotations

import io
from functools import lru_cache

from markupsafe import Markup

from app.vendor import segno


@lru_cache(maxsize=4096)
def svg(data: str, error: str = "m") -> Markup:
    """A QR code as a bare inline <svg> that scales to its box (no fixed size, 1-module quiet border...)."""
    q = segno.make(data, error=error, micro=False)
    buf = io.BytesIO()
    q.save(buf, kind="svg", scale=1, border=2, xmldecl=False, svgns=True, omitsize=True, svgclass="qr", lineclass=None,
           dark="#000")
    return Markup(buf.getvalue().decode("utf-8"))


def png(data: str, scale: int = 10) -> bytes:
    q = segno.make(data, error="m", micro=False)
    buf = io.BytesIO()
    q.save(buf, kind="png", scale=scale, border=2)
    return buf.getvalue()
