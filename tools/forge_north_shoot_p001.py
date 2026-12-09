#!/usr/bin/env python3
"""Screenshot Package 001 North pages on the live Forge app (1672×941)."""

from __future__ import annotations

import asyncio
import os
import sys
from pathlib import Path

from playwright.async_api import async_playwright

ROOT = Path(__file__).resolve().parents[1]
REF = ROOT / "tools" / "ui-mockup-north-ref" / "reference"
OUT = ROOT / "docs" / "hoodoo-forge" / "ui-mockup-north" / "screenshots"
BASE = os.environ.get("FORGE_SHOOT_BASE", "http://127.0.0.1:8004")

P001 = {
    "01_Dashboard": "/forge",
    "02_Product_List": "/forge/products",
    "03_Product_Workspace": "/forge/products/UPC-100",
    "04_Variants_and_Sizing": "/forge/products/UPC-100/variants",
    "05_Materials_and_Colors": "/forge/materials",
    "06_Files_and_Artwork": "/forge/products/UPC-100/files",
    "07_3D_Configurator": "/forge/products/JER-200/configurator",
}


async def main() -> int:
    base = os.environ.get("FORGE_SHOOT_BASE", BASE)
    OUT.mkdir(parents=True, exist_ok=True)
    keys = sys.argv[1:] or list(P001)
    errs: list[str] = []
    async with async_playwright() as p:
        browser = await p.chromium.launch()
        page = await browser.new_page(viewport={"width": 1672, "height": 941})
        page.on("console", lambda m: m.type == "error" and errs.append(m.text))
        page.on("pageerror", lambda e: errs.append(str(e)))
        for key in keys:
            path = P001[key]
            await page.goto(base + path, wait_until="networkidle", timeout=120_000)
            await page.wait_for_timeout(800)
            live = OUT / f"live_{key}.png"
            await page.screenshot(path=str(live), full_page=False)
            ref = REF / f"{key.replace('_and_', '_and_')}.jpg"
            if not ref.is_file():
                alt = REF / f"{key.split('_', 1)[-1]}.jpg"
                ref = alt if alt.is_file() else ref
            print(key, "->", live, "ref", ref.name if ref.is_file() else "MISSING")
        await browser.close()
    if errs:
        print("console errors:", *errs[:15], sep="\n")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))