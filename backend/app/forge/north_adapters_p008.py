"""Package 008 view-models (North documents & files)."""
from __future__ import annotations
from copy import deepcopy
from typing import Any

DOC_STATS = [('file-text', '4,862', 'Total Documents', 'orange', '+128 (30d)'), ('clock-3', '37', 'In Review', 'orange', ''), ('circle-check', '12', 'Pending Approval', 'orange', ''), ('circle-check', '4,621', 'Approved', 'green', ''), ('chart-no-axes-column-increasing', '86', 'In Production', 'orange', ''), ('archive', '106', 'Archived', 'white', '')]

DOC_CATS = [('Product Files', '1,240'), ('Patterns & Cut Files', '684'), ('Artwork & Print Files', '502'), ('BOMs (Bill of Materials)', '328'), ('SOPs & Work Instructions', '196'), ('Quality & Inspection', '173'), ('Equipment Manuals', '121'), ('Templates & Forms', '287'), ('Customer Projects', '831')]

DOC_RECENT = [('pdf', 'ULT-PawCover_TechPack_R4.pdf', 'Product Files', 'Ultimate Paw Cover', 'v4.0', 'Approved', 'Today 3:42 PM'), ('dxf', 'ULT-PawCover-Cut_v3.dxf', 'Patterns & Cut Files', 'Ultimate Paw Cover', 'v3.0', 'In Review', 'Today 3:31 PM'), ('xls', 'Paw Cover BOM_R4.xlsx', 'BOMs', 'Ultimate Paw Cover', 'v4.0', 'Approved', 'Today 2:48 PM'), ('pdf', 'Paw Cover SOP_v2.4.pdf', 'SOPs', 'Ultimate Paw Cover', 'v2.4', 'In Review', 'Today 1:27 PM'), ('pdf', 'Jersey_Sizing_Chart_v1.3.pdf', 'Templates', 'Apparel - Jerseys', 'v1.3', 'Approved', 'Today 11:09 AM')]

DOC_PENDING = [('ai', 'Custom Jersey Artwork_10492.ai', 'Artwork', 'ASC - Team Jersey', 'Design', '2h'), ('pdf', 'Harness_Label_v1.1.pdf', 'Label / Print', 'Skydiving Harness', 'Production', '3h'), ('pdf', 'Parachute Bag SOP_v3.0.pdf', 'SOP', 'Jump Bag', 'QA', '5h')]

DOC_STORAGE = [('#FF7A00', 'Product Files', '612 GB (31.8%)'), ('#2F80ED', 'Artwork / Print', '389 GB (20.2%)'), ('#22C55E', 'Patterns / Cut', '274 GB (14.3%)'), ('#8A5CFF', 'Customer Projects', '248 GB (12.9%)'), ('#8A9098', 'Other (SOPs, Docs, etc.)', '397 GB (20.8%)')]

DOC_FEED = [('upload', 'g', 'File uploaded:', 'ULT-PAW-Cut_v3.dxf', 'by Production', '10 minutes ago'), ('pencil', 'b', 'Document updated:', 'Paw Cover SOP v2.4.pdf', 'by Shannon J.', '28 minutes ago'), ('check', 'g', 'Approved:', 'ULT-PawCover_BOM_R4.xlsx', 'by QA', '44 minutes ago'), ('users', 'o', 'New version:', 'sizing-chart-jersey_v1.3.pdf', 'by Design', '1 hour ago'), ('upload', 'b', 'Files added:', 'Customer/ASC/Order-10492/', 'by Production', '2 hours ago')]

DX_TREE = ['01 Branding', '02 Products', '03 Material Library', '04 Design Library', '05 Equipment', '06 Production', '07 Business', '08 Marketing', '09 Templates', '10 Incoming Files', '99 Archive']

DX_FILES = [('folder', 'Artwork', 'Folder', '—', 'Dec 03, 2026 14:21'), ('folder', 'Embroidery', 'Folder', '—', 'Dec 03, 2026 14:18'), ('folder', 'Screen Printing', 'Folder', '—', 'Dec 02, 2026 09:44'), ('folder', 'Dye Sublimation', 'Folder', '—', 'Dec 02, 2026 09:40'), ('folder', 'CLO3D', 'Folder', '—', 'Nov 30, 2026 16:12'), ('folder', 'Laser Cutting & Engraving', 'Folder', '—', 'Nov 29, 2026 11:07'), ('pdf', 'HoodooForge_BrandGuide_v2.1.pdf', 'PDF', '8.4 MB', 'Nov 28, 2026 10:22'), ('ai', 'HF_Logo_Primary.ai', 'AI', '12.6 MB', 'Nov 28, 2026 09:58'), ('psd', 'HF_Logo_Primary.psd', 'PSD', '104.2 MB', 'Nov 28, 2026 09:57'), ('png', 'HF_Logo_White.png', 'PNG', '2.1 MB', 'Nov 28, 2026 09:55'), ('png', 'HF_Logo_Black.png', 'PNG', '2.0 MB', 'Nov 28, 2026 09:55'), ('pdf', 'Branding_Usage_Guidelines.pdf', 'PDF', '4.7 MB', 'Nov 27, 2026 16:33')]

