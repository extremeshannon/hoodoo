"""Package 005 view-models (North reference customer shapes)."""
from __future__ import annotations
from copy import deepcopy
from typing import Any
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.mfg.business_models import MfgCustomer

NAV_BADGES = {'orders': 12, 'approvals': 5}

CUST = {'name': 'ASC Skydiving', 'id': 'C-0017', 'type': 'Commercial', 'since': 'Aug 14, 2024', 'contact': 'Shane Jardine', 'email': 'shane@ascdz.com', 'phone': '(907) 555-0184', 'location': 'Wasilla, AK 99654', 'details': [('Company:', 'ASC Skydiving'), ('Account Type:', 'Commercial'), ('Sales Rep:', 'Shannon J.'), ('Terms:', 'Net 30'), ('Tax Status:', 'Exempt'), ('Default Ship To:', 'ASC DZ, Wasilla AK'), ('Notes:', 'Primary DZ customer. Jump suits, jerseys, branding, and event apparel.')], 'stats': [('layers', 'Active Projects', '8'), ('shopping-cart', 'Total Orders', '14'), ('file-text', 'Total Invoiced', '$284,617.00'), ('dollar-sign', 'Balance', '$0.00')], 'projects': [('P-4057', 'ASC Team Jerseys – 24 pcs', 'In Production', 'Dec 18, 2026'), ('P-4061', 'Jump Suits – 4 pcs (custom)', 'In Development', 'Jan 10, 2027'), ('P-4063', 'DZ Branding Package', 'Design Review', 'Jan 15, 2027'), ('P-4065', 'Staff Shirts – Winter 2026', 'Materials Ready', 'Jan 20, 2027')], 'art': [('ba-1', 'AI', 'ASC_Primary.ai'), ('ba-2', 'SVG', 'ASC_Mountain.svg'), ('ba-3', 'PNG', 'Tail_Graphic.png'), ('ba-4', 'TIF', 'Pattern_v3.tif')], 'orders': [('O-10456', 'Dec 8, 2026', 'Jerseys – 24 pcs', 'In Production', '$2,784.00'), ('O-10452', 'Dec 1, 2026', 'Gloves – 12 prs', 'Completed', '$1,296.00'), ('O-10447', 'Nov 20, 2026', 'DZ Banners – 3 pcs', 'Shipped', '$486.00'), ('O-10441', 'Nov 12, 2026', 'Staff Shirts – 18 pcs', 'Completed', '$1,062.00')], 'comms': [('mail', 'Artwork Approval – Jerseys', 'Shane Jardine: Approved final artwork. Proceed to production.', 'Dec 10, 9:42 AM'), ('message-square-text', 'Sizing and Fit', 'Confirmed final sizes and quantities. See attached.', 'Dec 9, 4:18 PM'), ('file-text', 'Production Schedule', 'Added to production queue for Dec 15 start.', 'Dec 9, 11:27 AM'), ('mail', 'Re: Logo Update', 'Updated logo file attached (ASC_Primary_v3.ai).', 'Dec 8, 3:55 PM')], 'invoices': [('INV-5834', 'Dec 8, 2026', '$2,784.00'), ('INV-5829', 'Nov 20, 2026', '$1,296.00'), ('INV-5817', 'Nov 12, 2026', '$1,062.00'), ('INV-5798', 'Oct 31, 2026', '$6,480.00')]}

PROJ_ST = {'In Production': ('pj-green', 'cog'), 'In Development': ('pj-blue', 'cog'), 'Design Review': ('pj-yellow', 'clock-3'), 'Materials Ready': ('pj-gray', 'calendar-days'), 'Completed': ('pj-gray', 'check'), 'Shipped': ('pj-blue', 'truck')}

CUST_TABS = [('house', 'Overview', ''), ('layers', 'Projects', '(8)'), ('shopping-cart', 'Orders', '(14)'), ('image', 'Branding & Artwork', ''), ('message-square-text', 'Communications', ''), ('file-text', 'Invoices', ''), ('cloud', 'Files / Dropbox', '')]

