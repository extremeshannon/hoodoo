"""Package 011 view-models (North reports & analytics)."""
from __future__ import annotations
from copy import deepcopy
from typing import Any

RA_TABS = [('Analytics Dashboard', '/reports'), ('Sales Reports', '/reports/financial'), ('Production Reports', '/reports/production'), ('Inventory Reports', '/reports/inventory'), ('Material & Waste', '/reports/inventory'), ('Product Profitability', '/reports/financial'), ('Equipment Utilization', '/reports/production'), ('Labor & Productivity', '/reports/production')]

RA_KPI = [('database', 'Total Sales', '$182,460', '▲ +14.8%', 'vs. prior 30 days', 'g', [5, 6, 5, 7, 6, 8, 7, 9, 8, 10]), ('factory', 'Production Output', '1,248 Units', '▲ +12.3%', '', 'g', [4, 5, 4, 6, 5, 7, 6, 6, 8, 9]), ('box', 'Open Orders', '28', '▼ -6.7%', '', 'r', [8, 7, 9, 6, 8, 5, 7, 6, 7, 5]), ('settings', 'On-Time Delivery', '96.4%', '▲ +2.8%', '', 'g', [5, 6, 6, 5, 7, 6, 8, 7, 8, 9]), ('barcode', 'Avg. Unit Cost', '$48.72', '▼ -5.1%', '', 'g', [8, 7, 8, 6, 7, 6, 5, 6, 5, 4])]

RA_DAYS = ['Nov 4', 'Nov 7', 'Nov 10', 'Nov 13', 'Nov 16', 'Nov 19', 'Nov 22', 'Nov 25', 'Nov 28', 'Dec 1', 'Dec 4']

RA_REV = [80, 100, 95, 120, 115, 105, 130, 125, 140, 135, 150, 140, 160, 155, 165, 150, 170, 165, 185, 175, 195, 180, 200, 190, 205, 185, 210, 200, 190, 185]

RA_ORD = [40, 60, 45, 70, 55, 50, 65, 60, 70, 55, 75, 60, 80, 65, 70, 60, 85, 70, 80, 75, 90, 70, 95, 80, 90, 75, 100, 85, 80, 75]

RA_PROD = [('Apparel', 870, 950), ('Skydiving', 1110, 1180), ('Outdoor', 650, 720), ('Paw Covers', 1010, 1050), ('Custom', 590, 660)]

RA_ORDERS = [('#22C55E', 'Completed', 61, 34.3), ('#FF7A00', 'In Production', 56, 31.5), ('#2F80ED', 'In Work', 28, 15.7), ('#F5C400', 'Awaiting Approval', 18, 10.1), ('#9CA3AF', 'On Hold', 8, 4.5), ('#E0262C', 'Cancelled', 7, 3.9)]

RA_TOP = [('rp-p1', 'Ultimate Paw Covers', 326, '$30,644', '46.8%'), ('rp-p2', 'Custom Jerseys', 214, '$25,680', '42.1%'), ('rp-p3', 'Softshell Jackets', 127, '$19,685', '44.3%'), ('rp-p4', 'Team Kits', 96, '$18,240', '41.9%'), ('rp-p5', 'Gauntlets', 142, '$13,448', '48.7%')]

RA_ACT = [('Production Summary', 'Dec 4, 2026  6:42 PM', 'Last 30 Days', 'Forge Admin'), ('Sales by Product', 'Dec 4, 2026  5:18 PM', 'Last 30 Days', 'Forge Admin'), ('Inventory Valuation', 'Dec 4, 2026  4:27 PM', 'Current', 'Inventory'), ('Labor Productivity', 'Dec 3, 2026  9:15 PM', 'Last 7 Days', 'Production'), ('Material Usage & Waste', 'Dec 3, 2026  8:47 PM', 'Last 30 Days', 'Manufacturing')]

RL_KPI = [('layers', '$182,460', 'Sales (30 Days)', '▲ +12.6%', 'g'), ('settings', '48', 'Work Orders', '▲ +8.3%', 'g'), ('box', '96.2%', 'On-Time Completion', '▲ +3.4%', 'g'), ('boxes', '$27,340', 'Material Spend', '▼ -4.8%', 'r'), ('wrench', '87.5%', 'Equipment Utilization', '▲ +6.1%', 'g')]

