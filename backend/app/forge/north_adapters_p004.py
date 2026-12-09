"""Package 004 view-models (North reference inventory & purchasing shapes)."""
from __future__ import annotations
from copy import deepcopy
from typing import Any
from sqlalchemy import select
from sqlalchemy.orm import Session

INV_STATS = [('box', '14,260', 'On Hand', 'green'), ('upload', '2,480', 'Allocated', 'blue'), ('shopping-cart', '1,920', 'On Order', 'yellow'), ('triangle-alert', '37', 'Low Stock', 'red'), ('wrench', '6', 'Out of Stock', 'orange')]

INV_TABS = [('box', 'Inventory'), ('layers', 'Materials Library'), ('settings', 'Components'), ('box', 'Finished Goods'), ('arrow-left-right', 'Stock Movements'), ('shopping-cart', 'Reorder & Purchasing'), ('users', 'Suppliers')]

CAT_CLS = {'Webbing': 'ct-purple', 'Fabric': 'ct-blue', 'Hardware': 'ct-gray', 'Thread': 'ct-orange', 'Consumable': 'ct-teal'}

INVENTORY = [{'sku': 'PIA-T-5038', 'img': 'inv-1', 'name': 'Type 3 Webbing – 1.5"', 'sub': 'PIA-T-5038 • 14 Colors', 'cat': 'Webbing', 'oh': '1,240 yd', 'al': '320 yd', 'av': '920 yd', 'ro': '500 yd', 'st': 'In Stock'}, {'sku': 'HF-NT-420D', 'img': 'inv-2', 'name': 'Nylon 420D – DWR', 'sub': 'Black • 58" Wide', 'cat': 'Fabric', 'oh': '680 yd', 'al': '120 yd', 'av': '560 yd', 'ro': '300 yd', 'st': 'In Stock'}, {'sku': 'HF-NT-1000D', 'img': 'inv-3', 'name': 'Nylon 1000D – Cordura', 'sub': 'Black • 60" Wide', 'cat': 'Fabric', 'oh': '310 yd', 'al': '60 yd', 'av': '250 yd', 'ro': '250 yd', 'st': 'Low Stock'}, {'sku': 'HF-ZIP-YKK8', 'img': 'inv-4', 'name': 'YKK Zipper – #8', 'sub': 'Vislon • 2-Way • Black', 'cat': 'Hardware', 'oh': '420 ea', 'al': '185 ea', 'av': '235 ea', 'ro': '200 ea', 'st': 'In Stock'}, {'sku': 'HF-BKL-25', 'img': 'inv-5', 'name': 'Side Release Buckle – 1"', 'sub': 'Acetal • Black', 'cat': 'Hardware', 'oh': '1,850 ea', 'al': '600 ea', 'av': '1,250 ea', 'ro': '500 ea', 'st': 'In Stock'}, {'sku': 'HF-THR-40', 'img': 'inv-6', 'name': 'Thread – Tex 40', 'sub': 'Polyester • Black', 'cat': 'Thread', 'oh': '28 spool', 'al': '6 spool', 'av': '22 spool', 'ro': '10 spool', 'st': 'In Stock'}, {'sku': 'HF-SUB-PAP', 'img': 'inv-7', 'name': 'Dye-Sub Paper – 44"', 'sub': 'Roll • 100 m', 'cat': 'Consumable', 'oh': '6 roll', 'al': '2 roll', 'av': '4 roll', 'ro': '4 roll', 'st': 'Low Stock'}, {'sku': 'HF-INK-6200', 'img': 'inv-8', 'name': 'Epson 6200 Ink Set', 'sub': 'CMYK • 1.6 L Each', 'cat': 'Consumable', 'oh': '3 set', 'al': '0 set', 'av': '3 set', 'ro': '2 set', 'st': 'In Stock'}]

INV_DETAIL = [('SKU:', 'PIA-T-5038'), ('Category:', 'Webbing'), ('Material:', 'Type 3 (Mil-Spec)'), ('Width:', '1.5" (38 mm)'), ('Colors:', '14'), ('UoM:', 'Yard'), ('Location:', 'A-01-03'), ('Cost:', '$1.28 / yd'), ('Reorder At:', '500 yd'), ('Reorder Qty:', '1,000 yd')]

INV_SW = ['#111', '#AAA', '#A27A4C', '#3E4E2C', '#C81E1E', '#FF7A00', '#F2B705', '#1B5FD6', '#7C3AED']

