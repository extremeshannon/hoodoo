"""Package 007 view-models (North equipment & quality)."""
from __future__ import annotations
from copy import deepcopy
from typing import Any

EQ_STATS = [('printer', '24', 'Total Equipment', 'green'), ('circle-check', '20', 'Online', 'green'), ('wrench', '3', 'Maintenance', 'orange'), ('circle-x', '1', 'Offline', 'red')]

EQ_UTIL = [62, 75, 48, 81, 70, 88, 74]

EQ_LIST = [('embroidery', 'Embroidery Machine #2', 'EQ-EMB-002', 'Tajima TMBP-S1501C', 'Running', 92, 'WO-8841'), ('printer', 'Epson SureColor F6200', 'EQ-PRT-001', 'Epson SC-F6200 44"', 'Running', 78, 'WO-10458'), ('laser', 'CO₂ Laser 1600×1000', 'EQ-LAS-001', 'Thunder Nova 63', 'Idle', 0, '—'), ('sewing-machine', 'Sewing Station 1', 'EQ-SEW-001', 'Juki DDL-9000C', 'Running', 85, 'WO-10458'), ('printer-3d', 'Heat Press #1', 'EQ-HTP-001', 'Geo Knight DK20S', 'Maintenance', 0, '—'), ('printer', 'Print Press #1', 'EQ-PRT-002', 'Roland TrueVIS', 'Offline', 0, '—')]

EQ_ALERTS = [('triangle-alert', 'yel', 'Preventive maintenance due: Embroidery #2', 'Today'), ('circle-x', 'red', 'Equipment offline: Print Press #1', '2h ago'), ('triangle-alert', 'yel', 'Maintenance scheduled: Laser Cutter', 'Tomorrow')]

EQ_MACHINE = {'name': 'Embroidery Machine #2', 'id': 'EQ-EMB-002', 'make': 'Tajima TMBP-S1501C', 'serial': 'TMBP1501-78241', 'location': 'Embroidery', 'install': 'Mar 15, 2023', 'warranty': 'Mar 15, 2026', 'last': 'Jan 10, 2025', 'next': 'Feb 10, 2025', 'util': 92, 'job': 'WO-8841', 'job_desc': 'Team Jackets – Embroidery', 'run': '4h 26m', 'next_job': 'WO-8847', 'runtime': '4,862 h'}

EQ_PM = [('eq-m1', 'Embroidery #2', 'EQ-EMB-002', 'Clean & Lubricate', 'Heads, rails, tensioners', 'Monthly', 'Feb 10, 2025', 'Scheduled'), ('eq-m2', 'Print Press #1', 'EQ-PRT-001', 'Belt & Roller Inspection', 'Belts, rollers, alignment', 'Monthly', 'Feb 12, 2025', 'Scheduled'), ('eq-m3', 'Laser Cutter', 'EQ-LAS-001', 'Lens Cleaning & Alignment', 'Lens, mirrors, focus', 'Monthly', 'Feb 14, 2025', 'Scheduled'), ('eq-m4', 'CNC Cutter', 'EQ-CNC-001', 'Calibration & Lubrication', 'Axes, drive, vacuum', 'Quarterly', 'Mar 1, 2025', 'Scheduled'), ('eq-m5', 'Heat Press #1', 'EQ-HTP-001', 'Pressure & Temp Calibration', 'Verify pressure and temperature', 'Quarterly', 'Mar 5, 2025', 'Scheduled')]

EQ_HISTORY = [('Jan 10, 2025', 'Preventive', 'Clean, lubricate, tension check', 'J. Miller', '4,720 h'), ('Dec 12, 2024', 'Preventive', 'Head alignment and calibration', 'J. Miller', '4,601 h'), ('Nov 15, 2024', 'Repair', 'Replaced needle bar (Head 3)', 'R. Davis', '4,448 h'), ('Oct 10, 2024', 'Preventive', 'Clean and inspect drive system', 'J. Miller', '4,320 h'), ('Sep 12, 2024', 'Preventive', 'Lubrication and inspection', 'J. Miller', '4,201 h')]

QC_STATS = [('circle-check', '412', 'Inspections', 'green'), ('circle-check', '394', 'Passed (95.6%)', 'green'), ('circle-x', '12', 'Failed (2.9%)', 'red'), ('refresh-cw', '6', 'Rework (1.5%)', 'orange')]

