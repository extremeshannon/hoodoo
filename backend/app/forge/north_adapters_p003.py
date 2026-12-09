"""Package 003 view-models (generated shapes from North reference data.py)."""
from __future__ import annotations
from copy import deepcopy
from decimal import Decimal
from typing import Any
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.mfg.models import MfgProduct
from app.mfg.work_order_models import MfgWorkOrder

PROD_TABS = [('board', 'Production Board', 'clipboard-list', '/forge/production'), ('work-orders', 'Work Orders', 'file-text', '/forge/production/work-orders/WO-10458'), ('scheduling', 'Scheduling', 'calendar-days', '/forge/production/scheduling'), ('shop-floor', 'Shop Floor', 'network', '/forge/production/shop-floor'), ('qc', 'Quality (QC)', 'shield-check', '/forge/quality'), ('finished-goods', 'Finished Goods', 'box', '/forge/production/finished-goods'), ('history', 'Production History', 'history', '/forge/production/history')]

PROD_STATS = [('file-text', '32', 'Work Orders', 'orange'), ('cog', '12', 'In Production', 'blue'), ('shield-check', '6', 'In QC', 'green'), ('box', '8', 'Ready to Ship', 'white'), ('triangle-alert', '4', 'On Hold', 'red')]

KANBAN = [('queue', 'In Queue (8)', 'clipboard-list', [('WO-10472', 'Performance Jersey', 'kb-00', 'Qty: 24', 'Due: Dec 12', None), ('WO-10475', 'Team Hoodie', 'kb-01', 'Qty: 12', 'Due: Dec 13', None), ('WO-10476', 'Jumpsuit', 'kb-02', 'Qty: 6', 'Due: Dec 14', None)]), ('prod', 'In Production (12)', 'clipboard-list', [('WO-10458', 'Performance Jersey', 'kb-10', 'Qty: 12', None, 60), ('WO-10459', 'Paw Covers (L)', 'kb-11', 'Qty: 20', None, 45), ('WO-10460', 'Paw Covers (XL)', 'kb-12', 'Qty: 20', None, 30)]), ('qc', 'In QC (6)', 'shield-check', [('WO-10444', 'Team Jersey', 'kb-20', 'Qty: 12', None, None), ('WO-10447', 'Polo Shirt', 'kb-21', 'Qty: 24', None, None), ('WO-10448', 'Hat / Cap', 'kb-22', 'Qty: 36', None, None)]), ('ship', 'Ready to Ship (8)', 'shield-check', [('WO-10439', 'Jersey – Event', 'kb-30', 'Qty: 12', None, None), ('WO-10440', 'Hoodie – Custom', 'kb-31', 'Qty: 8', None, None), ('WO-10441', 'Paw Covers (M)', 'kb-32', 'Qty: 20', None, None)])]

GANTT_DAYS = ['Dec 1', 'Dec 2', 'Dec 3', 'Dec 4', 'Dec 5', 'Dec 8', 'Dec 9', 'Dec 10', 'Dec 11', 'Dec 12', 'Dec 13', 'Dec 14']

GANTT = [('WO-10458 – Performance Jersey', 0.3, 6.6, 'In Production (60%)', 'g-green'), ('WO-10459 – Paw Covers (L)', 2.3, 4.4, 'In Production (45%)', 'g-blue'), ('WO-10460 – Paw Covers (XL)', 3.9, 4.3, 'In Production (30%)', 'g-blue'), ('WO-10472 – Performance Jersey', 7.6, 3.6, 'Queued', 'g-gray'), ('WO-10475 – Team Hoodie', 8.5, 3.5, 'Queued', 'g-gray')]

