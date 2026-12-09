#!/usr/bin/env python3
"""Screenshot Package 001 North pages on the live Forge app (1672×941) with ref compare."""

from __future__ import annotations

import asyncio
import os
import subprocess
import sys
from pathlib import Path

from PIL import Image
from playwright.async_api import async_playwright

ROOT = Path(__file__).resolve().parents[1]
REF = ROOT / "tools" / "ui-mockup-north-ref" / "reference"
OUT = ROOT / "docs" / "hoodoo-forge" / "ui-mockup-north" / "screenshots"
BASE = os.environ.get("FORGE_SHOOT_BASE", "http://127.0.0.1:8004")

P009 = {
    "009_Monitor_dashboard": "/forge/monitor",
    "009_Workstation": "/forge/monitor/workstations/FORGE-WS01",
    "009_AI_agents": "/forge/monitor/agents",
    "009_Command_center": "/forge/command",
    "009_Automation_queue": "/forge/monitor/jobs",
    "009_Activity_logs": "/forge/monitor/logs",
    "009_System_health": "/forge/monitor/health",
    "009_Application_status": "/forge/monitor/applications",
}

P010 = {
    "010_Financial_dashboard": "/forge/financials",
    "010_Quotes_list": "/forge/financials/quotes",
    "010_Quote_detail": "/forge/financials/quotes/Q-1047",
    "010_Invoicing_dashboard": "/forge/financials/invoices",
    "010_Invoice_detail": "/forge/financials/invoices/INV-001876",
    "010_Payments_and_credits": "/forge/financials/payments",
}

P011 = {
    "011_Analytics_dashboard": "/forge/reports",
    "011_Report_library": "/forge/reports/library",
    "011_Report_builder": "/forge/reports/builder",
    "011_Financial_reports": "/forge/reports/financial",
    "011_Inventory_reports": "/forge/reports/inventory",
    "011_Production_performance": "/forge/reports/production",
}

P007 = {
    "Equipment_and_quality_composite_board": "/forge/equipment",
    "007_Equipment_dashboard": "/forge/equipment",
    "007_Equipment_workspace": "/forge/equipment/EQ-EMB-002",
    "007_Preventive_maintenance": "/forge/equipment/maintenance",
    "007_Maintenance_history": "/forge/equipment/EQ-EMB-002/history",
    "007_QC_dashboard": "/forge/quality",
    "007_Inspection": "/forge/quality/inspections/WO-8841",
    "007_Defects": "/forge/quality/defects",
}

P008 = {
    "008_Document_dashboard": "/forge/documents",
    "008_Dropbox_explorer": "/forge/documents/explorer",
    "008_Preview_and_revisions": "/forge/documents/preview",
    "008_Templates": "/forge/documents/templates",
    "008_SOP": "/forge/documents/sops",
    "008_Design_library": "/forge/documents/design-library",
}

P005 = {
    "Staff_directory": "/forge/customers",
    "Customer_workspace": "/forge/customers/C-0017",
    "Customer_portal": "/forge/customers/C-0017/portal",
    "Product_approval": "/forge/approvals/review",
    "Branding_library": "/forge/customers/C-0017/branding",
    "Communications": "/forge/customers/C-0017/communications",
}

P004 = {
    "Inventory_dashboard": "/forge/inventory",
    "Inventory_item": "/forge/inventory/items/UPC-001",
    "Purchase_orders": "/forge/purchasing",
    "Roll_lot_color": "/forge/inventory/rolls",
    "Stock_movements": "/forge/inventory/movements",
}

P003 = {
    "Production_Dashboard": "/forge/production",
    "Shop_Floor": "/forge/production/shop-floor",
    "Work_Order": "/forge/production/work-orders/WO-10458",
    "Routing": "/forge/production/routing/RT-UPC-001",
    "Scheduling": "/forge/production/scheduling",
    "Finished_Goods": "/forge/production/finished-goods",
}

P002 = {
    "Orders_List": "/forge/orders",
    "Create_Order": "/forge/orders/new",
    "Order_Workspace": "/forge/orders/HF-10458",
    "Approvals_Dashboard": "/forge/approvals",
    "Customer_Approval_Portal": "/portal/AP-10458",
}

P001 = {
    "01_Dashboard": "/forge",
    "02_Product_List": "/forge/products",
    "03_Product_Workspace": "/forge/products/UPC-100",
    "04_Variants_and_Sizing": "/forge/products/UPC-100/variants",
    "05_Materials_and_Colors": "/forge/materials",
    "06_Files_and_Artwork": "/forge/products/UPC-100/files",
    "07_3D_Configurator": "/forge/products/JER-200/configurator",
}