PORTAL = {'name': 'Alaska Skydiving Center (ASC)', 'acct': 'CUST-10017', 'tags': ['Skydiving', 'Apparel', 'Branding', 'Custom Gear'], 'contact': [('user-round', 'Primary: Shane Jardine'), ('phone', '(907) 357-8844'), ('mail', 'shane@alaskaskydivingcenter.com'), ('globe', 'www.alaskaskydivingcenter.com'), ('map-pin', 'Wasilla, AK 99654')], 'summary': [('calendar-days', 'Customer Since:', 'Mar 14, 2024'), ('layers', 'Total Orders:', '12'), ('box', 'Total Value:', '$86,421.50'), ('history', 'Last Order:', 'Dec 8, 2026'), ('clock-3', 'Last Activity:', 'Dec 10, 2026  9:47 AM')], 'contacts': [('Shane Jardine', 'Owner / Operations', True), ('Suzette Williams', 'Design / Artwork', False), ('Mike Herron', 'Equipment / Gear', False)], 'projects': [('PRJ-5731', '2027 Team Jerseys', 'Custom Jerseys (24)', 'In Production', 'Dec 18, 2026', 70), ('PRJ-5728', 'Jump Suits – Team', 'Skydiving Suits (6)', 'In Work', 'Dec 22, 2026', 40), ('PRJ-5719', 'ASC Branding Refresh', 'Apparel / Decals / Banners', 'In Design', 'Dec 29, 2026', 25), ('PRJ-5706', 'Winter Gear Run', 'Jackets / Bibs (10)', 'Approval', 'Dec 15, 2026', 90), ('PRJ-5692', 'Ultimate Paw Covers', 'Paw Covers (20)', 'Complete', 'Nov 28, 2026', 100)], 'activity': [('check-fill', 'Artwork approved – ASC_Jersey_v5.ai', 'Today', '9:47 AM'), ('upload', 'Files uploaded – Fabric Specs, Colorway.pdf (3 files)', 'Today', '9:31 AM'), ('message-square', 'Message from Shane – “Approved – start production.”', 'Today', '9:17 AM'), ('shopping-cart', 'Order ORD-10984 created – Team Jerseys (24)', 'Dec 9, 2026', '4:22 PM'), ('file-text', 'Quote QUO-10421 accepted – $6,480.00', 'Dec 9, 2026', '2:18 PM')], 'orders': [('ORD-10984', 'Team Jerseys (24)', '$6,480.00', 'In Production', 'Dec 18, 2026'), ('ORD-10971', 'Jump Suits (6)', '$7,260.00', 'In Work', 'Dec 22, 2026'), ('ORD-10955', 'ASC Decals / Banners', '$1,245.00', 'Complete', 'Nov 28, 2026')], 'actions': [('plus', 'Create Order', True), ('plus', 'New Project', False), ('message-square', 'Send Message', False), ('circle-check', 'Request Approval', False), ('upload', 'Upload Files', False), ('file-text', 'Generate Quote', False), ('external-link', 'Customer Portal', False)]}

PST2 = {'In Production': ('c-or', 'play'), 'In Work': ('c-bl', 'cog'), 'In Design': ('c-pu', 'palette'), 'Approval': ('c-or', 'circle-check'), 'Complete': ('c-gr', 'circle-check')}

PA_STATS = [('file-text', '7', 'Pending Review', 'orange'), ('shield-check', '12', 'Approved', 'green'), ('refresh-cw', '3', 'Revisions', 'orange'), ('users', '4', 'Awaiting Customer', 'white'), ('calendar-days', '2', 'Due Today', 'red')]

PA_TABS = [('clipboard-list', 'Approval Queue'), ('circle-check', 'In Review'), ('rotate-ccw', 'Revisions'), ('circle-check', 'Approved'), ('users', 'Customer Sign-Off'), ('file-text', 'Archive')]

