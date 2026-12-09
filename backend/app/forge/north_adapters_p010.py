"""Package 010 view-models (North financials)."""
from __future__ import annotations
from copy import deepcopy
from typing import Any

CUSTOMERS = {'ASC Skydiving': 'asc', 'HHIO': 'hhio', 'Alaska Air Sports': 'aas', 'Shane Johnson': 'person', 'Bob Casserly': 'person', 'Retail Customer': 'person', 'Suzette W.': 'person', 'Lake Havasu DZ': 'aas', 'Malfunction DZ': 'aas', 'ASC': 'asc'}

FIN_KPI = [('chart-no-axes-column-increasing', 'Revenue (MTD)', '$128,740', 'g', '▲ +18.7% vs. last month'), ('file-text', 'Outstanding Invoices', '$46,320', 'o', '12 Invoices (Avg. 18 Days)'), ('dollar-sign', 'Cash Flow (30 Days)', '$82,410', 'g', '▲ +22.5% Net Change'), ('layers', 'Total Costs (MTD)', '$78,320', '', '▲ +6.1% vs. last month'), ('target', 'Profit (MTD)', '$50,420', 'g', '39.2% Margin'), ('truck', 'Fulfillment Value', '$94,880', 'g', '48 Shipments (MTD)')]

FIN_MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']

FIN_REV = [140, 145, 158, 168, 175, 188, 200, 215, 225, 255, 280, 230]

FIN_COST = [95, 100, 108, 115, 120, 125, 135, 140, 150, 165, 180, 160]

FIN_PROFIT = [38, 40, 42, 45, 48, 55, 58, 62, 68, 82, 98, 80]

FIN_COSTS = [('#FF7A00', 'Materials', 47.3, '$37,040'), ('#2F80ED', 'Labor', 21.8, '$17,070'), ('#A855F7', 'Equipment', 8.9, '$6,960'), ('#F5C400', 'Shipping', 6.4, '$5,010'), ('#22C55E', 'Overhead', 11.2, '$8,780'), ('#9CA3AF', 'Other', 4.4, '$3,460')]

FIN_PROD = [('Ultimate Paw Covers', '$32,900', '$18,140', '$14,760', '44.9%'), ('Apparel (Jerseys/Hoodies)', '$28,460', '$18,720', '$9,740', '34.2%'), ('Skydiving Products', '$24,880', '$16,550', '$8,330', '33.5%'), ('Dog Products (Other)', '$12,500', '$7,340', '$5,160', '41.3%'), ('Custom / OEM', '$18,760', '$10,880', '$7,880', '42.0%')]

FIN_TX = [('Dec 04, 20:31', 'file-text', 'Invoice', 'INV-02647', 'ASC Skydive', '$12,480.00', 'Paid'), ('Dec 04, 18:17', 'check-fill', 'Payment', 'PAY-01896', 'HHIO', '$6,250.00', 'Paid'), ('Dec 04, 15:02', 'shopping-cart', 'Purchase', 'PO-00432', 'Seattle Fabrics', '($4,860.00)', 'Posted'), ('Dec 04, 11:29', 'file-text', 'Invoice', 'INV-02646', 'Shane J Custom', '$8,740.00', 'Open'), ('Dec 03, 16:40', 'truck', 'Shipping', 'SHP-00987', 'Multiple (4 Orders)', '($890.40)', 'Posted')]

FIN_30 = [('chart-no-axes-column-increasing', 'Revenue', '$384,620', '▲ +16.8%', 'g'), ('layers', 'Costs', '$242,780', '▲ +8.9%', 'r'), ('target', 'Profit', '$141,840', '▲ +33.1%', 'g'), ('circle-dot', 'Margin', '36.9%', '▲ +4.5 pts', 'g')]

Q_KPI = [('file-text', 'Total Quotes', '48', '(Last 90 Days)', ''), ('dollar-sign', 'Quote Value', '$186,750', '', ''), ('circle-check', 'Won / Converted', '32 (67%)', '', 'g'), ('clock-3', 'Pending', '9', '', 'y'), ('refresh-cw', 'Revisions', '4', '', 'o'), ('circle-x', 'Lost', '3', '', 'r'), ('calendar-days', 'Avg. Turnaround', '1.8 Days', '', '')]

