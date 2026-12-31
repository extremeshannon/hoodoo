"""One-time load of the 12 colors on the ZSK (Shannon, 2026-12-31), four cones each, needles 1-12 in the order given.

    python -m app.embroidery.seed_zsk

Safe to run again: it stops if any thread color or needle is already on file.
"""
from app.database import SessionLocal
from app.embroidery import service as sv

COLORS = ["1801", "1800", "1842", "1758", "1971", "1734", "1974", "1848", "1839", "1918", "1953", "1678"]


def main() -> None:
    with SessionLocal() as db:
        if sv.threads(db):
            print("Thread colors are already on file; nothing changed")
            return
        for needle, number in enumerate(COLORS, 1):
            item = sv.add(db, number, 0, sv.DEFAULT_CONES)
            sv.set_needle(db, needle, item.id, sv.DEFAULT_CONES, "Setup")
        for n in sv.overview(db)["needles"]:
            t = n["thread"]
            print(n["needle"], t["number"], t["name"], t["cones"])


if __name__ == "__main__":
    main()