REVS = [('v3.0', 'Current (Approved)', 'Dec 3, 2026  4:42 PM', True), ('v2.1', 'Design Update – Adjusted cuff curve', 'Nov 29, 2026  11:17 AM', False), ('v2.0', 'Added size grading (S–XXL)', 'Nov 26, 2026  2:08 PM', False), ('v1.0', 'Initial Pattern Release', 'Nov 22, 2026  9:14 AM', False)]

TPL_CATS = [('layers', 'All Templates', 42), ('pencil-ruler', 'Patterns', 12), ('factory', 'Production', 8), ('shield-check', 'Quality', 6), ('clipboard-list', 'Work Orders', 5), ('barcode', 'Labels', 4), ('file-text', 'Forms', 7)]

TEMPLATES = [('tpl-1', 'PATTERN', 'Paw Cover – Base Pattern', 'v3.2', '11/28/2026', ['AI', 'PDF', 'DXF']), ('tpl-2', 'PRODUCTION', 'Work Order – Manufacturing', 'v2.1', '11/20/2026', ['PDF', 'XLSX']), ('tpl-3', 'FORMS', 'Apparel Sizing Chart – Mens', 'v1.5', '11/18/2026', ['PDF', 'AI']), ('tpl-4', 'QUALITY', 'Final Inspection Checklist', 'v2.0', '11/15/2026', ['PDF', 'XLSX']), ('tpl-5', 'LABELS', 'Product Label – Retail', 'v1.3', '11/10/2026', ['PDF', 'ZPL']), ('tpl-6', 'PRODUCTION', 'Sewing Guide – Seams & Finishes', 'v1.2', '11/08/2026', ['PDF'])]

SOP_STATS = [('file-text', '48', 'Total SOPs', 'white'), ('circle-check', '41', 'Approved', 'green'), ('clock-3', '4', 'In Review', 'orange'), ('triangle-alert', '3', 'Needs Update', 'red'), ('calendar-days', '6', 'Next Review (30 Days)', 'blue')]

SOP_CATS = [('All Procedures', 48), ('Machine Setup', 8), ('Operations', 6), ('Safety', 6), ('Inspection & Quality', 7), ('Maintenance', 5), ('Material Handling', 5), ('Cut / Print / Substrate', 4), ('Sewing & Assembly', 4), ('Packaging & Shipping', 3), ('Environmental', 2), ('Administrative', 3)]

SOPS = [('SOP-1001', 'Laser Cutter Setup & Operation', '2.3', 'Approved', 'Production', '11/15/2026', '11/15/2027'), ('SOP-1002', 'Epson SC-6200 Print Setup', '1.4', 'Approved', 'Print / Dye-Sub', '10/28/2026', '10/28/2027'), ('SOP-1003', 'Bambu A1 3D Printer Operation', '1.2', 'Approved', 'Prototyping', '10/20/2026', '10/20/2027'), ('SOP-1100', 'Daily Shop Safety Check', '1.8', 'Approved', 'Safety', '10/01/2026', '10/01/2027'), ('SOP-1101', 'PPE Requirements & Use', '1.5', 'Approved', 'Safety', '09/30/2026', '09/30/2027'), ('SOP-1200', 'Incoming Material Receiving', '1.6', 'Approved', 'Materials', '10/05/2026', '10/05/2027'), ('SOP-1201', 'Material Storage & Handling', '1.3', 'Approved', 'Materials', '10/05/2026', '10/05/2027'), ('SOP-1300', 'First Article Inspection (FAI)', '2.1', 'In Review', 'Quality', '12/01/2026', '12/01/2027'), ('SOP-1301', 'In-Process Inspection', '1.4', 'Approved', 'Quality', '11/10/2026', '11/10/2027'), ('SOP-1302', 'Final Inspection & Release', '1.7', 'Approved', 'Quality', '11/10/2026', '11/10/2027'), ('SOP-1400', 'Preventive Maintenance Schedule', '1.5', 'Approved', 'Maintenance', '10/15/2026', '10/15/2027'), ('SOP-1401', 'Laser Cutter Maintenance', '1.2', 'Needs Update', 'Maintenance', '09/15/2026', '12/15/2026'), ('SOP-1402', 'Printer Maintenance – SC-6200', '1.3', 'Approved', 'Maintenance', '09/15/2026', '09/15/2027'), ('SOP-1500', 'Sewing Machine Setup & Threading', '1.6', 'In Review', 'Production', '12/01/2026', '12/01/2027'), ('SOP-1501', 'Cut Piece Kit Prep & Staging', '1.2', 'Approved', 'Production', '11/05/2026', '11/05/2027')]