INV_SUMMARY = [('On Hand:', '1,240 yd'), ('Allocated:', '320 yd'), ('Available:', '920 yd'), ('On Order:', '1,000 yd'), ('Reorder At:', '500 yd'), ('Reorder Qty:', '1,000 yd')]

INV_MOVES = [('+', 'Receipt – PO-8831', '+1,000 yd', 'Dec 3, 2026'), ('-', 'Issue – WO-10458', '−120 yd', 'Dec 2, 2026'), ('-', 'Issue – WO-10447', '−200 yd', 'Dec 1, 2026'), ('+', 'Receipt – PO-8820', '+500 yd', 'Nov 28, 2026')]

ITEM_STATS = [('box', '256', 'On Hand', 'green'), ('lock', '48', 'Reserved', 'orange'), ('circle-check', '208', 'Available', 'yellow'), ('history', '14', 'Open Orders', 'orange'), ('shopping-cart', '1', 'On Order', 'white'), ('chart-no-axes-column-increasing', '32', '30-Day Usage', 'white')]

ITEM_TABS = [('layout-grid', 'Item Details'), ('layout-grid', 'Stock by Color/Unit'), ('package-check', 'Lots & History'), ('settings', 'Usage / BOM'), ('clipboard-list', 'Movements'), ('file-text', 'Files & Documents')]

ITEM = {'sku': 'UPC-001', 'name': 'Ultimate Paw Covers (Snowmachine Gauntlets)', 'cat': 'Snowmobile Accessories', 'type': 'Finished Good', 'unit': 'Pair', 'rev': 'Rev C', 'desc': 'Heavy-duty snowmachine gauntlets for cold weather. Insulated, weatherproof, with molded cuff and quick-attach strap system.', 'colors': [('#111', 'Black', 96, 20, 76, 0, 40), ('#FF9A00', 'Orange', 54, 12, 42, 60, 40), ('#888', 'Gray', 38, 8, 30, 0, 30), ('#1B5FD6', 'Blue', 28, 4, 24, 0, 20), ('#D8343A', 'Red', 20, 4, 16, 0, 20), ('camo', 'Camo', 20, 0, 20, 0, 20)], 'supply': [('Reorder Point:', '40 pair / color'), ('Order Quantity:', '100 pair'), ('Lead Time:', '7–10 days'), ('Preferred Supplier:', 'ASC Textiles'), ('Last Cost:', '$32.50 / pair'), ('Avg. Cost (90d):', '$31.85 / pair'), ('Landed Cost:', '$34.20 / pair')], 'sizes': [('S', 16, 8, 6, 4, 4, 4, 42), ('M', 24, 14, 10, 8, 6, 6, 68), ('L', 28, 16, 12, 8, 6, 6, 76), ('XL', 20, 10, 6, 6, 4, 4, 50), ('XXL', 8, 6, 4, 2, 0, 0, 20)], 'bom': [('1680D Ballistic Nylon (Outer)', 'FAB-1680', '0.75 yd', 'yd'), ('Insulation (200g Thinsulate)', 'INS-200', '0.50 yd', 'yd'), ('Liner Fleece (Micro 200)', 'LIN-200', '0.50 yd', 'yd'), ('Webbing 1" (Black)', 'WEB-1B', '2.50 ft', 'ft'), ('Buckle Set (Male/Female)', 'BKL-QA', '1.00 set', 'set'), ('Thread (Nylon #69)', 'THR-69', '12.00 ft', 'ft')], 'files': [('pdf', 'UPC-001_BOM_RevC.pdf', 'PDF', '431 KB'), ('zip', 'UPC-001_Patterns.zip', 'ZIP', '12.4 MB'), ('ai', 'UPC-001_Cut_Files.ai', 'AI', '6.8 MB'), ('pdf', 'UPC-001_Sewing_Instructions.pdf', 'PDF', '2.1 MB'), ('ai', 'UPC-001_Artwork_Print.ai', 'AI', '18.9 MB'), ('mp4', 'UPC-001_3D_Visualization.mp4', 'MP4', '25.6 MB')], 'lots': [('LOT-UPC-026', 'Dec 08, 2026', 60, 'Production (WO-10458)', 'Active'), ('LOT-UPC-025', 'Dec 01, 2026', 60, 'Production (WO-10421)', 'Active'), ('LOT-UPC-024', 'Nov 20, 2026', 40, 'Production (WO-10389)', 'Active'), ('LOT-UPC-023', 'Nov 10, 2026', 50, 'Production (WO-10344)', 'Consumed'), ('LOT-UPC-022', 'Oct 30, 2026', 40, 'Production (WO-10318)', 'Consumed')], 'moves': [('Dec 10, 2026 08:14', 'Ship', '-12', 'FG-A1', 'Shipping', 'SO-46891', 'M. Carter'), ('Dec 09, 2026 14:27', 'Reserve', '+8', 'Available', 'Reserved', 'WO-10472', 'J. Miller'), ('Dec 08, 2026 11:03', 'Receive', '+60', 'Production', 'FG-A1', 'WO-10458', 'S. Rummel'), ('Dec 06, 2026 09:18', 'Adjust', '-2', 'FG-A1', 'Adjust (Damage)', 'ADJ-1036', 'Q. Lewis'), ('Dec 05, 2026 15:42', 'Transfer', '+10', 'FG-A2', 'FG-A1', 'TR-1284', 'J. Miller')]}