PA_QUEUE = [('aq-1', 'HF-10458 – Performance Jersey', 'ASC Skydiving', 'Customer Review', 'q-yellow', 'Dec 10'), ('aq-2', 'HF-10460 – Team Hoodie', 'ASC Skydiving', 'Design Review', 'q-purple', 'Dec 12'), ('aq-3', 'HF-10459 – Paw Covers (L)', 'ASC Skydiving', 'Awaiting Customer', 'q-blue', 'Dec 12'), ('aq-4', 'HF-10448 – Hat / Cap', 'HHIO', 'Revisions Requested', 'q-yellow', 'Dec 14'), ('aq-5', 'HF-10476 – Jumpsuit', 'ASC Skydiving', 'Design Review', 'q-purple', 'Dec 14')]

PA_STEPS = [('Design', 'Nov 28', 'done'), ('Internal', 'Dec 1', 'done'), ('Customer Review', '', 'cur'), ('Approved', '', ''), ('Production', '', '')]

PA_DETAILS = [('Product:', 'Performance Jersey'), ('Qty:', '12'), ('Sizes:', 'S (2), M (4), L (4), XL (2)'), ('Fabric:', 'Polyester – 180 gsm'), ('Print:', 'Dye-Sublimation'), ('Est. Ship:', 'Dec 10, 2026')]

BL_STATS = [('image', '128', 'Total Files', 'orange'), ('folder', '12', 'Folders', 'orange'), ('layers', '8', 'Logos', 'purple'), ('shirt', '24', 'Apparel Art', 'orange'), ('circle-x', '17', 'Embroidery', 'orange'), ('printer', '18', 'Print / Sublimation', 'orange'), ('scissors', '9', 'Cut / Pattern', 'orange'), ('circle-check', '76', 'Approved', 'green'), ('hourglass', '14', 'In Review', 'orange'), ('circle-x', '6', 'Changes Req.', 'red')]

BL_TABS = [('image', 'Artwork Library'), ('image', 'Branding Assets'), ('circle-check', 'Approved Artwork'), ('file-text', 'Templates'), ('book-open', 'Guidelines'), ('clock-3', 'History')]

BL_FOLDERS = ['01 Logos (8)', '02 Artwork (24)', '03 Apparel (12)', '04 Print & Sublimation (18)', '05 Embroidery (17)', '06 Cut Files / Patterns (9)', '07 Marketing (6)', '08 Brand Guidelines (4)', '09 References (7)', '10 Archives (23)']

BL_FILES = [('bl-1', 'ASC_Logo_Primary.ai', 'AI', '2.4 MB', 'v3', 'Approved'), ('bl-2', 'ASC_Logo_Reverse.png', 'PNG', '1.1 MB', 'v2', 'In Review'), ('bl-3', 'ASC_Wings_Alt.ai', 'AI', '3.2 MB', 'v4', 'Approved'), ('bl-4', 'ASC_Mountain.svg', 'SVG', '284 KB', 'v2', 'Approved'), ('bl-5', 'ASC_Skydive_Scene.jpg', 'JPG', '4.8 MB', 'v1', 'Changes Requested'), ('bl-6', 'ASC_Jersey_V1.psd', 'PSD', '72.5 MB', 'v3', 'Approved'), ('bl-7', 'ASC_Topo_BG.ai', 'AI', '6.7 MB', 'v2', 'In Review'), ('bl-8', 'ASC_Flag_Alt.png', 'PNG', '2.6 MB', 'v2', 'Approved')]

BL_ST = {'Approved': ('bs-green', 'circle-check'), 'In Review': ('bs-yellow', 'hourglass'), 'Changes Requested': ('bs-red', 'circle-x')}

CM_TABS = ['Overview', 'Projects (8)', 'Orders (4)', 'Approvals (2)', 'Communications & History', 'Files & Artwork', 'Billing', 'Contacts', 'Notes', 'Activity']

