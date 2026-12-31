"""One-time load of the colors not on the ZSK (Shannon, 2026-12-31). Run after seed_zsk.

    python -m app.embroidery.seed_shelf

Safe to run again: it stops if any shelf count is already on file. Needle counts are not touched.
"""
from app.database import SessionLocal
from app.embroidery import service as sv

LIST = """1901 4 sealed 4 not
1803 sealed
1841
1811
1799
1613 sealed
1918 3 sealed 1 not
1502 sealed
1628
1623
1624
1726 sealed
1638 sealed
1902
1641 sealed
1753
1857 sealed
1921
1659
1990
1931
1922
1653"""


def main() -> None:
    with SessionLocal() as db:
        if any(r["shelf"] for r in sv.threads(db)):
            print("Shelf counts are already on file; nothing changed")
            return
        for number, sealed, opened in sv.parse_list(LIST):
            sv.add(db, number, sealed, opened)
        o = sv.overview(db)
        for r in o["threads"]:
            print(r["number"], r["name"], "| machine", r["on_machine"], "| sealed", r["sealed"], "| open", r["open"], "| total", r["cones"])
        print(len(o["threads"]), "colors,", o["total_cones"], "cones,", o["sealed_cones"], "sealed")


if __name__ == "__main__":
    main()