SOP_ST = {'Approved': 'ss-green', 'In Review': 'ss-orange', 'Needs Update': 'ss-red'}

DESIGNS = [('Jump Jersey – V3', 'APP-JER-001', 'Approved', 12, 8, 'Dec 3, 2026'), ('Ultimate Paw Cover', 'DOG-UPC-001', 'In Production', 18, 14, 'Dec 2, 2026'), ('Skydiving Suit – Pro', 'SKY-SUIT-003', 'In Development', 24, 21, 'Dec 1, 2026'), ('Gear Bag – 90L', 'BAG-090-001', 'Approved', 15, 10, 'Nov 30, 2026'), ('Trucker Hat – Forge', 'APP-HAT-002', 'In Production', 6, 5, 'Nov 29, 2026'), ('Oversized Jersey', 'APP-JER-002', 'Approved', 14, 9, 'Nov 28, 2026'), ('Jump Harness Panel', 'SKY-HAR-001', 'In Development', 9, 6, 'Nov 27, 2026'), ('Dog Jacket – Insulated', 'DOG-JKT-001', 'Approved', 11, 8, 'Nov 26, 2026'), ('Topo – Dye Sub Pattern', 'ART-TOPO-001', 'Approved', 4, 6, 'Nov 25, 2026'), ('Jersey Pattern – Cut', 'PAT-JER-001', 'Approved', 10, 7, 'Nov 24, 2026'), ('Forge Colorway – V2', 'ART-COL-002', 'Approved', 5, 4, 'Nov 23, 2026'), ('Hoodie Tech Pack', 'APP-HOOD-001', 'Approved', 16, 12, 'Nov 22, 2026')]

DS_ST = {'Approved': 'ds-green', 'In Production': 'ds-green2', 'In Development': 'ds-blue'}

DL_FILTERS = [('Product Category', ['Apparel (42)', 'Skydiving (18)', 'Dog Products (12)', 'Gear & Bags (16)', 'Accessories (8)']), ('Status', ['In Development (7)', 'Approved (56)', 'In Production (31)', 'Archived (9)']), ('File Type', ['CLO3D (34)', 'Illustrator (48)', 'Print / Dye-Sub (29)', 'Cut Files (41)', 'Technical (18)'])]

def _base() -> dict[str, Any]:
    return {
        "DOC_STATS": DOC_STATS,
        "DOC_CATS": DOC_CATS,
        "DOC_RECENT": DOC_RECENT,
        "DOC_PENDING": DOC_PENDING,
        "DOC_STORAGE": DOC_STORAGE,
        "DOC_FEED": DOC_FEED,
        "DX_TREE": DX_TREE,
        "DX_FILES": DX_FILES,
        "REVS": REVS,
        "TPL_CATS": TPL_CATS,
        "TEMPLATES": TEMPLATES,
        "SOP_STATS": SOP_STATS,
        "SOP_CATS": SOP_CATS,
        "SOPS": SOPS,
        "SOP_ST": SOP_ST,
        "DESIGNS": DESIGNS,
        "DS_ST": DS_ST,
        "DL_FILTERS": DL_FILTERS,
    }

def doc_dashboard_page() -> dict[str, Any]:
    return {"title": "Document Management Dashboard", "sub": "dashboard", **_base()}

def doc_explorer_page() -> dict[str, Any]:
    return {"title": "Dropbox File Explorer", "sub": "explorer", **_base()}

def doc_preview_page() -> dict[str, Any]:
    return {"title": "File Preview & Revision History", "sub": "revisions", **_base()}

def doc_templates_page() -> dict[str, Any]:
    return {"title": "Manufacturing Templates", "sub": "templates", **_base()}

def doc_sops_page() -> dict[str, Any]:
    return {"title": "Standard Operating Procedures", "sub": "sops", **_base()}

def doc_design_page() -> dict[str, Any]:
    return {"title": "Design Library", "sub": "design", **_base()}