MOVE_CLS = {'Ship': 'mv-red', 'Reserve': 'mv-yellow', 'Receive': 'mv-green', 'Adjust': 'mv-blue', 'Transfer': 'mv-purple'}

PO_STATS = [('file-text', '28', 'Open POs', 'white'), ('truck', '12', 'In Transit', 'blue'), ('box', '8', 'Receiving', 'white'), ('circle-check', '346', 'Received (30d)', 'green'), ('dollar-sign', '$87,430', 'Open Value', 'white'), ('chart-no-axes-column-increasing', '$264,910', 'YTD Spend', 'orange')]

PO_TABS = [('shopping-cart', 'Purchase Orders'), ('users', 'Suppliers'), ('box', 'Receiving'), ('boxes', 'Items to Order'), ('triangle-alert', 'Reorder Alerts (14)'), ('chart-no-axes-column-increasing', 'Spend & History')]

POS = [('PO-10784', 'Quest Outfitters', '500D Cordura®, Webbing, Hook & Loop', 'Fabrics / Trim', '$8,412.50', 'In Transit', 'Dec 08, 2026', 'Dec 12, 2026', '0 / 6', 0), ('PO-10783', 'RipstopByTheRoll', '70D Ripstop, Lining, Zippers (YKK)', 'Fabrics / Hardware', '$3,965.20', 'Receiving', 'Dec 07, 2026', 'Dec 10, 2026', '4 / 7', 57), ('PO-10782', 'Pacific Webbing', 'Type III Webbing (1", 1.5", 2"), Buckles', 'Webbing / Hardware', '$6,289.00', 'Open', 'Dec 06, 2026', 'Dec 15, 2026', '0 / 5', 0), ('PO-10781', 'Seattle Fabrics', 'Softshell, Fleece, Liner Fabric (BLK/GRY)', 'Fabrics', '$4,172.80', 'Received', 'Dec 05, 2026', 'Dec 08, 2026', '5 / 5', 100), ('PO-10780', 'YKK USA', '#8 Zippers, Sliders, Pulls (Black/Orange)', 'Hardware', '$2,489.60', 'Received', 'Dec 04, 2026', 'Dec 07, 2026', '6 / 6', 100), ('PO-10779', 'Tandy Leather', 'Reinforcement Leather, 6–8 oz (Black)', 'Leather / Reinforce', '$1,386.00', 'Closed', 'Dec 01, 2026', 'Dec 05, 2026', '3 / 3', 100)]

PO_STATUS = {'In Transit': ('ps-blue', 'truck'), 'Receiving': ('ps-green2', 'truck'), 'Open': ('ps-yellow', 'clock-3'), 'Received': ('ps-green', 'circle-check'), 'Closed': ('ps-gray', 'circle-check')}