Q_TABS = [('layout-grid', 'All Quotes (48)', ''), ('pencil', 'Draft (6)', 'Draft'), ('send', 'Sent (9)', 'Sent'), ('clock-3', 'Pending (9)', 'Pending'), ('circle-check', 'Approved (32)', 'Approved'), ('calendar-days', 'Expired (3)', 'Expired'), ('circle-x', 'Lost (3)', 'Lost')]

QUOTES = [('Q-1048', 'ASC', 'Custom Skydive Jerseys – 25 Set', '$4,875.00', 'Approved', 'Dec 18, 2026', 'Dec 04, 2026'), ('Q-1047', 'HHIO', 'Ultimate Paw Covers – 10 Pair', '$945.00', 'Sent', 'Dec 14, 2026', 'Dec 04, 2026'), ('Q-1046', 'Shane J', 'Team Jackets – Insulated (12)', '$2,340.00', 'Pending', 'Dec 12, 2026', 'Dec 03, 2026'), ('Q-1045', 'Bob Casserly', 'Harness Covers – Custom (6)', '$1,275.00', 'Draft', '—', 'Dec 03, 2026'), ('Q-1044', 'Wasilla DZ', 'Windsuits – Custom (8)', '$3,960.00', 'Approved', 'Dec 10, 2026', 'Dec 02, 2026'), ('Q-1043', 'ASC', 'Canopy Bags – Branded (20)', '$1,895.00', 'Converted', '—', 'Dec 01, 2026'), ('Q-1042', 'Hoodoo Forge', 'Shop Shirts – Employee (15)', '$585.00', 'Sent', 'Dec 08, 2026', 'Dec 01, 2026'), ('Q-1041', 'Valley Aero', 'Coveralls – Custom (6)', '$1,620.00', 'Lost', 'Nov 30, 2026', 'Nov 39, 2026'), ('Q-1040', 'ASC', 'Dye-Sub Panels – Graphics Set', '$2,175.00', 'Converted', '—', 'Nov 28, 2026'), ('Q-1039', 'Northstar', 'Gear Bags – Large (10)', '$1,350.00', 'Expired', 'Nov 27, 2026', 'Nov 27, 2026')]

QST = {'Approved': 'fqs-g', 'Sent': 'fqs-c', 'Pending': 'fqs-y', 'Draft': 'fqs-x', 'Converted': 'fqs-p', 'Lost': 'fqs-r', 'Expired': 'fqs-x2', 'Open': 'fqs-y', 'Paid': 'fqs-g', 'Overdue': 'fqs-r', 'Posted': 'fqs-b'}

Q_ACT = [('check-fill', 'Dec 04, 2026 20:46', 'Quote approved by customer (ASC)'), ('send', 'Dec 04, 2026 10:14', 'Quote sent to customer'), ('pencil', 'Dec 03, 2026 18:22', 'Revision R2.1 – pricing and quantities updated'), ('file-text', 'Dec 02, 2026 14:07', 'Quote created (R1.0)')]