RL_CATS = [('layout-grid', 'All Reports', 42, 'all'), ('database', 'Sales & Revenue', 7, 'sales'), ('box', 'Production', 6, 'production'), ('box', 'Inventory & Materials', 6, 'inventory'), ('dollar-sign', 'Cost & Profitability', 5, 'cost'), ('settings', 'Equipment & Maintenance', 4, 'equipment'), ('users', 'Labor & Productivity', 4, 'labor'), ('shield-check', 'Quality & Rework', 3, 'quality'), ('user-round', 'Customer & Orders', 4, 'customer')]

RL_FAV = [('chart-no-axes-column-increasing', 'Production Performance', 'Output, completion, on-time', 'Today 06:00', '/reports/production', 'production'), ('database', 'Product Profitability', 'Cost, margin, by product', 'Yesterday 22:00', '/reports/financial', 'cost'), ('box', 'Inventory Status', 'On-hand, low stock, value', 'Today 05:30', '/reports/inventory', 'inventory'), ('wrench', 'Equipment Utilization', 'Run time, usage, downtime', 'Mar 3, 06:00', '/reports/production', 'equipment')]

RL_RECENT = [('Sales Summary – Last 30 Days', 'Mar 3, 2026 08:14', 'sales'), ('Work Order Status', 'Mar 3, 2026 07:52', 'production'), ('Material Consumption', 'Mar 2, 2026 20:11', 'inventory'), ('Labor Productivity', 'Mar 2, 2026 18:07', 'labor'), ('Quality / Rework Summary', 'Mar 1, 2026 21:36', 'quality')]

RL_SCHED = [('chart-no-axes-column-increasing', 'Production Daily Summary', 'Daily @ 06:00', 'Forge Ops (4)'), ('box', 'Inventory Low Stock', 'Daily @ 07:00', 'Purchasing (2)'), ('database', 'Monthly Financial Summary', 'Monthly (1st @ 08:00)', 'Management (3)')]

RB_TYPES = [('chart-no-axes-column-increasing', 'Production Report'), ('shopping-cart', 'Sales Report'), ('archive', 'Inventory Report'), ('layers', 'Material Usage & Waste'), ('tag', 'Product Profitability'), ('settings', 'Equipment Utilization'), ('users', 'Labor & Productivity'), ('sliders-horizontal', 'Custom Report')]

RB_FILTERS = [('calendar-days', 'Date Range', 'Last 30 Days'), ('network', 'Department', 'All Departments'), ('tag', 'Product / Category', 'All Products'), ('settings', 'Machine / Equipment', 'All Equipment'), ('list', 'Production Status', 'All Statuses'), ('users', 'Employee', 'All Employees'), ('user-round', 'Customer', 'All Customers'), ('layers', 'Material', 'All Materials'), ('file-text', 'Work Order', 'All Work Orders')]

RB_CHARTS = [('chart-no-axes-column-increasing', 'Column'), ('activity', 'Line'), ('mountain', 'Area'), ('chart-pie', 'Pie'), ('circle-dot', 'Donut')]

RB_KPI = [('chart-no-axes-column-increasing', '427', 'Units Produced'), ('circle-check', '92.8%', 'On-Time Rate'), ('clock-3', '18.4 hrs', 'Avg. Lead Time'), ('dollar-sign', '$48,726', 'Production Cost'), ('trending-up', '$116,340', 'Est. Revenue')]

RB_ROWS = [('Ultimate Paw Covers', 'Paw Covers', 137, 94.9, '17.2 hrs', '$15,330', '$35,620'), ('Team Jerseys', 'Jerseys', 82, 91.5, '18.7 hrs', '$9,420', '$22,960'), ('Softshell Jackets', 'Jackets', 64, 90.6, '21.1 hrs', '$11,680', '$27,200'), ('Handlebar Gauntlets', 'Gauntlets', 48, 93.8, '16.9 hrs', '$5,760', '$13,440'), ('Insulated Bibs', 'Bibs', 36, 88.9, '24.3 hrs', '$4,980', '$10,620'), ('Other Products', 'Other', 60, 93.3, '19.5 hrs', '$7,556', '$6,500')]