PO_LINES = [('500D Cordura® Nylon – 59" Wide', 'CORD-500D-BLK', '#111', 'Black', 'YD', '100.0', '$12.80', '$1,280.00'), ('500D Cordura® Nylon – 59" Wide', 'CORD-500D-ORG', '#FF7A00', 'Orange', 'YD', '50.0', '$13.20', '$660.00'), ('Loop Hook & Loop – 2" (50 yd Roll)', 'HVL-2-BLK', '#111', 'Black', 'ROLL', '10.0', '$28.50', '$285.00'), ('Hook Hook & Loop – 2" (50 yd Roll)', 'HVH-2-BLK', '#111', 'Black', 'ROLL', '10.0', '$28.50', '$285.00'), ('Nylon Webbing – 1.5" Type III (B.S. 5,500 lb)', 'WEB-1.5-BLK', '#111', 'Black', 'FT', '500.0', '$0.68', '$340.00'), ('Nylon Webbing – 2" Type III (B.S. 6,000 lb)', 'WEB-2.0-BLK', '#111', 'Black', 'FT', '600.0', '$0.72', '$432.00')]

ROLL_STATS = [('database', '112', 'Material Rolls', 'orange'), ('boxes', '7,842.5 yd', 'Total On Hand', 'orange'), ('triangle-alert', '6', 'Low Stock', 'red'), ('barcode', '14', 'Lots (Active)', 'white'), ('circle-check', '98.7%', 'Inventory Accuracy', 'yellow'), ('shopping-cart', '3', 'Open POs', 'white'), ('truck', '2', 'Receiving', 'white'), ('box', '42', 'Reserved', 'orange'), ('spool', '26', 'In Production', 'white')]

ROLLS = [('R-100145', '500D Cordura®  PU (DWR)', 'LOT-26-1043', '#111', 'Black', '60"', '200.0', '178.5', '40.0', '138.5', 'A-01-02'), ('R-100146', '500D Cordura®  PU (DWR)', 'LOT-26-1043', '#888', 'Gray', '60"', '200.0', '200.0', '0.0', '200.0', 'A-01-03'), ('R-100147', '500D Cordura®  PU (DWR)', 'LOT-26-1044', '#4B5A2A', 'OD Green', '60"', '200.0', '156.0', '24.0', '132.0', 'A-01-04'), ('R-100148', '420D Nylon  Ripstop (DWR)', 'LOT-26-1045', '#FF6A00', 'Blaze Orange', '60"', '300.0', '300.0', '64.0', '236.0', 'A-02-01'), ('R-100149', '420D Nylon  Ripstop (DWR)', 'LOT-26-1045', '#1B5FD6', 'Royal Blue', '60"', '300.0', '180.0', '36.0', '144.0', 'A-02-02'), ('R-100150', '4-Way Stretch Softshell', 'LOT-26-1046', '#111', 'Black', '58"', '150.0', '142.5', '20.0', '122.5', 'A-03-01'), ('R-100151', '4-Way Stretch Softshell', 'LOT-26-1046', '#E3262B', 'Red', '58"', '150.0', '150.0', '0.0', '150.0', 'A-03-02'), ('R-100152', 'Fleece (300g)', 'LOT-26-1047', '#888', 'Gray', '60"', '100.0', '92.0', '12.0', '80.0', 'A-04-01'), ('R-100153', 'Webbing – Type 3 (PIA-T-5038)', 'LOT-26-1048', '#111', 'Black', '1.50"', '500.0', '500.0', '100.0', '400.0', 'B-01-01'), ('R-100154', 'YKK® Zipper (Coil #5)', 'LOT-26-1049', '#111', 'Black', '—', '200.0', '200.0', '50.0', '150.0', 'C-01-01')]

ROLL_DETAIL = [('Lot / Batch:', 'LOT-26-1043'), ('Supplier:', 'Invista Textiles'), ('PO Reference:', 'PO-42671'), ('Received:', 'Nov 28, 2026'), ('Location:', 'A-01-02 (Rack A / Shelf 2)'), ('Width:', '60" (152.4 cm)'), ('Original Length:', '200.0 yd'), ('On Hand:', '178.5 yd (163.1 m)'), ('Reserved:', '40.0 yd'), ('Available:', '138.5 yd'), ('Unit:', 'Yard'), ('Cost / yd:', '$11.85'), ('Total Value:', '$2,116.73')]

ROLL_USE = [('roll-b1', 'Ultimate Paw Covers (Snowmobile Gauntlets)', 'UPC-100', '2.75 yd / pair'), ('roll-b2', 'Summit Shell Jacket', 'APP-200', '2.50 yd / jacket'), ('roll-b3', 'Team Jersey (Over Size)', 'JER-300', '1.10 yd / jersey')]