QD = {'no': 'Q-1047', 'title': 'Custom Skydive Jersey – ASC Team Order', 'cust': [('Customer:', 'Alaska Skydiving Company (ASC)'), ('Contact:', 'Shane Jardine'), ('Email:', 'shane@alaskaskydiving.com'), ('Phone:', '(907) 357-4422'), ('Customer #:', 'C-0017')], 'det': [('Quote #:', 'Q-1047'), ('Revision:', 'R2.1'), ('Quote Date:', 'Dec 04, 2026'), ('Valid Until:', 'Dec 18, 2026 (14 days)'), ('Terms:', 'Net 30'), ('Sales Rep:', 'Shannon Jardine')], 'lines': [('qd-l1', 'Custom Skydive Jersey – Standard', 'Full sublimation, crew neck, moisture wick', 12, 64.0, 22.4, 18.0, 4.0), ('qd-l2', 'Custom Skydive Jersey – Long Sleeve', 'Full sublimation, performance fit', 6, 72.0, 24.8, 20.0, 4.5), ('qd-l3', 'ASC Team Patch – Embroidered', '3.5" embroidered, sewn or heat applied', 24, 5.5, 1.8, 2.5, 0.2)], 'notes': ['Custom artwork per ASC Team design (v3.2)', 'Sublimation on premium performance fabric (180 gsm)', 'Team patches: 3.5" embroidered, sew-on', 'Lead time: 10–14 business days after approval', 'Shipping: UPS Ground (to be quoted at order)'], 'revs': [('R2.1', 'Dec 04, 2026 20:45', 'SJ', 'Updated qty, 5% discount'), ('R2.0', 'Dec 03, 2026 15:18', 'SJ', 'Artwork v3.2, added patch'), ('R1.0', 'Dec 02, 2026 11:07', 'SJ', 'Initial quote')], 'act': [('send', 'Dec 04, 20:45 – Quote sent to customer (shane@alaskaskydiving.com)'), ('file-text', 'Dec 03, 15:18 – Revision R2.0 created'), ('file-text', 'Dec 02, 11:07 – Quote created')], 'cost': [('#2F80ED', 'Materials', '$588.00', '(44.1%)', 44.1), ('#F5C400', 'Labor', '$486.00', '(36.5%)', 36.5), ('#22C55E', 'Production', '$258.00', '(19.4%)', 19.4)]}

INV_KPI = [('file-text', 'Total Invoiced', '(This Month)', '$148,320.00', 'g', '▲ +12.4% vs. last month'), ('credit-card', 'Payments Received', '(This Month)', '$124,580.00', 'g', '▲ +18.1%'), ('dollar-sign', 'Outstanding Balance', '', '$23,740.00', 'y', '12 Open Invoices'), ('triangle-alert', 'Overdue', '', '$6,250.00', 'r', '3 Invoices'), ('file-text', 'Paid Invoices', '(Last 30 Days)', '28', 'g', ''), ('chart-no-axes-column-increasing', 'Avg. Invoice', 'Value', '$5,297.14', 'g', '')]

INV_AGING = [('#22C55E', 'Current (0–30 Days)', '$17,490.00', '(73.7%)', 73.7), ('#F5C400', '31–60 Days', '$2,000.00', '(8.4%)', 8.4), ('#FF7A00', '61–90 Days', '$1,750.00', '(7.4%)', 7.4), ('#E0262C', 'Over 90 Days', '$2,500.00', '(10.5%)', 10.5)]

INV_6M = [('Jul', 72, 58), ('Aug', 96, 74), ('Sep', 118, 92), ('Oct', 132, 120), ('Nov', 160, 138), ('Dec', 176, 148)]

FINV_TABS = [('file-text', 'All Invoices (42)', ''), ('clock-3', 'Open (12)', 'Open'), ('triangle-alert', 'Overdue (3)', 'Overdue'), ('circle-check', 'Paid (28)', 'Paid'), ('file', 'Drafts (2)', 'Draft'), ('circle-x', 'Canceled (1)', 'Canceled')]

INVOICES = [('INV-10483', 'ASC Skydiving', 'ASC / Team Jerseys – 50 Sets', 'Dec 04, 2026', 'Dec 18, 2026', '$12,750.00', '$12,750.00', 'Open'), ('INV-10482', 'Shane Johnson', 'Paw Covers – 10 Sets', 'Dec 03, 2026', 'Dec 17, 2026', '$940.00', '$0.00', 'Paid'), ('INV-10481', 'HHIO', 'Skydiving Suit – Custom', 'Dec 02, 2026', 'Dec 16, 2026', '$3,250.00', '$3,250.00', 'Open'), ('INV-10480', 'Bob Casserly', 'Gear Bags – 12 Units', 'Dec 01, 2026', 'Dec 15, 2026', '$2,160.00', '$2,160.00', 'Open'), ('INV-10479', 'Alaska Air Sports', 'Apparel – Event Order', 'Nov 20, 2026', 'Dec 04, 2026', '$4,500.00', '$4,500.00', 'Overdue'), ('INV-10478', 'Suzette W.', 'Dye-Sub Panels – Qty 20', 'Nov 19, 2026', 'Dec 03, 2026', '$1,750.00', '$1,750.00', 'Overdue'), ('INV-10477', 'Lake Havasu DZ', 'Jumpsuits – 6 Units', 'Nov 18, 2026', 'Dec 02, 2026', '$2,950.00', '$0.00', 'Paid'), ('INV-10476', 'Malfunction DZ', 'Canopy Bags – 15 Units', 'Nov 17, 2026', 'Dec 01, 2026', '$1,875.00', '$0.00', 'Paid')]