WO = {'no': 'WO-10458', 'order': 'HF-10458', 'customer': 'ASC Skydiving', 'product': 'Performance Jersey (Team)', 'qty': 12, 'sizes': 'S(2), M(4), L(4), XL(2)', 'due': 'Dec 10, 2026', 'priority': 'Normal', 'progress': 60, 'phases': [('Design & Artwork', '✓ Dec 3', 'done'), ('Print / Sub', '✓ Dec 4', 'done'), ('Cutting', 'In Progress', 'cur'), ('Sewing', 'Pending', ''), ('QC & Final', 'Pending', '')], 'ops_short': [('1', 'Print / Sublimation', 'Epson 6200', 'Completed', '1:30', '1:24'), ('2', 'Cutting', 'CO₂ Laser 1600×1000', 'In Progress', '0:45', '0:25'), ('3', 'Sewing / Assembly', 'Sewing – Station 1', 'Pending', '2:00', '–'), ('4', 'Finishing / QC', 'QC – Station A', 'Pending', '0:30', '–')], 'ops': [('Print / Sublimation', 'Epson 6200', '1:30', 'Complete'), ('Cut Fabric', 'CO₂ Laser', '0:45', 'Complete'), ('Sew / Assembly', 'Sewing - S1', '2:00', 'In Progress'), ('Add Trim / Labels', 'Sewing - S2', '0:30', 'Pending'), ('QC Inspection', 'QC Station', '0:30', 'Pending'), ('Finish / Press', 'Heat Press', '0:20', 'Pending'), ('Package', 'Pack Station', '0:15', 'Pending'), ('Move to Finished', 'FG Bin', '0:10', 'Pending')], 'instructions': ['Use 4-thread overlock for main seams.', 'Join front and back panels at shoulders.', 'Attach sleeves (match notches).', 'Sew side panels and underarm.', 'Install collar (rib or binding per spec).', 'Add size and care label (inside back neck).', 'Verify stitch length: 10–12 SPI.'], 'refs': [('pdf', 'Jersey_Assembly_v3.pdf'), ('video', 'Assembly_Video.mp4'), ('image', 'Stitch_Specs.pdf')], 'bom': [('FAB-1001', 'Poly Jersey – 180 gsm', 'yd', '14.40', '14.40', '8.64', '5.76'), ('FAB-1002', 'Mesh – Side Panel', 'yd', '3.00', '3.00', '1.50', '1.50'), ('SUB-INK', 'Dye-Sub Ink Set (CMYK)', 'set', '1.00', '1.00', '0.60', '0.40'), ('THR-40', 'Thread – Tex 40 (Blk)', 'spool', '2.00', '2.00', '1.00', '1.00'), ('LBL-001', 'Size Label (S–XL)', 'ea', '12.00', '12.00', '6.00', '6.00'), ('LBL-002', 'Care Label', 'ea', '12.00', '12.00', '6.00', '6.00'), ('PKG-001', 'Poly Bag – 12×15', 'ea', '12.00', '12.00', '0.00', '12.00')], 'equipment': [('printer', 'Epson SureColor 6200', 'Available'), ('laser', 'CO₂ Laser 1600×1000', 'Available'), ('sewing-machine', 'Sewing – Station 1', 'In Use (WO-10458)'), ('printer-3d', 'Heat Press – 16×20', 'Available')], 'people': [('Lead / Sewing', 'J. Miller', 'Active'), ('Sewing', 'K. Brown', 'Active'), ('QC', '–', ''), ('Packaging', '–', '')], 'checks': [('Print Quality – Color / Registration', 'done'), ('Cut Accuracy – Panels / Notches', 'done'), ('Sewing Quality – Seams / Stitching', 'cur'), ('Fit / Measurement – Random Check', ''), ('Final Inspection – Overall / Labels', ''), ('Packaging – Count / Condition', '')], 'history': [('Dec 3, 10:24', 'Operation 1 complete – Print', 'g'), ('Dec 3, 11:10', 'Operation 2 complete – Cut', 'g'), ('Dec 3, 11:15', 'Operation 3 started – Sew', 'b'), ('Dec 3, 09:42', 'Materials allocated', 'x'), ('Dec 3, 09:40', 'Work order released to production', 'x')]}

SHOP_STATS = [('circle-play', '12', 'Active WOs', 'green'), ('list', '6', 'In Queue', 'blue'), ('circle-check', '4', 'Completing', 'yellow'), ('triangle-alert', '2', 'Blocked', 'red'), ('box', '24', 'Units Today', 'white'), ('calendar-days', '86%', 'Shift Efficiency', 'orange')]