ROLL_TRACE = [('truck', 'Supplier:', 'Invista Textiles'), ('file-text', 'PO:', 'PO-42671'), ('clipboard-check', 'Receipt:', 'RCV-88741 (Nov 28, 2026)'), ('search', 'QA Inspection:', 'QA-6621 (Pass)'), ('package-check', 'Released to Inventory:', 'Nov 28, 2026')]

ROLL_TX = [('Dec 10, 2026', 'Reserve', '-40.0', 'WO-10458'), ('Dec 9, 2026', 'Issue', '-12.0', 'WO-10451'), ('Dec 8, 2026', 'Issue', '-10.5', 'WO-10449'), ('Nov 28, 2026', 'Receive', '+200.0', 'RCV-88741')]

MV_STATS = [('box', '1,248', 'Transactions', 'orange'), ('file-spreadsheet', '24,860', 'Units In', 'green'), ('arrow-right', '22,913', 'Units Out', 'red'), ('sliders-horizontal', '+327', 'Net Change', 'orange'), ('triangle-alert', '3', 'Exceptions', 'red')]

MV_TABS = [('clipboard-list', 'Movement Ledger'), ('calendar-days', 'Adjustments'), ('circle-plus', 'Reservations'), ('arrow-left-right', 'Transfers'), ('user-round', 'Consumption'), ('trash-2', 'Waste / Scrap'), ('history', 'History')]

MV_TYPE = {'Consumption': ('mt-purple', 'scissors'), 'Receipt': ('mt-green', 'truck'), 'Reservation': ('mt-blue', 'lock'), 'Transfer': ('mt-yellow', 'arrow-right'), 'Waste': ('mt-red', 'trash-2'), 'Adjustment': ('mt-gray', 'sliders-horizontal')}

MOVES = [('Dec 10, 2026 09:58', 'Consumption', 'FAB-SH-500D', '500D Cordura®', '#111', 'Black', '-18.00', 'YD', 'Main Stock', 'WO-10458', 'WO-10458', 'J. Miller', 'Cutting – Gauntlet Shells'), ('Dec 10, 2026 09:12', 'Receipt', 'WEB-1.5-T3', 'Type 3 Webbing 1.5"', '#111', 'Black', '+200.00', 'FT', 'PO Receipt', 'Main Stock', 'PO-8864', 'R. Jensen', 'Received from ASC Supply'), ('Dec 10, 2026 08:47', 'Reservation', 'FAB-DY-260', 'Dye-Sub Poly Jersey', 'camo', 'Summit Camo', '-36.00', 'YD', 'Main Stock', 'Reserved', 'WO-10460', 'S. Rummel', 'Reserve – Team Jersey Set (12)'), ('Dec 9, 2026 16:21', 'Transfer', 'THR-PT-40', 'Poly Thread 40wt', '#FF7A00', 'Orange', '-24.00', 'SPL', 'Main Stock', 'Sew-02', 'TR-1179', 'M. Carter', 'Move to Sewing Station 2'), ('Dec 9, 2026 15:03', 'Consumption', 'WEB-2.0-T3', 'Type 3 Webbing 2.0"', '#111', 'Black', '-12.50', 'FT', 'Main Stock', 'WO-10457', 'WO-10457', 'K. Davis', 'Harness Straps – Gauntlets'), ('Dec 9, 2026 14:28', 'Waste', 'FAB-SH-500D', '500D Cordura®', '#FF7A00', 'Orange', '-1.25', 'YD', 'WO-10458', 'Waste', 'WO-10458', 'K. Davis', 'Cutting scrap / trim waste'), ('Dec 9, 2026 11:06', 'Adjustment', 'ZIP-YKK-8', 'YKK Coil Zipper #8', '#111', 'Black', '+10.00', 'EA', 'Main Stock', 'Main Stock', 'ADJ-0093', 'S. Rummel', 'Inventory count – +10 found'), ('Dec 8, 2026 17:41', 'Reservation', 'FAB-DY-260', 'Dye-Sub Poly Jersey', '#1B5FD6', 'Royal', '-24.00', 'YD', 'Main Stock', 'Reserved', 'WO-10456', 'J. Miller', 'Reserve – Custom Jerseys (8)'), ('Dec 8, 2026 15:19', 'Receipt', 'FAB-SH-500D', '500D Cordura®', '#555', 'Charcoal', '+120.00', 'YD', 'PO Receipt', 'Main Stock', 'PO-8859', 'R. Jensen', 'Received – Cordura 500D (Rolls)'), ('Dec 7, 2026 16:02', 'Consumption', 'INS-T300', 'Thinsulate™ T300', '#999', 'Gray', '-36.00', 'YD', 'Main Stock', 'WO-10455', 'WO-10455', 'M. Carter', 'Gauntlet Insulation – 12 Pairs'), ('Dec 7, 2026 13:50', 'Transfer', 'FAB-SH-500D', '500D Cordura®', '#D8343A', 'Red', '-40.00', 'YD', 'Main Stock', 'Print-01', 'TR-1178', 'K. Davis', 'Move to Print Prep (Dye-Sub)'), ('Dec 6, 2026 10:24', 'Adjustment', 'ELAS-1.0', 'Elastic 1.0"', '#111', 'Black', '-5.00', 'FT', 'Main Stock', 'Main Stock', 'ADJ-0092', 'S. Rummel', 'Count variance – -5 (shrinkage)')]