COMMS = [('Approval', 'check', 'Approval – Jump Suit Design v3', 'Customer approved final design, colors and sizing. Move to production.', 'Approved', 'Shane Jardine', 'Dec 10, 2026  9:42 AM', 'Jumpsuit_v3_Approved.pdf', '(2.8 MB)'), ('Email', 'mail', 'Email – Revised Artwork for Jerseys', 'Sent updated jersey artwork with color options and size chart.', 'Email', 'Shannon J.', 'Dec 9, 2026  4:18 PM', 'ASC_Jersey_v3.ai', '(12.4 MB)'), ('Note', 'file-text', 'Note – Production Schedule', 'Added to production queue for Dec 15 start. Materials reserved.', 'Note', 'Shannon J.', 'Dec 9, 2026  11:27 AM', '', ''), ('Call', 'phone', 'Call – Order Details & Quantities', 'Discussed jersey quantities, size mix and delivery date. Customer confirmed.', 'Call', 'Shane Jardine', 'Dec 8, 2026  3:55 PM', 'audio', '3:46'), ('File', 'upload', 'Files Uploaded – Logos, Vectors, Panels', 'Customer provided updated logos and panel art (3 files).', 'File', 'Shane Jardine', 'Dec 8, 2026  2:11 PM', '3 Files (28.7 MB)', ''), ('Approval', 'check', 'Approval Requested – Team Jerseys', 'Request sent for final artwork approval.', 'Approval', 'Shannon J.', 'Dec 7, 2026  9:36 AM', 'Jersey_Preview_v3.pdf', '(4.6 MB)'), ('Note', 'file-text', 'Note – Initial Project Setup', 'Created project: ASC Team Jerseys. Added specs, sizing and artwork.', 'Note', 'Shannon J.', 'Dec 6, 2026  4:20 PM', '', ''), ('Email', 'mail', 'Email – Project Kickoff', 'Sent project summary, timeline and next steps to customer.', 'Email', 'Shannon J.', 'Dec 6, 2026  10:14 AM', 'Project_Summary.pdf', '(1.2 MB)')]

CM_KIND = {'Approval': 'k-green', 'Email': 'k-blue', 'Note': 'k-purple', 'Call': 'k-orange', 'File': 'k-blue'}

CM_SUMMARY = [('mail', 'Emails', 42), ('phone', 'Calls', 16), ('file-text', 'Notes', 58), ('circle-check', 'Approvals', 12), ('folder', 'Files', 73)]

CM_RELATED = [('folder', 'Active Projects (8)'), ('shopping-cart', 'Orders (4)'), ('circle-check', 'Open Approvals (2)'), ('file-text', 'Customer Files (129)'), ('clock-3', 'Project History')]

SD_STATS = [('users', '42', 'Total Customers', 'orange'), ('users', '34', 'Active', 'green'), ('hourglass', '8', 'In Development', 'orange'), ('folder', '67', 'Active Projects', 'orange'), ('shopping-cart', '29', 'Open Orders', 'orange'), ('circle-check', '14', 'Awaiting Approval', 'green'), ('database', '$284,617', 'Total Account Value', 'orange')]

DIRECTORY = [('sd-1', 'ASC Skydiving', 'DZ Operations / Apparel', 'Shane Jardine', 'shane@ascdz.com', '(907) 555-0184', 8, 4, 'Approved', 'Dec 10, 2026  9:42 AM', '$72,418.00'), ('sd-2', 'HHIO Adventures', 'Outdoor Gear / Custom Apparel', 'Brian Cole', 'bcole@hhio.com', '(907) 555-0256', 5, 3, 'Pending Review', 'Dec 9, 2026  4:18 PM', '$41,275.00'), ('sd-3', 'Malfunction DZ', 'Skydiving / DZ Gear', 'Bob Casserly', 'bob@malfunctiondz.com', '(907) 555-0301', 6, 2, 'Approved', 'Dec 9, 2026  11:27 AM', '$56,890.00'), ('sd-4', 'Summit Gear Co.', 'Snowmobile / Winter Apparel', 'Erik Nelson', 'erik@summitgear.com', '(907) 555-0419', 4, 5, 'In Development', 'Dec 8, 2026  3:55 PM', '$27,360.00'), ('sd-5', 'Alaska Outfitters', 'Hunting / Outdoor Gear', 'Tina Reynolds', 'tina@alaskaoutfitters.com', '(907) 555-0472', 3, 1, 'Approved', 'Dec 8, 2026  10:14 AM', '$18,925.00'), ('sd-6', 'Hoodoo Racing', 'Motorsports / Team Apparel', 'Jason Miller', 'jason@hoodooracing.com', '(907) 555-0520', 5, 4, 'Changes Requested', 'Dec 7, 2026  5:09 PM', '$33,480.00'), ('sd-7', 'Denali Aviation', 'Aviation / Custom Covers', 'Mark Evans', 'mark@denaliaviation.com', '(907) 555-0601', 2, 1, 'Approved', 'Dec 7, 2026  9:36 AM', '$14,860.00'), ('sd-8', 'Ultimate Paw Covers', 'Powersports   Accessories', 'Lisa Thompson', 'lisa@ultimatepawcovers.com', '(907) 555-0677', 3, 2, 'In Production', 'Dec 6, 2026  2:11 PM', '$19,409.00')]