SHOP_TABS = [('layout-grid', 'Active Production (12)'), ('file-text', 'In Queue (6)'), ('triangle-alert', 'Blocked (2)'), ('circle-check', 'Completed Today (14)'), ('printer', 'All Work Orders')]

SHOP_WOS = [{'no': 'WO-10458', 'status': 'In Production', 'prod': 'Performance Jersey', 'pri': 'P1', 'po': 'ASC-7834', 'cust': 'ASC Skydiving', 'qty': '12', 'done': '(6/12)', 'due': 'Dec 10, 2026', 'img': 'sf-1', 'steps': [('Print / Sublimation', 'done', '0:42'), ('Cut Panels (CNC)', 'done', '0:28'), ('Sewing / Assembly', 'cur', '00:46'), ('QC / Inspection', '', ''), ('Trim / Finish', '', ''), ('Pack / Label', '', '')], 'progress': 50, 'op': 'J. Miller', 'ws': 'Sew-01', 'rem_label': 'Est. Remaining', 'rem': '1:20', 'start': 'Start / Resume'}, {'no': 'WO-10460', 'status': 'In Queue', 'prod': 'Team Hoodie', 'pri': 'P2', 'po': 'ASC-7835', 'cust': 'ASC Skydiving', 'qty': '24', 'done': '(0/24)', 'due': 'Dec 14, 2026', 'img': 'sf-2', 'steps': [('Print / Embroidery', 'next', ''), ('Cut Panels (CNC)', '', ''), ('Sewing / Assembly', '', ''), ('QC / Inspection', '', ''), ('Trim / Finish', '', ''), ('Pack / Label', '', '')], 'progress': 0, 'op': 'Unassigned', 'ws': 'Print-01', 'rem_label': 'Est. Time', 'rem': '3:40', 'start': 'Start'}, {'no': 'WO-10459', 'status': 'In Production', 'prod': 'Paw Covers (L)', 'pri': 'P2', 'po': 'ASC-7836', 'cust': 'ASC Skydiving', 'qty': '20', 'done': '(9/20)', 'due': 'Dec 12, 2026', 'img': 'sf-3', 'steps': [('Cut Material (Laser)', 'done', '0:26'), ('Edge / Prep', 'done', '0:18'), ('Sewing / Assembly', 'cur', '00:32'), ('QC / Inspection', '', ''), ('Pack / Label', '', '')], 'progress': 45, 'op': 'S. Rummel', 'ws': 'Sew-02', 'rem_label': 'Est. Remaining', 'rem': '1:05', 'start': 'Start / Resume'}]

SHOP_SUMMARY = [('briefcase', '12', 'Active WOs'), ('layout-grid', '6', 'Workstations'), ('users', '5', 'Operators'), ('circle-check', '14', 'Completed Today'), ('box', '24', 'Units Produced'), ('gauge', '86%', 'Shift Efficiency')]