RF_TABS = [('Financial Overview', '/reports/financial'), ('Revenue', '/financials'), ('Invoicing', '/financials/invoices'), ('Payments', '/financials/payments'), ('Margins', '/reports/financial'), ('Costs', '/reports/financial'), ('Profitability', '/reports/financial'), ('Custom Report', '/reports/builder')]

RF_KPI = [('chart-no-axes-column-increasing', 'Revenue', '$482,760.00', '▲ +18.4%', 'vs prior 90 days'), ('file-text', 'Invoiced', '$496,320.00', '▲ +16.9%', ''), ('credit-card', 'Payments', '$451,280.00', '▲ +20.7%', ''), ('layers', 'Total Costs', '$301,940.00', '▲ +12.6%', ''), ('percent', 'Gross Margin', '37.4%', '▲ +2.9 pts', ''), ('trending-up', 'Net Profit', '$180,820.00', '▲ +24.1%', '')]

RF_TREND = [('Sep 2026', 112, 71, 36.5), ('Oct 2026', 139, 87, 37.6), ('Nov 2026', 150, 94, 37.4), ('Dec 2026', 82, 51, 38.6)]

RF_CAT = [('#FF7A00', 'Apparel', 32.6, '$157,520'), ('#2F80ED', 'Skydiving', 18.9, '$91,290'), ('#F5C400', 'Outdoor Gear', 14.7, '$70,920'), ('#D9DDE2', 'Custom / Branding', 14.2, '$68,480'), ('#A855F7', 'Paw Covers', 10.1, '$48,720'), ('#6B7280', 'Other', 9.5, '$45,920')]

RF_COST = [('#FF7A00', 'Materials', 52.1), ('#2F80ED', 'Labor', 24.8), ('#F5C400', 'Subcontract', 8.6), ('#D9DDE2', 'Overhead', 7.9), ('#A855F7', 'Shipping', 4.2), ('#6B7280', 'Other', 2.4)]

RF_MONTHS = [('Dec 2026 (MTD)', '$82,420.00', '$84,160.00', '$71,880.00', '$50,610.00', '$31,810.00', '38.6%', '$26,940.00'), ('Nov 2026', '$149,780.00', '$152,320.00', '$147,200.00', '$93,760.00', '$56,020.00', '37.4%', '$42,610.00'), ('Oct 2026', '$138,920.00', '$142,440.00', '$132,860.00', '$86,710.00', '$52,210.00', '37.6%', '$34,780.00'), ('Sep 2026', '$111,640.00', '$117,400.00', '$99,340.00', '$70,860.00', '$40,780.00', '36.5%', '$28,490.00')]

RI_KPI = [('boxes', '$248,730.00', 'Inventory Value', '↑ +6.8% (90 Days)', 'g'), ('shopping-cart', '$112,460.00', 'Purchases (POs)', '↑ +12.4%', 'g'), ('file-text', '28', 'Purchase Orders', '↑ +16.7%', 'g'), ('truck', '96.8%', 'Supplier On-Time', '↑ +2.9%', 'g'), ('triangle-alert', '14', 'Reorder Alerts', '↑ +4 vs. prior', 'r'), ('box', '91.4%', 'Fill Rate', '↑ +1.8%', 'g')]

RI_TREND = [182, 186, 192, 196, 200, 205, 208, 212, 215, 220, 224, 230, 236, 240, 244, 250]

RI_PO = [('Jul', 15, 23, 46), ('Aug', 18, 26, 62), ('Sep', 10, 24, 55), ('Oct', 16, 23, 80), ('Nov', 22, 27, 70), ('Dec', 18, 31, 98)]

RI_STOCK = [('#22C55E', 'In Stock', '1,512', 82.1), ('#F5C400', 'Low Stock', '106', 5.8), ('#E0262C', 'Reorder Now', '14', 0.8), ('#9CA3AF', 'Out of Stock', '21', 1.1), ('#5BA4E6', 'On Order', '188', 10.2)]

