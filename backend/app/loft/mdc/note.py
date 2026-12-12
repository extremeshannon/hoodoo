"""Record what Claude changed, on the item/section/document it was changed on (append-only).

  python -m app.loft.mdc.note TARGET "What was done (and that it is complete)"
  TARGET = a document (HHIO-RG-013), a section (HHIO-RG-013-B) or an item (HHIO-RG-013-B-002), current or removed.

Shows in the item's thread as "Claude · change made", in the Revision History feedback log and in search.
Every change to this Center gets one of these notes, plus a history entry in the document's revision.
"""
from __future__ import annotations

import re
import sys

from app.database import SessionLocal
from app.loft.mdc import store as st


def main(argv=None) -> None:
    a = argv if argv is not None else sys.argv[1:]
    if len(a) != 2:
        sys.exit(__doc__)
    target, body = a[0].strip(), a[1].strip()
    m = re.fullmatch(r"([A-Z]+-[A-Z]+-\d{3})(?:-([A-Z]+)(?:-(\d{3}|R\d{2}))?)?", target)
    d = st.doc(m.group(1)) if m else None
    if not d or not body:
        sys.exit(f"Unknown target {target}")
    tk = "item" if m.group(3) else ("section" if m.group(2) else "document")
    with SessionLocal() as db:
        st.add_review(db, doc_id=d["id"], target=target, target_kind=tk, status=None, comment=body[:4000], kind="change_log",
                      revision=d["revision"], user_id=None, user_name="Claude")
    print(f"noted {target} (rev {d['revision']})")


if __name__ == "__main__":
    main()