QC_BARS = [(14, 1, 0), (18, 0, 1), (22, 1, 0), (16, 0, 0), (20, 1, 1), (12, 0, 0), (19, 1, 0), (21, 0, 1), (17, 1, 0), (23, 0, 0), (15, 1, 0), (20, 0, 1), (18, 1, 0), (22, 0, 0), (16, 1, 1), (19, 0, 0), (21, 1, 0), (14, 0, 0), (20, 1, 1), (18, 0, 0)]

QC_INSPECTION = {'wo': 'WO-8841', 'product': 'Team Jacket – Softshell', 'customer': 'High Ridge Outfitters', 'qty': 24, 'date': 'Jan 28, 2025 10:42 AM', 'inspector': 'M. Carter', 'checks': ['Material / Fabric', 'Construction / Stitching', 'Artwork / Decoration', 'Measurements / Sizing', 'Overall Appearance'], 'notes': 'Quality meets specifications. Approved for packaging.'}

DEFECTS = [('DEF-1027', 'WO-8839', 'Hoodie – Custom', 'Stitching defect (left sleeve)', 2, 'In Rework', 'R. Davis', 'Jan 28, 2025'), ('DEF-1026', 'WO-8836', 'Jersey – Team', 'Print misalignment', 4, 'Open', 'M. Carter', 'Jan 28, 2025'), ('DEF-1025', 'WO-8834', 'Hat – Trucker', 'Embroidery thread break', 1, 'Open', 'J. Miller', 'Jan 27, 2025'), ('DEF-1024', 'WO-8831', 'Jacket – Softshell', 'Zipper not functioning', 1, 'In Rework', 'R. Davis', 'Jan 27, 2025'), ('DEF-1023', 'WO-8828', 'Polo – Performance', 'Color variation (dye lot)', 6, 'Open', 'M. Carter', 'Jan 26, 2025')]

def _base() -> dict[str, Any]:
    return {
        "EQ_STATS": EQ_STATS,
        "EQ_UTIL": EQ_UTIL,
        "EQ_LIST": EQ_LIST,
        "EQ_ALERTS": EQ_ALERTS,
        "EQ_MACHINE": EQ_MACHINE,
        "EQ_PM": EQ_PM,
        "EQ_HISTORY": EQ_HISTORY,
        "QC_STATS": QC_STATS,
        "QC_BARS": QC_BARS,
        "QC_INSPECTION": QC_INSPECTION,
        "DEFECTS": DEFECTS,
    }

def equipment_dashboard_page() -> dict[str, Any]:
    return {"title": "Equipment Dashboard", "sub": "dashboard", **_base()}

def preventive_maintenance_page() -> dict[str, Any]:
    return {"title": "Preventive Maintenance", "sub": "pm", **_base()}

def qc_dashboard_page() -> dict[str, Any]:
    return {"title": "Quality Control Dashboard", "sub": "dashboard", **_base()}

def defects_page() -> dict[str, Any]:
    return {"title": "Defects, Rework & Rejections", "sub": "defects", **_base()}


def equipment_workspace_page(eid: str) -> dict[str, Any]:
    m = deepcopy(EQ_MACHINE)
    if eid.upper() != EQ_MACHINE["id"].upper():
        m["id"] = eid
    return {"title": "Equipment Workspace", "sub": "machine", "m": m, **_base()}

def equipment_history_page(eid: str) -> dict[str, Any]:
    m = deepcopy(EQ_MACHINE)
    if eid.upper() != EQ_MACHINE["id"].upper():
        m["id"] = eid
    return {"title": "Maintenance History", "sub": "history", "m": m, **_base()}

def inspection_page(wo: str) -> dict[str, Any]:
    q = deepcopy(QC_INSPECTION)
    q["wo"] = wo
    return {"title": f"Quality Inspection {wo}", "sub": "inspection", "q": q, **_base()}

def api_equipment_list():
    keys = ("icon", "name", "id", "model", "status", "utilization", "job")
    return [dict(zip(keys, r)) for r in EQ_LIST]

def api_defects_list():
    keys = ("id", "wo", "product", "issue", "qty", "status", "assigned", "date")
    return [dict(zip(keys, r)) for r in DEFECTS]