RI_ITEMS = [('ri-1', 'FAB-500D-BLK', 'Cordura® 500D – Black', '58" Wide – Fabric', 'Fabric', '320.0 yd', '48.0 yd', '272.0 yd', '200.0 yd', '400.0 yd', '$8.75 / yd', '$2,800.00', 'In Stock'), ('ri-2', 'FAB-500D-ORG', 'Cordura® 500D – Orange', '58" Wide – Fabric', 'Fabric', '140.0 yd', '20.0 yd', '120.0 yd', '150.0 yd', '300.0 yd', '$8.90 / yd', '$1,246.00', 'Low Stock'), ('ri-3', 'WEB-1.5-BLK', 'Webbing – 1.5" Type 3', 'Mil-Spec – Black', 'Webbing', '1,250.0 ft', '0.0 ft', '1,250.0 ft', '1,000.0 ft', '0.0 ft', '$0.58 / ft', '$725.00', 'In Stock'), ('ri-4', 'HWD-COB-25', 'Cobra® Buckle – 25mm', 'AustriAlpin®', 'Hardware', '96 ea', '12 ea', '84 ea', '100 ea', '200 ea', '$18.50 / ea', '$1,776.00', 'Reorder Now'), ('ri-5', 'THR-T70-ORG', 'Thread – T70 – Orange', 'Bonded Nylon – 8,000m', 'Thread', '36 spool', '4 spool', '32 spool', '40 spool', '48 spool', '$12.60 / spool', '$453.60', 'Low Stock')]

RI_ST = {'In Stock': 'ris-g', 'Low Stock': 'ris-y', 'Reorder Now': 'ris-r'}

RP_KPI = [('layers', '1,842', 'Units Produced', '▲ +12.6%', 'vs. prior 30 days', 'g'), ('timer', '96.4%', 'On-Time Completion', '▲ +4.8 pp', '', 'g'), ('award', '98.7%', 'Quality (First Pass)', '▲ +0.9 pp', '', 'g'), ('users', '487.5 hrs', 'Labor Hours', '▲ +6.2%', '', 'r'), ('settings', '82.1%', 'Machine Utilization', '▲ +7.3 pp', '', 'g'), ('database', '$94,327', 'Production Cost', '▼ -8.9%', 'per unit', 'g')]

RP_DAILY = [62, 48, 70, 55, 66, 72, 58, 64, 78, 52, 68, 74, 60, 82, 66, 70, 58, 76, 64, 80, 62, 72, 68, 56, 74, 66, 70, 78, 60, 64]

RP_MACH = [('Epson 6200 (Print)', 91.4), ('CO₂ Laser 80W', 86.7), ('Bambu A1 (3D)', 78.9), ('Embroidery (M1)', 83.5), ('Sewing Line A', 79.2), ('Sewing Line B', 72.6)]

RP_QUAL = [('#FF7A00', 'First Pass', 98.7), ('#6B7280', 'Rework', 1.1), ('#E0262C', 'Rejected', 0.2)]

RP_COSTS = [('$28,410', 'Material Cost (30.1%)'), ('$38,877', 'Labor Cost (41.2%)'), ('$27,040', 'Overhead (28.7%)')]

RP_INSIGHTS = [('Throughput up 12.6%', '1,842 units vs. 1,636 prior period'), ('Quality at 98.7%', '+0.9 pp improvement'), ('Machine utilization 82.1%', '+7.3 pp improvement'), ('Cost per unit down 8.9%', '$51.24 vs. $56.19 prior period')]

RP_ACTIONS = ['Review Sewing Line B utilization (72.6%)', 'Analyze overhead cost variance (-8.9%)', 'Schedule maintenance: Embroidery (M1)', 'Prepare capacity plan for next 30 days']

RP_WO = [('WO-250401', 'Ultimate Paw Covers', 250, 250, '99.2%', '82.4', '$48.16'), ('WO-250398', 'Skydive Jersey – Team', 120, 120, '98.3%', '46.7', '$52.91'), ('WO-250392', 'Softshell Jacket', 75, 75, '98.7%', '39.1', '$67.48'), ('WO-250388', 'Custom Gauntlets', 200, 200, '99.0%', '68.9', '$49.37'), ('WO-250384', 'Dye-Sub Jersey', 300, 300, '98.5%', '94.7', '$44.19')]