ROUTING = {'id': 'RT-UPC-001', 'product': 'Ultimate Paw Cover', 'code': 'UPC-001', 'variant': 'Standard (All Sizes)', 'rev': 'B', 'labor': '1.75 hr  (1 hr  45 min)', 'ops': [('10', 'Cut Materials', '0.25 hr'), ('20', 'Prep & Mark', '0.10 hr'), ('30', 'Sublimate / Print', '0.25 hr'), ('40', 'Sew Assembly', '0.60 hr'), ('50', 'Add Hardware', '0.15 hr'), ('60', 'Final Trim & Inspect', '0.10 hr'), ('70', 'QC & Measurements', '0.10 hr'), ('80', 'Pack & Label', '0.10 hr')], 'steps': ['Verify work order, size, colorway and revision.', 'Pull and stage required materials from inventory (see list).', 'Load pattern set: UPC-001_RevB_Laser or UPC-001_RevB_CNC.', 'Cut fabric and components per pattern (nesting layout vB).', 'Label all cut pieces by size and keep as a matched kit.'], 'materials': [('#1A1A1A', 'PIA-T-5038 Webbing (1.5")', '0.50 yd'), ('#8A8D91', 'HF-NT-420D Nylon 420D DWR', '0.75 yd'), ('#FF7A00', 'HF-NT-1000D Cordura 1000D', '0.25 yd'), ('#8A8D91', 'HF-THR-40 Thread – Tex 40', '0.02 spool')], 'tools': [('Equipment', 'CO₂ Laser 1600 × 1000'), ('Tooling', 'Cutting Knife / Shears'), ('Tooling', 'Pattern Kit – UPC-001'), ('PPE', 'Eye Protection, Hearing (Laser)')], 'safety': ['Follow laser cutter safety procedures.', 'Wear eye protection when handling materials.', 'Keep work area clear and free of loose material.', 'Verify ventilation is active (laser exhaust).'], 'qc': [(True, 'All pieces cut to correct revision (Rev B).'), (False, 'No frayed or burned edges.'), (False, 'Piece count matches cut list.'), (False, 'Proper labels applied (size / colorway).')], 'files': [('pdf', 'UPC-001_Routing_RevB.pdf', '1.2 MB'), ('ai', 'UPC-001_Artwork.ai', '12.4 MB'), ('dxf', 'UPC-001_Patterns.dxf', '4.8 MB'), ('png', 'UPC-001_Layout_vB.png', '2.1 MB'), ('pdf', 'Cut_List_RevB.pdf', '0.6 MB'), ('jpg', 'Reference_Photos.jpg', '3.4 MB')], 'revs': [('B', 'Pattern update, cut layout vB', 'SJ', 'Dec 3, 2026'), ('A', 'Initial release', 'SJ', 'Nov 28, 2026')]}

ROUTING_TABS = [('network', 'Routing & Instructions'), ('list', 'Operations Overview'), ('layers', 'BOM & Materials'), ('clock-3', 'Labor & Cost'), ('shield-check', 'Quality & Checks'), ('image', 'Files & Artwork')]

SCHED_STATS = [('file-text', '32', 'Scheduled', 'orange'), ('play', '12', 'In Production', 'green'), ('shield-check', '18', 'On Track', 'green'), ('triangle-alert', '4', 'At Risk', 'red'), ('calendar-days', '2', 'Overdue', 'red'), ('chart-no-axes-column-increasing', '87%', 'Capacity', 'orange')]

SCHED_TABS = [('list', 'Schedule (Gantt)'), ('calendar-days', 'Calendar'), ('user-round', 'Workload'), ('box', 'Capacity'), ('boxes', 'Resources'), ('triangle-alert', 'Conflicts (2)'), ('settings', 'Settings')]

SCHED_DAYS = ['Tue 12/1', 'Wed 12/2', 'Thu 12/3', 'Fri 12/4', 'Mon 12/7', 'Tue 12/8', 'Wed 12/9', 'Thu 12/10', 'Fri 12/11', 'Mon 12/14']

SCHED_GROUPS = [('Dye Sublimation / Print', 'printer', 92, 'y', ['Epson SC-6200 (44")', 'Mike R.'], [(0, 0.38, 4.25, 'WO-10458 – Performance Jersey (12)', 'Print', 'b-blue', 'printer'), (1, 5.55, 3.65, 'WO-10476 – Jumpsuit (6)', 'Print', 'b-yellow', 'printer')]), ('Cutting / Laser', 'sparkles', 78, 'g', ['CO₂ Laser (1600 × 1000)', 'Bambu A1 (3D)'], [(0, 1.15, 3.05, 'WO-10459 – Paw Covers (20)', 'Cut', 'b-green', 'scissors'), (0, 5.05, 3.1, 'WO-10460 – Paw Covers XL (20)', 'Cut', 'b-blue', 'scissors')]), ('Sewing / Assembly', 'sewing-machine', 88, 'y', ['Sewing Station 1', 'Sewing Station 2', 'Team A – Assembly'], [(0, 0.38, 4.25, 'WO-10458 – Performance Jersey (12)', 'Sew / Assemble', 'b-purple', 'sewing-machine'), (1, 4.0, 2.8, '⚠ WO-10444 – Team Jersey (12)', 'Sew', 'b-yellow', 'sewing-machine'), (1, 7.15, 3.1, 'WO-10447 – Polo Shirt (24)', 'Sew', 'b-red', 'sewing-machine')]), ('Finishing / QC / Pack', 'box', 64, 'g', ['Heat Press 1', 'QC Station A', 'Packaging'], [(0, 1.45, 3.75, 'WO-10459 – Paw Covers (20)', 'Press / QC', 'b-green', 'circle-check'), (1, 5.6, 3.6, 'WO-10458 – Performance Jersey (12)', 'Pack', 'b-blue', 'box')])]

