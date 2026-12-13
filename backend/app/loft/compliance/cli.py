"""Loft compliance command line (run inside the api container).

  python -m app.loft.compliance.cli seed            add seed aliases/rules/library entries that aren't there yet
  python -m app.loft.compliance.cli check [--dry]   check every active rig (nightly); --dry never changes out-of-service
  python -m app.loft.compliance.cli watch           weekly update check for new ADs/SBs
  python -m app.loft.compliance.cli preview         list rigs that would be out of service, without changing anything
"""
from __future__ import annotations

import json
import sys

from app.database import SessionLocal
from app.loft.compliance import engine as en
from app.loft.compliance import watch as wt


def main(argv=None) -> None:
    a = argv if argv is not None else sys.argv[1:]
    if not a:
        sys.exit(__doc__)
    with SessionLocal() as db:
        if a[0] == "seed":
            print(json.dumps(en.seed(db)))
        elif a[0] == "check":
            print(json.dumps(en.run(db, apply=False if "--dry" in a else None), default=str))
        elif a[0] == "preview":
            r = en.run(db, apply=False)
            print(f"{r['checked']} rigs checked; {len(r['ground'])} would be out of service:")
            for g in r["ground"]:
                print(f"  #{g['id']} {g['label']}: {g['why']}")
        elif a[0] == "watch":
            print(json.dumps(wt.check(db), default=str))
        else:
            sys.exit(__doc__)


if __name__ == "__main__":
    main()