RP_TREND = [('Throughput', '▲ +12.6%', 'g', [4, 5, 4, 6, 5, 6, 7, 6, 8, 7, 8, 9]), ('Labor Efficiency', '▲ +5.9%', 'g', [5, 5, 6, 5, 6, 6, 5, 7, 6, 7, 7, 8]), ('Machine Utilization', '▲ +7.3 pp', 'g', [4, 5, 5, 6, 5, 7, 6, 7, 7, 8, 7, 8]), ('Quality (First Pass)', '▲ +0.9 pp', 'g', [6, 6, 7, 6, 7, 7, 6, 7, 8, 7, 8, 8]), ('Cost per Unit', '▼ -8.9%', 'g', [8, 7, 8, 7, 6, 7, 6, 5, 6, 5, 4, 4])]

RB_PIE = [('#FF7A00', 32.1), ('#FF9A3A', 19.2), ('#F5C400', 15.0), ('#2F80ED', 11.2), ('#A855F7', 8.4), ('#6B7280', 14.1)]

def _base() -> dict[str, Any]:
    return {
        "RA_TABS": RA_TABS,
        "RA_KPI": RA_KPI,
        "RA_DAYS": RA_DAYS,
        "RA_REV": RA_REV,
        "RA_ORD": RA_ORD,
        "RA_PROD": RA_PROD,
        "RA_ORDERS": RA_ORDERS,
        "RA_TOP": RA_TOP,
        "RA_ACT": RA_ACT,
        "RL_KPI": RL_KPI,
        "RL_CATS": RL_CATS,
        "RL_FAV": RL_FAV,
        "RL_RECENT": RL_RECENT,
        "RL_SCHED": RL_SCHED,
        "RB_TYPES": RB_TYPES,
        "RB_FILTERS": RB_FILTERS,
        "RB_CHARTS": RB_CHARTS,
        "RB_KPI": RB_KPI,
        "RB_ROWS": RB_ROWS,
        "RF_TABS": RF_TABS,
        "RF_KPI": RF_KPI,
        "RF_TREND": RF_TREND,
        "RF_CAT": RF_CAT,
        "RF_COST": RF_COST,
        "RF_MONTHS": RF_MONTHS,
        "RI_KPI": RI_KPI,
        "RI_TREND": RI_TREND,
        "RI_PO": RI_PO,
        "RI_STOCK": RI_STOCK,
        "RI_ITEMS": RI_ITEMS,
        "RI_ST": RI_ST,
        "RP_KPI": RP_KPI,
        "RP_DAILY": RP_DAILY,
        "RP_MACH": RP_MACH,
        "RP_QUAL": RP_QUAL,
        "RP_COSTS": RP_COSTS,
        "RP_INSIGHTS": RP_INSIGHTS,
        "RP_ACTIONS": RP_ACTIONS,
        "RP_WO": RP_WO,
        "RP_TREND": RP_TREND,
        "RB_PIE": RB_PIE,
    }

def rpt_analytics_page() -> dict[str, Any]:
    return {"title": "Analytics Dashboard", "sub": "analytics", **_base()}

def rpt_library_page() -> dict[str, Any]:
    return {"title": "Report Library", "sub": "library", **_base()}

def rpt_builder_page() -> dict[str, Any]:
    return {"title": "Report Builder", "sub": "builder", **_base()}

def rpt_financial_page() -> dict[str, Any]:
    return {"title": "Financial Reports", "sub": "financial", **_base()}

def rpt_inventory_page() -> dict[str, Any]:
    return {"title": "Inventory & Purchasing Reports", "sub": "inventory", **_base()}

def rpt_production_page() -> dict[str, Any]:
    return {"title": "Production Performance", "sub": "production", **_base()}


def api_run_report(body: dict):
    return {
        "type": body.get("type", "Production Report"),
        "chart": body.get("chart", "column"),
        "rows": len(RB_ROWS),
        "ok": True,
    }
