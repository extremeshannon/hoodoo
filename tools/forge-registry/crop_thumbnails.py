"""Cut individual product thumbnails out of Claude's labelled contact sheets.

Each sheet is a regular grid with a title strip above every cell. A cell is skipped when it
holds no picture (the sheet writes "no thumbnail", leaving an almost uniform white cell).
Usage: crop_thumbnails.py SHEET_DIR OUT_DIR
Sheets: thumbs_1.jpg, thumbs_2.jpg, thumbs_3.jpg, lib_thumbs.jpg.
"""
import sys
from pathlib import Path

from PIL import Image, ImageChops, ImageStat

TITLE = 40
APP_SHEETS = {"thumbs_1.jpg": (2, 4, 3), "thumbs_2.jpg": (14, 4, 3), "thumbs_3.jpg": (26, 4, 3)}
# Library sheet: 5 columns, row-major, labelled by MFG intake number.
LIB_ORDER = [1, 2, 3, 4, 5, 7, 8, 9, 10, 11, 14, 15, 21, 22, 23, 24, 28]


def cell(image, col, row, cols, rows):
    width, height = image.size[0] / cols, image.size[1] / rows
    return image.crop((round(col * width) + 4, round(row * height) + TITLE, round((col + 1) * width) - 4, round((row + 1) * height) - 4))


def tidy(tile):
    """Trim a plain white margin so small renders are not lost in an empty cell."""
    tile = tile.convert("RGB")
    background = Image.new("RGB", tile.size, (255, 255, 255))
    box = ImageChops.difference(tile, background).point(lambda value: 255 if value > 24 else 0).convert("L").getbbox()
    if box is None:
        return None
    left, top, right, bottom = box
    if (right - left) * (bottom - top) < 0.03 * tile.size[0] * tile.size[1]:
        return None  # only the "no thumbnail" note
    corners = [tile.getpixel(point) for point in ((0, 0), (tile.size[0] - 1, 0), (0, tile.size[1] - 1))]
    if min(min(pixel) for pixel in corners) < 235:
        return tile  # shaded studio background: keep the whole cell
    pad = 12
    box = (max(0, left - pad), max(0, top - pad), min(tile.size[0], right + pad), min(tile.size[1], bottom + pad))
    return tile.crop(box)


def save(tile, path):
    tile = tidy(tile)
    if tile is None:
        return False
    tile.thumbnail((360, 360))
    tile.save(path, "JPEG", quality=86, optimize=True)
    return True


def main(source, target):
    source, target = Path(source), Path(target)
    target.mkdir(parents=True, exist_ok=True)
    made, skipped = [], []
    for name, (first, cols, rows) in APP_SHEETS.items():
        sheet = Image.open(source / name)
        for index in range(cols * rows):
            intake = f"INTAKE-APP-{first + index:04d}"
            (made if save(cell(sheet, index % cols, index // cols, cols, rows), target / f"{intake}.jpg") else skipped).append(intake)
    sheet = Image.open(source / "lib_thumbs.jpg")
    for index, number in enumerate(LIB_ORDER):
        intake = f"INTAKE-MFG-{number:04d}"
        tile = cell(sheet, index % 5, index // 5, 5, 4)
        (made if save(tile, target / f"{intake}.jpg") else skipped).append(intake)
    print(f"{len(made)} thumbnails written; {len(skipped)} cells had no picture: {', '.join(skipped) or 'none'}")


if __name__ == "__main__":
    main(*sys.argv[1:3])