SCHED_LOAD = [('Dye Sublimation / Print', 92, 'y'), ('Cutting / Laser', 78, 'g'), ('Sewing / Assembly', 88, 'y'), ('Finishing / QC / Pack', 64, 'g')]

SCHED_ALERTS = [('circle-x', 'red', 'WO-10447 – Past due (1 day)'), ('triangle-alert', 'yellow', 'WO-10444 – Risk of delay (capacity 88%)'), ('triangle-alert', 'yellow', 'Sewing Station 2 – High workload (94%)'), ('info', 'blue', 'WO-10460 – Ready to start (materials allocated)')]

FG_STATS = [('circle-check', '248', 'In Stock', 'green'), ('truck', '36', 'Ready to Ship', 'blue'), ('box', '12', 'On Hold', 'orange'), ('truck', '18', 'Scheduled', 'white'), ('chart-no-axes-column-increasing', '314', 'This Month', 'orange')]

FG = [{'img': 'fg-1', 'name': 'Performance Jersey', 'sku': 'HF-JER-1001', 'wo': 'WO-10458', 'qty': 12, 'sizes': ['S (2)', 'M (4)', 'L (4)', 'XL (2)'], 'colors': ['#111', '#FF7A00', '#F4F4F4'], 'qc': 'Passed', 'loc': 'FG-A1-01', 'done': 'Dec 10, 2026<br>10:24 AM', 'cust': 'ASC Skydiving', 'ship': 'Ready to Ship'}, {'img': 'fg-2', 'name': 'Team Hoodie', 'sku': 'HF-HOD-2001', 'wo': 'WO-10460', 'qty': 24, 'sizes': ['S (6)', 'M (8)', 'L (6)', 'XL (4)'], 'colors': ['#666', '#111'], 'qc': 'Passed', 'loc': 'FG-A1-02', 'done': 'Dec 10, 2026<br>2:37 PM', 'cust': 'ASC Skydiving', 'ship': 'Ready to Ship'}, {'img': 'fg-3', 'name': 'Paw Covers (L)', 'sku': 'HF-PAW-L001', 'wo': 'WO-10459', 'qty': 20, 'sizes': ['L (10)', 'XL (10)'], 'colors': ['#FF7A00', '#111'], 'qc': 'Passed', 'loc': 'FG-A2-01', 'done': 'Dec 9, 2026<br>4:18 PM', 'cust': 'HHIO', 'ship': 'Scheduled'}, {'img': 'fg-4', 'name': 'Hat / Cap', 'sku': 'HF-CAP-1001', 'wo': 'WO-10448', 'qty': 36, 'sizes': ['OS (36)'], 'colors': ['#111', '#666', '#FF7A00'], 'qc': 'Passed', 'loc': 'FG-A2-03', 'done': 'Dec 9, 2026<br>11:03 AM', 'cust': 'HHIO', 'ship': 'Ready to Ship'}, {'img': 'fg-5', 'name': 'Jumpsuit', 'sku': 'HF-JMP-3001', 'wo': 'WO-10476', 'qty': 6, 'sizes': ['S (1)', 'M (2)', 'L (2)', 'XL (1)'], 'colors': ['#E3262B', '#111', '#888'], 'qc': 'Conditional', 'loc': 'FG-HOLD-01', 'done': 'Dec 8, 2026<br>5:42 PM', 'cust': 'ASC Skydiving', 'ship': 'On Hold'}]