INVD = {'no': 'INV-001876', 'order': 'ORD-004562', 'kpi': [('file-text', 'Invoice Number', 'INV-001876'), ('status', 'Status', 'Open'), ('calendar-days', 'Invoice Date', 'Dec 04, 2026'), ('calendar-days', 'Due Date', 'Dec 18, 2026'), ('database', 'Total Amount', '$2,846.50'), ('', 'Balance Due', '$2,846.50')], 'cust': [('Customer:', 'ASC Skydiving'), ('Customer ID:', 'CUST-00017'), ('Contact:', 'Shane Jardine'), ('Email:', 'shane@ascskydiving.com'), ('Phone:', '(907) 555-4187')], 'lines': [('inv-l1', 'JRS-3000', 'Custom Jersey', 'Custom Team Jersey – Dye Sub', '(ASC Design – Rev B)', 10, 89.0, '10%', '$801.00'), ('inv-l2', 'UPC-1000', 'Ultimate Paw Covers', 'Handlebar Gauntlets – Deluxe', '(Black / Orange – XL)', 4, 249.0, '10%', '$896.40'), ('inv-l3', 'JKT-3200', 'Softshell Jacket', 'Branded Softshell Jacket', '(Hoodoo Forge – Embroidered)', 6, 229.0, '10%', '$1,029.60')], 'notes': ['Custom ASC team order per approved artwork (A-1042).', 'Production completed and ready for pickup at PAAQ.', 'Includes dye-sublimation jerseys, handlebar gauntlets and softshell jackets.'], 'acct': [('PO Number:', 'PO-7784'), ('Terms:', 'Net 14'), ('Sales Rep:', 'Shannon Jardine'), ('Department:', 'Apparel / Custom'), ('Created By:', 'Shannon Jardine (Dec 04, 2026 14:22)')]}

PAY_KPI = [('database', 'Payments (30 Days)', '$86,420.00', 'g', '▲ +12.4% vs prior 30 days'), ('credit-card', 'Credits Issued', '$4,230.00', 'g', '(6 credits)'), ('rotate-ccw', 'Refunds', '$1,280.00', 'g', '(2 refunds)'), ('credit-card', 'Unapplied Payments', '$3,750.00', 'y', '(3 transactions)'), ('scale', 'Open A/R Balance', '$61,380.00', 'o', '(24 invoices)'), ('circle-check', 'Reconciliation', 'Balanced', 'g', 'Last: Dec 04, 2026 19:58')]

PAYMENTS = [('Dec 04, 2026 19:41', 'Payment', 'PAY-013842', 'ASC', 'Inv INV-004987 (Order ORD-10456)', 'visa', '$4,860.00', 'Applied'), ('Dec 04, 2026 16:27', 'Credit', 'CR-002641', 'HHIO', 'Return – Size Exchange (ORD-10433)', '–', '$450.00', 'Open'), ('Dec 03, 2026 14:02', 'Payment', 'PAY-013841', 'Shane J Designs', 'Inv INV-004985', 'apple', '$1,240.00', 'Applied'), ('Dec 03, 2026 11:18', 'Refund', 'RF-000982', 'Bob Casserly', 'Overpayment Refund', 'ACH', '($680.00)', 'Completed'), ('Dec 02, 2026 17:55', 'Payment', 'PAY-013839', 'ASC', 'Inv INV-004982 (Partial)', 'mc', '$2,000.00', 'Applied'), ('Dec 02, 2026 09:20', 'Unapplied', 'PAY-013838', 'HHIO', 'Payment – No Open Invoice', 'ACH', '$3,750.00', 'Unapplied'), ('Dec 01, 2026 15:44', 'Credit', 'CR-002640', 'Alaska Air Sports', 'Price Adjustment (ORD-10421)', '–', '$1,200.00', 'Applied'), ('Dec 01, 2026 10:11', 'Payment', 'PAY-013837', 'Shane J Designs', 'Inv INV-004978', 'visa', '$6,480.00', 'Applied'), ('Nov 30, 2026 16:08', 'Payment', 'PAY-013836', 'ASC', 'Inv INV-004975 (Order ORD-10412)', 'ACH', '$12,500.00', 'Applied'), ('Nov 30, 2026 09:47', 'Refund', 'RF-000981', 'HHIO', 'Damaged Item Return', 'visa', '($600.00)', 'Completed')]