MV_LINKS = [('clipboard-list', 'Work Order:', 'WO-10458', True), ('pdf', 'Cut Plan – Paw Cover L.pdf', '', False), ('ai', 'Pattern – Gauntlet Shell (L).ai', '', False), ('clo', 'CLO3D Model – Paw Cover.zprj', '', False), ('pdf', 'Material Spec – 500D Cordura.pdf', '', False)]

def _base() -> dict[str, Any]:
    return {
        "INV_STATS": INV_STATS,
        "INV_TABS": INV_TABS,
        "CAT_CLS": CAT_CLS,
        "INVENTORY": INVENTORY,
        "INV_DETAIL": INV_DETAIL,
        "INV_SW": INV_SW,
        "INV_SUMMARY": INV_SUMMARY,
        "INV_MOVES": INV_MOVES,
        "ITEM_STATS": ITEM_STATS,
        "ITEM_TABS": ITEM_TABS,
        "ITEM": ITEM,
        "MOVE_CLS": MOVE_CLS,
        "PO_STATS": PO_STATS,
        "PO_TABS": PO_TABS,
        "POS": POS,
        "PO_STATUS": PO_STATUS,
        "PO_LINES": PO_LINES,
        "ROLL_STATS": ROLL_STATS,
        "ROLLS": ROLLS,
        "ROLL_DETAIL": ROLL_DETAIL,
        "ROLL_USE": ROLL_USE,
        "ROLL_TRACE": ROLL_TRACE,
        "ROLL_TX": ROLL_TX,
        "MV_STATS": MV_STATS,
        "MV_TABS": MV_TABS,
        "MV_TYPE": MV_TYPE,
        "MOVES": MOVES,
        "MV_LINKS": MV_LINKS,
    }

def inventory_dashboard_page() -> dict[str, Any]:
    return {"title": "Inventory & Materials", "sub": "board", **_base()}

def inventory_item_page(sku: str) -> dict[str, Any] | None:
    it = deepcopy(ITEM)
    if sku.upper() == ITEM["sku"].upper():
        return {"title": "Inventory Item", "sub": "items", "it": it, **_base()}
    it['sku'] = sku
    it["name"] = f"TODO item for {sku}"
    return {"title": "Inventory Item", "sub": "items", "it": it, **_base()}

def rolls_page() -> dict[str, Any]:
    return {"title": "Material Roll, Lot & Color Tracking", "sub": "rolls", **_base()}

def movements_page() -> dict[str, Any]:
    return {"title": "Stock Movements & Adjustments", "sub": "movements", **_base()}

def purchase_orders_page() -> dict[str, Any]:
    return {"title": "Purchase Orders", "sub": "orders", **_base()}

def api_inventory():
    return INVENTORY

def api_inventory_item(sku: str):
    page = inventory_item_page(sku)
    return page['it'] if page else ITEM

def api_purchase_orders():
    keys = ("po", "supplier", "description", "category", "total", "status", "ordered", "expected", "received", "progress")
    return [dict(zip(keys, row)) for row in POS]

def api_rolls():
    keys = ("id", "material", "lot", "color_hex", "color", "width", "length", "on_hand", "reserved", "available", "location")
    return [dict(zip(keys, row)) for row in ROLLS]

def api_stock_movements():
    keys = ("when", "type", "code", "description", "color_hex", "color", "qty", "unit", "from", "to", "ref", "user", "reason")
    return [dict(zip(keys, row)) for row in MOVES]