SD_ST = {'Approved': ('bs-green', 'circle-check'), 'Pending Review': ('bs-yellow', 'clock-3'), 'In Development': ('bs-blue', 'cog'), 'Changes Requested': ('bs-yellow', 'pencil'), 'In Production': ('bs-purple', 'factory')}

def _base(badges: bool = True) -> dict[str, Any]:
    d = {
        "CUST": CUST,
        "PROJ_ST": PROJ_ST,
        "CUST_TABS": CUST_TABS,
        "PORTAL": PORTAL,
        "PST2": PST2,
        "PA_STATS": PA_STATS,
        "PA_TABS": PA_TABS,
        "PA_QUEUE": PA_QUEUE,
        "PA_STEPS": PA_STEPS,
        "PA_DETAILS": PA_DETAILS,
        "BL_STATS": BL_STATS,
        "BL_TABS": BL_TABS,
        "BL_FOLDERS": BL_FOLDERS,
        "BL_FILES": BL_FILES,
        "BL_ST": BL_ST,
        "CM_TABS": CM_TABS,
        "COMMS": COMMS,
        "CM_KIND": CM_KIND,
        "CM_SUMMARY": CM_SUMMARY,
        "CM_RELATED": CM_RELATED,
        "SD_STATS": SD_STATS,
        "DIRECTORY": DIRECTORY,
        "SD_ST": SD_ST,
        "NAV_BADGES": NAV_BADGES,
    }
    if badges:
        d["badges"] = True
    return d

def customers_directory_page(db: Session) -> dict[str, Any]:
    ctx = {"title": "Staff Customer Directory", "sub": "directory", **_base()}
    _merge_directory(db, ctx)
    return ctx

def customer_workspace_page(cid: str) -> dict[str, Any]:
    c = deepcopy(CUST)
    if cid.upper() != CUST["id"].upper():
        c["id"] = cid
        c["name"] = f"TODO customer {cid}"
    return {"title": "Customer Workspace", "sub": "workspace", "c": c, **_base()}

def customer_branding_page(cid: str) -> dict[str, Any]:
    return {"title": "Branding & Artwork Library", "sub": "branding", **_base()}

def customer_communications_page(cid: str) -> dict[str, Any]:
    c = deepcopy(CUST)
    if cid.upper() != CUST["id"].upper():
        c["id"] = cid
    return {"title": "Customer Communications", "sub": "comms", "c": c, **_base()}

def customer_portal_view_page(cid: str) -> dict[str, Any]:
    p = deepcopy(PORTAL)
    return {"title": "Customer Workspace (Portal View)", "sub": "portal", "p": p, **_base(badges=False)}

def product_approval_page() -> dict[str, Any]:
    return {"title": "Product Approval & Customer Review", **_base(badges=False)}

def _merge_directory(db: Session, ctx: dict[str, Any]) -> None:
    rows = db.scalars(select(MfgCustomer).order_by(MfgCustomer.name).limit(8)).all()
    if not rows:
        return
    # TODO: map stored customers into DIRECTORY rows

def api_customers_list():
    keys = ("img", "company", "segment", "contact", "email", "phone", "projects", "open_orders", "approval", "last_activity", "value")
    return [dict(zip(keys, row)) for row in DIRECTORY]

def api_customer_detail(cid: str):
    c = deepcopy(CUST)
    if cid:
        c["id"] = cid
    return c