PTYPE = {'Payment': 'fpt-g', 'Credit': 'fpt-b', 'Refund': 'fpt-r', 'Unapplied': 'fpt-y'}

PSTAT = {'Applied': 'fps-g', 'Open': 'fps-y', 'Completed': 'fps-g', 'Unapplied': 'fps-y'}

PAY_METHODS = [('#2F80ED', 'Credit Card', 52.3, '$45,180.00'), ('#22C55E', 'ACH / Bank', 24.9, '$21,540.00'), ('#A855F7', 'Apple Pay', 11.4, '$9,860.00'), ('#F5C400', 'Check', 8.1, '$7,000.00'), ('#FF7A00', 'Other', 3.3, '$2,840.00')]

PAY_ACCTS = [('ASC', '$24,860.00', '$0.00', '$0.00', '$24,860.00'), ('HHIO', '$8,420.00', '$3,750.00', '$450.00', '$4,220.00'), ('Shane J Designs', '$6,480.00', '$0.00', '$0.00', '$6,480.00'), ('Bob Casserly', '$2,980.00', '$0.00', '$0.00', '$2,980.00'), ('Alaska Air Sports', '$18,640.00', '$0.00', '$0.00', '$18,640.00')]

def _base() -> dict[str, Any]:
    return {
        "CUSTOMERS": CUSTOMERS,
        "FIN_KPI": FIN_KPI,
        "FIN_MONTHS": FIN_MONTHS,
        "FIN_REV": FIN_REV,
        "FIN_COST": FIN_COST,
        "FIN_PROFIT": FIN_PROFIT,
        "FIN_COSTS": FIN_COSTS,
        "FIN_PROD": FIN_PROD,
        "FIN_TX": FIN_TX,
        "FIN_30": FIN_30,
        "Q_KPI": Q_KPI,
        "Q_TABS": Q_TABS,
        "QUOTES": QUOTES,
        "QST": QST,
        "Q_ACT": Q_ACT,
        "QD": QD,
        "INV_KPI": INV_KPI,
        "INV_AGING": INV_AGING,
        "INV_6M": INV_6M,
        "FINV_TABS": FINV_TABS,
        "INVOICES": INVOICES,
        "INVD": INVD,
        "PAY_KPI": PAY_KPI,
        "PAYMENTS": PAYMENTS,
        "PTYPE": PTYPE,
        "PSTAT": PSTAT,
        "PAY_METHODS": PAY_METHODS,
        "PAY_ACCTS": PAY_ACCTS,
    }

def fin_dashboard_page() -> dict[str, Any]:
    return {"title": "Financial Dashboard", "sub": "dashboard", **_base()}

def fin_quotes_page() -> dict[str, Any]:
    return {"title": "Quotes & Estimates", "sub": "quotes", **_base()}

def fin_invoices_page() -> dict[str, Any]:
    return {"title": "Invoicing Dashboard", "sub": "invoicing", **_base()}

def fin_payments_page() -> dict[str, Any]:
    return {"title": "Payments & Credits", "sub": "payments", **_base()}


def fin_quote_page(qid: str) -> dict[str, Any]:
    q = deepcopy(QD)
    q["no"] = qid
    return {"title": f"Quote {qid}", "sub": "quote", **_base()}

def fin_invoice_page(iid: str) -> dict[str, Any]:
    v = deepcopy(INVD)
    v["no"] = iid
    return {"title": f"Invoice {iid}", "sub": "invoice", **_base()}

async def api_record_payment(iid: str, body: dict):
    return {
        "invoice": iid,
        "amount": body.get("amount"),
        "method": body.get("method", "Visa"),
        "date": "Dec 04, 2026",
        "status": "Cleared",
        "ok": True,
    }