FG_BREAKDOWN = [('S', 1, 1, '–', 2), ('M', 2, 2, '–', 4), ('L', 2, 2, '–', 4), ('XL', 1, 1, '–', 2)]

FG_TRACK = [('Production Complete', 'Dec 10, 8:41 AM'), ('Quality Control (Passed)', 'Dec 10, 10:24 AM'), ('Moved to Finished Goods', 'Dec 10, 10:31 AM'), ('Ready to Ship', 'Dec 10, 10:31 AM')]

def _base() -> dict[str, Any]:
    return {
        "PROD_TABS": PROD_TABS,
        "PROD_STATS": PROD_STATS,
        "KANBAN": KANBAN,
        "GANTT_DAYS": GANTT_DAYS,
        "GANTT": GANTT,
        "WO": WO,
        "SHOP_STATS": SHOP_STATS,
        "SHOP_TABS": SHOP_TABS,
        "SHOP_WOS": SHOP_WOS,
        "SHOP_SUMMARY": SHOP_SUMMARY,
        "ROUTING": ROUTING,
        "ROUTING_TABS": ROUTING_TABS,
        "SCHED_STATS": SCHED_STATS,
        "SCHED_TABS": SCHED_TABS,
        "SCHED_DAYS": SCHED_DAYS,
        "SCHED_GROUPS": SCHED_GROUPS,
        "SCHED_LOAD": SCHED_LOAD,
        "SCHED_ALERTS": SCHED_ALERTS,
        "FG_STATS": FG_STATS,
        "FG": FG,
        "FG_BREAKDOWN": FG_BREAKDOWN,
        "FG_TRACK": FG_TRACK,
        "WO": WO,
    }

def production_board_page(db: Session) -> dict[str, Any]:
    ctx = {"title": "Production & Manufacturing", "tab": "board", "sub": "board"}
    ctx.update(_base())
    _merge_work_orders(db, ctx)
    return ctx

def shop_floor_page() -> dict[str, Any]:
    return {"title": "Shop Floor", "sub": "shop-floor", **_base()}

def scheduling_page() -> dict[str, Any]:
    return {"title": "Production Scheduling", "sub": "scheduling", **_base()}

def finished_goods_page() -> dict[str, Any]:
    return {"title": "Finished Goods", "tab": "finished-goods", "sub": "finished-goods", **_base(), "FG_BREAKDOWN": FG_BREAKDOWN, "FG_TRACK": FG_TRACK}

def routing_page(routing_id: str) -> dict[str, Any]:
    r = deepcopy(ROUTING)
    r['id'] = routing_id
    return {"title": "Manufacturing Instructions & Routing", "sub": "work-orders", "r": r, "ROUTING_TABS": ROUTING_TABS, **_base()}

def work_order_page(db: Session, wo_no: str) -> dict[str, Any] | None:
    w = deepcopy(WO)
    if wo_no.upper() == WO["no"].upper():
        return {"title": f"Work Order {wo_no}", "sub": "work-orders", "w": w, **_base()}
    row = db.scalar(select(MfgWorkOrder).where(MfgWorkOrder.number == wo_no))
    if row is None:
        return None
    product = db.get(MfgProduct, row.product_id)
    w.update(
        no=row.number,
        qty=int(row.quantity),
        product=product.name if product else "TODO",
    )
    return {"title": f"Work Order {wo_no}", "sub": "work-orders", "w": w, **_base()}

def _merge_work_orders(db: Session, ctx: dict[str, Any]) -> None:
    rows = db.scalars(select(MfgWorkOrder).order_by(MfgWorkOrder.number.desc()).limit(3)).all()
    if not rows:
        return
    # TODO: reshape kanban from stored work orders

def api_board():
    return {'stats': PROD_STATS, 'kanban': KANBAN, 'gantt': GANTT}

def api_work_order(wo_no: str, db: Session):
    page = work_order_page(db, wo_no)
    return page['w'] if page else WO

def api_finished_goods():
    return FG