def _staff_login() -> tuple[str, str]:
    email = os.environ.get("FORGE_SHOOT_EMAIL", "")
    password = os.environ.get("FORGE_SHOOT_PASSWORD", "")
    if email and password:
        return email, password
    for var in ("BOOTSTRAP_STAFF_EMAIL", "BOOTSTRAP_STAFF_USERNAME"):
        try:
            email = subprocess.check_output(
                ["docker", "exec", "hoodoo_api", "printenv", var], text=True
            ).strip()
        except (subprocess.CalledProcessError, FileNotFoundError):
            email = ""
        if email:
            break
    try:
        password = subprocess.check_output(
            ["docker", "exec", "hoodoo_api", "printenv", "BOOTSTRAP_STAFF_PASSWORD"], text=True
        ).strip()
    except (subprocess.CalledProcessError, FileNotFoundError):
        password = ""
    if not email or not password:
        raise SystemExit("Set FORGE_SHOOT_EMAIL/FORGE_SHOOT_PASSWORD or run with hoodoo_api bootstrap env.")
    return email, password


async def _login(page, base: str) -> None:
    login_id, password = _staff_login()
    await page.goto(f"{base}/login?next=/forge", wait_until="networkidle", timeout=120_000)
    await page.fill("#login-id", login_id, timeout=15_000)
    await page.fill("#login-password", password)
    await page.click('button[type="submit"], input[type="submit"]')
    await page.wait_for_timeout(1500)


def _composite(ref_path: Path, live_path: Path, out_path: Path) -> None:
    if not ref_path.is_file():
        return
    ref = Image.open(ref_path).convert("RGB").resize((1672, 941))
    live = Image.open(live_path).convert("RGB").resize((1672, 941))
    canvas = Image.new("RGB", (1672, 941 * 2 + 10), (196, 48, 48))
    canvas.paste(ref, (0, 0))
    canvas.paste(live, (0, 951))
    thumb = canvas.resize((1254, int((941 * 2 + 10) * 0.75)), Image.Resampling.LANCZOS)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    thumb.save(out_path)


async def main() -> int:
    base = os.environ.get("FORGE_SHOOT_BASE", BASE)
    OUT.mkdir(parents=True, exist_ok=True)
    if sys.argv[:1] == ["--p011"]:
        keys = sys.argv[2:] or list(P011)
        page_map = P011
    elif sys.argv[:1] == ["--p010"]:
        keys = sys.argv[2:] or list(P010)
        page_map = P010
    elif sys.argv[:1] == ["--p009"]:
        keys = sys.argv[2:] or list(P009)
        page_map = P009
    elif sys.argv[:1] == ["--p008"]:
        keys = sys.argv[2:] or list(P008)
        page_map = P008
    elif sys.argv[:1] == ["--p007"]:
        keys = sys.argv[2:] or list(P007)
        page_map = P007
    elif sys.argv[:1] == ["--p005"]:
        keys = sys.argv[2:] or list(P005)
        page_map = P005
    elif sys.argv[:1] == ["--p004"]:
        keys = sys.argv[2:] or list(P004)
        page_map = P004
    elif sys.argv[:1] == ["--p003"]:
        keys = sys.argv[2:] or list(P003)
        page_map = P003
    elif sys.argv[:1] == ["--p002"]:
        keys = sys.argv[2:] or list(P002)
        page_map = P002
    else:
        keys = sys.argv[1:] or list(P001)
        page_map = P001
    errs: list[str] = []
    async with async_playwright() as p:
        browser = await p.chromium.launch()
        page = await browser.new_page(viewport={"width": 1672, "height": 941})
        page.on("console", lambda m: m.type == "error" and errs.append(m.text))
        page.on("pageerror", lambda e: errs.append(str(e)))
        await _login(page, base)
        for key in keys:
            path = page_map[key]
            await page.goto(base + path, wait_until="networkidle", timeout=120_000)
            await page.wait_for_timeout(800)
            live = OUT / f"live_{key}.png"
            await page.screenshot(path=str(live), full_page=False)
            ref = REF / f"{key}.jpg"
            cmp_path = OUT / f"cmp_{key}.png"
            _composite(ref, live, cmp_path)
            print(key, "->", live.name, "compare", cmp_path.name if cmp_path.is_file() else "no-ref")
        await browser.close()
    if errs:
        print("console errors:", *errs[:15], sep="\n")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))