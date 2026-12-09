"""Package 009 view-models (North monitor & command)."""
from __future__ import annotations
from copy import deepcopy
from typing import Any

MON_KPI = [('factory', 'Production', '24', 'Active Jobs', '+17% vs. last 24h'), ('box', 'Orders', '12', 'In Production', '+33%'), ('circle-check', 'Approvals', '3', 'Pending', ''), ('boxes', 'Inventory', '1,248', 'Units On Hand', '92% In Stock'), ('settings', 'Equipment', '6 / 7', '', 'Online'), ('cpu', 'AI Agents', '5 / 5', '', 'Active')]

WORKSTATIONS = [('FORGE-01', 'Design / CLO3D', 'Online', 24, 38), ('FORGE-02', 'Artwork / Adobe', 'Online', 41, 62), ('FORGE-03', 'RIP / Print', 'Online', 32, 46), ('FORGE-04', 'Laser / LightBurn', 'Online', 18, 41), ('FORGE-05', 'Production', 'Online', 46, 63), ('FORGE-06', 'AI / Automation', 'Online', 37, 55), ('FORGE-07', 'File / Server', 'Offline (Maint)', 0, 0)]

MON_APPS = [('adobe', 'Adobe Creative Cloud', 'Online'), ('clo', 'CLO3D 2026', 'Online'), ('lb', 'LightBurn', 'Online'), ('ws', 'Wasatch RIP', 'Online'), ('dropbox', 'Dropbox', 'Online'), ('forge', 'Manufacturing (Web)', 'Online'), ('cart', 'Storefront (Web)', 'Online'), ('db', 'Database (Postgres)', 'Online'), ('api', 'API Services', 'Degraded')]

AGENTS = [('pencil-ruler', 'Design Agent', 'Pattern / Fit / Sizing', 'Running', 'PawCover_v14 – Grade Sizes', 76, '12h 37m'), ('image', 'Artwork Agent', 'Artwork / Color / Print Prep', 'Running', 'Generate Print (TIFF)', 89, '12h 31m'), ('scissors', 'Production Agent', 'Job Prep / Nesting / Cut', 'Running', 'Nest – Jersey_TeamSet', 64, '11h 56m'), ('box', 'Inventory Agent', 'Stock / Reorder / Alerts', 'Idle', '—', 0, '12h 40m'), ('workflow', 'Workflow Agent', 'Orders / Routing / Automation', 'Running', 'Route JOB-4766', 100, '12h 29m'), ('search', 'QA Agent', 'Inspection / Compliance', 'Idle', 'Waiting for job', 0, '12h 40m'), ('chart-no-axes-column-increasing', 'Planning Agent', 'Scheduling / Capacity / Labor', 'Running', 'Schedule – Next 7 Days', 58, '12h 33m'), ('refresh-cw', 'Integration Agent', 'Apps / Files / Sync (Dropbox)', 'Running', 'Sync – 14 files', 100, '12h 35m')]

MON_AGENT_TASKS = [('Design AI', 'Generate cut files – JER-102'), ('Manufacturing AI', 'Build BOM – UPC-001'), ('Artwork AI', 'Colorway export – JER-102-A'), ('Production AI', 'Job routing – WO-4587'), ('QA AI', 'Inspection review – WO-4586')]

AUTO_JOBS = [('WO-4587 – Jerseys (12)', 'Cut Files', 100, 'Complete', '—'), ('WO-4588 – Paw Covers (6)', 'Print / RIP', 78, 'Running', '12 min'), ('WO-4589 – Harness Labels', 'Laser Cut', 46, 'Running', '18 min'), ('ART-114 – Team Logo', 'Artwork Export', 25, 'Running', '31 min'), ('BOM-221 – Material List', 'BOM Build', 0, 'Queued', '—'), ('INV-Update – Stock Sync', 'Inventory Sync', 0, 'Queued', '—')]

SYS_HEALTH = [('server', 'Server (VPS)', 'Online', 'Uptime: 14d 6h'), ('database', 'Database', 'Online', 'Latency: 12 ms'), ('cloud', 'Storage (Dropbox)', 'Connected', 'Sync: 2 min ago'), ('network', 'Network', 'Stable', '1.2 Gbps'), ('save', 'Backup', 'OK', 'Last: Dec 4, 02:00'), ('shield-check', 'Security', 'Protected', 'No active threats')]

MON_ALERTS = [('red', 'API Performance Degraded', 'Increased response time (420 ms)', '5 min ago'), ('yel', 'Workstation FORGE-07 Offline', 'Scheduled maintenance', '18 min ago'), ('yel', 'Low Inventory – PIA-T-5038', 'Webbing (Black) at 12% (14 yd)', '31 min ago')]

OUTPUT_24H = [8, 6, 9, 11, 10, 12, 14, 13, 15, 17, 16, 19, 22, 18, 24, 21, 20, 26, 23, 25, 28, 27, 30, 33]

WS = {'name': 'FORGE-WS01', 'role': 'Design / Production Workstation', 'ip': '192.168.10.21', 'uptime': '6d 14h 27m', 'check': '19:42:15', 'gauges': [('CPU', 32, '12-Core  4.7 GHz', 'g'), ('GPU', 41, 'NVIDIA RTX 4070\n12 GB VRAM', 'g'), ('MEMORY', 58, '37.0 / 64.0 GB', 'y'), ('STORAGE', 68, '2.7 / 4.0 TB (SSD)', 'o')], 'details': [('Role:', 'Design / Production'), ('OS:', 'Windows 11 Pro (24H2)'), ('Hardware:', 'Intel i9-14900K / 64 GB / RTX 4070'), ('Agent:', '✓ Forge Agent v1.4.3'), ('Remote Access:', '✓ Enabled')], 'apps': [('clo', 'CLO3D 2026.2', '6%', '4.2 GB', '3h 27m'), ('ai', 'Adobe Illustrator', '4%', '2.1 GB', '2h 56m'), ('ps', 'Adobe Photoshop', '3%', '3.8 GB', '2h 51m'), ('lb', 'LightBurn', '2%', '620 MB', '1h 18m'), ('ws', 'Wasatch RIP', '1%', '1.4 GB', '57m')], 'storage': [('#FF7A00', 'Production Files', '1.10 TB (41%)', 41), ('#2F80ED', 'Design Library', '742 GB (27%)', 27), ('#22C55E', 'Customer Projects', '436 GB (16%)', 16), ('#8A5CFF', 'Applications', '286 GB (11%)', 11), ('#6A7078', 'Other', '144 GB (5%)', 5)], 'controls': [('monitor', 'Remote Connect'), ('refresh-cw', 'Restart Workstation'), ('log-out', 'Shutdown'), ('download', 'Update Forge Agent'), ('wrench', 'Run Maintenance')], 'alerts': [('red', 'Storage > 70%', 'Drive C: at 68% and rising', '19:31'), ('yel', 'LightBurn Update Available', 'v1.7.05 → v1.7.06', '16:07')], 'activity': [('19:41:52', 'g', 'Application Started', 'CLO3D 2026.2 launched'), ('19:31:07', 'y', 'Storage Warning', 'Drive C: reached 68% utilization'), ('18:06:24', 'i', 'File Sync', 'Synced 24 files to Dropbox: /Hoodoo Forge/06 Production/'), ('16:07:19', 'd', 'Update Available', 'LightBurn v1.7.06 available (current: v1.7.05)'), ('12:14:33', 'g', 'Job Completed', 'Cut Job #CF-1187 - Ultimate Paw Covers (12pc)')]}

AG_STATS = [('cpu', 'Total Agents', '8', '8 Active'), ('play', 'Running', '6', ''), ('pause', 'Idle', '2', ''), ('calendar-days', 'Active Tasks', '14', ''), ('layers', 'Queued Tasks', '5', ''), ('circle-check', 'Completed Today', '42', '+68% vs. yesterday'), ('gauge', 'Success Rate', '99.4%', ''), ('clock-3', 'Avg. Task Time', '2m 37s', '')]

AG_QUEUE = [('pencil-ruler', 'JOB-4768', 'Artwork', 'Generate Print Files (TIFF)', 'High', '3m'), ('play', 'JOB-4769', 'Production', 'Nest & Cut – Jersey Set (12)', 'High', '6m'), ('layers', 'JOB-4771', 'Design', 'Create Pattern – Suit v2.1', 'Normal', '12m'), ('calendar-days', 'JOB-4772', 'Planning', 'Update Production Schedule', 'Normal', '18m'), ('workflow', 'JOB-4773', 'Workflow', 'Route to Production', 'Low', '25m')]

AG_ACTIVITY = [('20:26:41', 'Design', 'Pattern Grading', 'PawCover_v14 – Sizes S–3XL', 'Completed'), ('20:24:17', 'Artwork', 'Print Generation', 'Jersey_TeamSet – Print (TIFF)', 'Completed'), ('20:21:55', 'Production', 'Nesting', 'Nest – Cut Set (12)', 'Completed'), ('20:19:08', 'Workflow', 'Job Routing', 'JOB-4766 – Sent to Production', 'Completed'), ('20:17:33', 'Integration', 'File Sync', 'Dropbox – 14 files synchronized', 'OK')]

AG_HEALTH = [('Agent Services', 'Online'), ('Wasatch RIP', 'Connected'), ('Model Services', 'Online'), ('LightBurn', 'Connected'), ('Design (CLO3D)', 'Connected'), ('Dropbox Sync', 'Online'), ('Adobe (AI/PS/ID)', 'Connected'), ('Job Queue', 'Healthy')]

AG_ACT24 = [32, 28, 22, 18, 26, 30, 24, 34, 40, 36, 42, 38, 46, 52, 48, 56, 50, 58, 54, 62, 66, 60, 68, 72]

CMD_STATS = [('clipboard-list', 'Active Jobs', '7', '3 Running • 2 Queued • 2 Paused'), ('chart-no-axes-column-increasing', 'In Production', '12', 'Across 4 Workstations'), ('box', 'Today Completed', '18', '+50% vs. yesterday'), ('clock-3', 'System Uptime', '22h 37m', '99.7%'), ('gauge', 'Overall Health', 'bar', 'Healthy'), ('chart-no-axes-column-increasing', 'Output (24h)', '62 Units', '+18%')]

CMD_WS = [('monitor', 'WS-DESIGN-01', 'Design / Prepress', 'JOB-4764', 78), ('printer', 'WS-PROD-01', 'Print / RIP', 'JOB-4762', 92), ('laser', 'WS-LASER-01', 'Laser Cutting', 'JOB-4765', 61), ('sewing-machine', 'WS-SEW-01', 'Sewing / Assembly', 'JOB-4761', 36), ('circle-check', 'WS-QC-01', 'Quality Control', 'QC-2198', 100), ('box', 'WS-PACK-01', 'Packing / Fulfillment', 'ORD-3054', 45)]

CMD_APPS = [('clo', 'CLO3D 2026.2.180'), ('ai', 'Adobe Illustrator 2026'), ('ps', 'Adobe Photoshop 2026'), ('lb', 'LightBurn 1.7.06'), ('ws', 'Wasatch RIP'), ('bambu', 'Bambu Studio')]

CMD_JOBS = [('play', 'JOB-4766', 'Nest & Cut Files', 'Running', '4 min'), ('play', 'JOB-4767', 'Print (Sublimation)', 'Running', '12 min'), ('file-text', 'JOB-4768', 'Generate BOM', 'Queued', '--'), ('layers', 'JOB-4769', 'Create Cut Package', 'Queued', '--'), ('upload', 'JOB-4770', 'Upload to Dropbox', 'Scheduled', '20:00')]

CMD_EQ = [('printer', 'Epson SC-6200', 'Ready'), ('laser', 'CO₂ Laser 80W', 'Ready'), ('printer-3d', 'Bambu A1', 'Ready'), ('sewing-machine', 'Sewing Station', 'Ready'), ('wrench', 'Others (3)', 'All Online')]

CMD_ACT = [('19:45:21', 'check-fill', 'Job Update', 'JOB-4762 – Print 92%'), ('19:42:08', 'file-text', 'File Generated', 'PawCover_v14_Print.tif (Wasatch RIP)'), ('19:39:55', 'cpu', 'AI Agent', 'Design Agent – Size grading complete (S–3XL)'), ('19:36:17', 'layers', 'System', 'Backup completed – 12.4 GB (Dropbox)'), ('19:33:02', 'shopping-cart', 'Order', 'ORD-3054 – Moved to Production')]

CMD_ALERTS = [('red', 'Storage Threshold', 'C: drive is 71% full (1.42 TB free)', '19:21', 'Warning'), ('yel', 'GPU Temperature', 'GPU reached 61°C (threshold 75°C)', '19:06', 'Watch'), ('blue', 'Application Update Available', 'Adobe Illustrator 2026 (v30.2.1) – Update ready', '18:32', 'Info')]

JQ_STATS = [('layers', '6', 'Running', 'green'), ('file-text', '12', 'Queued', 'blue'), ('circle-check', '148', 'Completed (24h)', 'green'), ('circle-x', '3', 'Failed (24h)', 'red'), ('chart-no-axes-column-increasing', '96.1%', 'Success Rate (24h)', 'green')]

JOBQ = [('P1', 'Running', 'Ultimate Paw Covers – Batch 1267', 'Cut files, print, and queue for sewing (24 sets)', 'factory', 'Production', 'WS-Print-01', 68, '19:21', '~ 19:54 (12m)'), ('P1', 'Running', 'Jersey – Custom Team Order #A5582', 'Sublimation print, cut, and kit (36 units)', 'printer', 'Print & Cut', 'WS-Subl-02', 42, '19:37', '~ 20:18 (36m)'), ('P2', 'Queued', 'Skydiving Suit – Pattern Render', 'CLO3D export, grading and cut file generation', 'box', 'Design', 'AI-CLO-01', None, '—', '~ 20:25'), ('P2', 'Queued', 'Paw Covers – Inventory Recut (L/XL)', 'Generate and cut (18 sets)', 'laser', 'Cut', 'WS-Laser-01', None, '—', '~ 20:40'), ('P3', 'Queued', 'Product Photos – Apparel Line', 'Studio capture and auto-process (12 SKUs)', 'camera', 'Media', 'AI-Photo-01', None, '—', '~ 21:10'), ('P3', 'Completed', 'Web Export – New Products (17)', 'Generate images, specs, and publish to store', 'cloud', 'Publish', 'AI-Web-01', 100, '18:52', '19:08'), ('P3', 'Completed', 'Cut Files – Jersey Restock', 'Generated and delivered to WS-Laser-01', 'laser', 'Cut', 'WS-Laser-01', 100, '18:40', '18:49'), ('P2', 'Failed', 'Sublimation – Artwork Upload', 'File validation failed – missing color profile (sRGB)', 'printer', 'Print', 'WS-Subl-02', 0, '19:16', '19:17')]

LOG_STATS = [('clipboard-list', 'Total Events', '12,486', '(Last 30 Days)', ''), ('user-round', 'User Actions', '4,321', '', 'g'), ('settings', 'System Events', '3,908', '', 'g'), ('factory', 'Production Events', '2,764', '', 'g'), ('monitor', 'Equipment Events', '892', '', 'g'), ('triangle-alert', 'Alerts', '41', '', 'y'), ('circle-check', 'Errors', '12', '', 'r'), ('file-text', 'Audit Ready', 'Compliant', '', 'g')]

LOGS = [('20:35:12', 'ok', 'Production', 'Job Completed', 'Design Agent', 'JOB-4765 – 100% – PawCover_v14'), ('20:33:47', 'cog', 'Automation', 'Workflow Step', 'Production Agent', 'Nest → Generate Outputs'), ('20:31:09', 'file', 'Files', 'File Generated', 'Design Agent', 'PawCover_v14_Print.tif (184.7 MB)'), ('20:28:55', 'bot', 'AI Agent', 'Task Completed', 'Artwork Agent', 'Jersey_TeamSet – Fit/Sizing Done'), ('20:26:41', 'layers', 'System', 'Sync Complete', 'Integration Agent', 'Dropbox – 14 files synchronized'), ('20:24:17', 'warn', 'Alert', 'Temperature Warning', 'System', 'Laser Room – 78°F (threshold 75°F)'), ('20:21:55', 'ok', 'Production', 'Job Started', 'Shannon Jardine', 'JOB-4766 – Cut Package'), ('20:19:08', 'cog', 'Equipment', 'Status Change', 'System', 'WS-LASER-01 – Online'), ('20:16:33', 'user', 'User', 'Login', 'Shannon Jardine', 'Web (Windows) – 192.168.10.24'), ('20:14:08', 'err', 'Error', 'Print Failed (Retrying)', 'Print Agent', 'Epson SC-6200 – Media Not Detected'), ('20:11:47', 'file', 'AI Agent', 'Task Started', 'Design Agent', 'Grade Sizes – PawCover_v15'), ('20:09:21', 'bot', 'System', 'Backup Completed', 'System', 'DB Backup – 12.4 GB (Success)')]

LOG_BREAK = [('#22C55E', 'User Actions', '35% (4,321)', 35), ('#2F80ED', 'System Events', '31% (3,908)', 31), ('#F5C400', 'Production Events', '22% (2,764)', 22), ('#FF7A00', 'Equipment Events', '7% (892)', 7), ('#E0262C', 'Alerts', '0.3% (41)', 0.3), ('#FF4D4F', 'Errors', '0.1% (12)', 0.1), ('#8A5CFF', 'Other', '5% (548)', 5)]

LOG_ALERTS = [('20:24:17', 'Warning', 'Environment', 'Laser Room – 78°F (threshold 75°F)', 'Open'), ('20:14:08', 'Error', 'Printing', 'Epson SC-6200 – Media Not Detected (Retrying)', 'Retrying'), ('18:52:36', 'Warning', 'Production', 'Job-4761 – Long Runtime (22 min)', 'Resolved'), ('16:37:09', 'Warning', 'Equipment', 'Air Compressor – Maintenance Due (100 hrs)', 'Open'), ('12:11:44', 'Error', 'Integration', 'Dropbox Sync – Connection Timeout', 'Resolved')]

LOG_TREND = {'User Actions': ('#22C55E', [1500, 1650, 1700, 1800, 1900, 2050, 2350]), 'System Events': ('#2F80ED', [1250, 1350, 1300, 1450, 1550, 1650, 1950]), 'Production': ('#F5C400', [950, 1000, 980, 1050, 1100, 1150, 1250]), 'Equipment': ('#FF7A00', [300, 320, 310, 330, 340, 360, 400]), 'Alerts/Errors': ('#E0262C', [40, 50, 45, 60, 55, 50, 60])}

HL_STATS = [('heart-pulse', 'Overall Health', 'Healthy', 'All critical systems online', 'g'), ('clock-3', 'Uptime', '99.7%', '(22h 37m)', 'g'), ('triangle-alert', 'Active Alerts', '3', '(1 Critical • 1 Warning • 1 Info)', 'y'), ('layers', 'Monitored Systems', '18 / 18', 'All Online', 'g'), ('monitor', 'Workstations', '6 / 6', 'Online', 'g'), ('cpu', 'AI Agents', '4 / 4', 'Running', 'g'), ('play', 'Automation Jobs', '3 Running', '2 Queued', 'g')]

HL_ALERTS = [('Critical', '19:21', 'Storage (C:)', 'Drive at 71% capacity (1.42 TB free)'), ('Warning', '19:06', 'GPU (Design)', 'Temperature 61°C (threshold 75°C)'), ('Info', '18:32', 'Application', 'Adobe Illustrator 2026 update ready (v30.2.1)')]

HL_OVERVIEW = [('database', 'Database'), ('globe', 'Web/API'), ('folder', 'File Storage'), ('cloud', 'Dropbox Sync'), ('monitor', 'Design Apps'), ('settings', 'Automation'), ('cpu', 'AI Agents'), ('factory', 'Production')]

HL_NET = [('globe', 'Internet', 'Online', '32 ms'), ('server', 'VPS / API', 'Online', '18 ms'), ('cloud', 'Dropbox', 'Connected', '46 ms'), ('shield-check', 'License Servers', 'Online', '72 ms')]

HL_ENV = [('Print Room', '72°F', '45% RH'), ('Laser Room', '68°F', '42% RH'), ('Sewing Room', '70°F', '46% RH'), ('Warehouse', '66°F', '44% RH')]

HL_EVENTS = [('19:54:21', 'g', 'Job Update', 'JOB-4762 – Print 92%', 'Success'), ('19:46:17', 'g', 'Backup', 'Production DB – 12.4 GB (Dropbox)', 'Success'), ('19:39:55', 'y', 'AI Agent', 'Design Agent – Size grading complete (S–3XL)', 'Completed'), ('19:33:02', 'g', 'Order', 'ORD-3054 – Moved to Production', 'Success'), ('19:21:08', 'i', 'System', 'Storage threshold reached (71%)', 'Noted'), ('19:06:44', 'g', 'GPU', 'Temperature 61°C (normal)', 'OK')]

HL_TREND = {'Uptime': ('#22C55E', [99.7, 99.7, 99.7, 99.7, 99.7, 99.7, 99.7, 99.7]), 'CPU Avg': ('#2F80ED', [34, 36, 35, 37, 36, 35, 37, 36]), 'GPU Avg': ('#F5C400', [50, 52, 51, 53, 52, 51, 53, 52]), 'Memory Avg': ('#8A5CFF', [56, 58, 57, 59, 58, 57, 58, 58]), 'Storage Avg': ('#38BDF8', [70, 70, 71, 71, 71, 71, 71, 71])}

APP_STATS = [('layout-grid', 'Total Applications', '8', ''), ('circle-play', 'Running', '6', 'g'), ('square', 'Stopped', '1', ''), ('triangle-alert', 'Error', '1', 'r'), ('monitor', 'Connected Workstations', '4 / 4', ''), ('cpu', 'Total CPU Usage', '28%', 'bar'), ('database', 'Memory Usage', '52%', 'bar'), ('database', 'Storage Usage', '61%', 'bar')]

APPS2 = [('clo', 'CLO3D', '3D Design & Pattern Development', 'Running', '2026.2.180', 'Nov 18, 2026', 'DESIGN-01, DESIGN-02', 8, 37), ('adobe', 'Adobe Creative Cloud', 'Illustrator / Photoshop / InDesign', 'Running', 'v6.7.0 (CC 2026)', 'Nov 20, 2026', 'DESIGN-01, DESIGN-02', 6, 41), ('lb', 'LightBurn', 'Laser Cutting & Engraving', 'Running', '1.7.06', 'Nov 12, 2026', 'LASER-01', 3, 18), ('wasatch', 'Wasatch RIP', 'Print Production / Color Management', 'Running', '9.3.1', 'Nov 15, 2026', 'PRINT-01', 5, 36), ('epson', 'Epson SureColor 6200', 'Print Driver & Control', 'Running', 'v3.00.2026', 'Nov 15, 2026', 'PRINT-01', 2, 21), ('bambu', 'Bambu Studio', '3D Printing (Bambu Lab A1)', 'Running', '1.9.8', 'Nov 10, 2026', 'PRINT3D-01', 4, 28), ('gear', 'Manufacturing Engine', 'Hoodoo Forge Production Services', 'Stopped', '2.4.0', 'Nov 29, 2026', '—', 0, 0), ('bot', 'Automation Agent', 'Job Processing & File Automation', 'Error', '1.6.3', 'Nov 29, 2026', 'FORGE-SRV', 0, 0)]

APP_EVENTS = [('g', '19:37:12', 'Project saved: Ultimate_Paw_Cover_v12.zprj'), ('b', '19:15:48', 'Synchronization complete (Dropbox)'), ('g', '17:08:21', 'Application health check: OK'), ('g', '12:04:33', 'License verified (Online)'), ('g', '08:17:05', 'Application started')]

def _base() -> dict[str, Any]:
    return {
        "MON_KPI": MON_KPI,
        "WORKSTATIONS": WORKSTATIONS,
        "MON_APPS": MON_APPS,
        "AGENTS": AGENTS,
        "MON_AGENT_TASKS": MON_AGENT_TASKS,
        "AUTO_JOBS": AUTO_JOBS,
        "SYS_HEALTH": SYS_HEALTH,
        "MON_ALERTS": MON_ALERTS,
        "OUTPUT_24H": OUTPUT_24H,
        "WS": WS,
        "AG_STATS": AG_STATS,
        "AG_QUEUE": AG_QUEUE,
        "AG_ACTIVITY": AG_ACTIVITY,
        "AG_HEALTH": AG_HEALTH,
        "AG_ACT24": AG_ACT24,
        "CMD_STATS": CMD_STATS,
        "CMD_WS": CMD_WS,
        "CMD_APPS": CMD_APPS,
        "CMD_JOBS": CMD_JOBS,
        "CMD_EQ": CMD_EQ,
        "CMD_ACT": CMD_ACT,
        "CMD_ALERTS": CMD_ALERTS,
        "JQ_STATS": JQ_STATS,
        "JOBQ": JOBQ,
        "LOG_STATS": LOG_STATS,
        "LOGS": LOGS,
        "LOG_BREAK": LOG_BREAK,
        "LOG_ALERTS": LOG_ALERTS,
        "LOG_TREND": LOG_TREND,
        "HL_STATS": HL_STATS,
        "HL_ALERTS": HL_ALERTS,
        "HL_OVERVIEW": HL_OVERVIEW,
        "HL_NET": HL_NET,
        "HL_ENV": HL_ENV,
        "HL_EVENTS": HL_EVENTS,
        "HL_TREND": HL_TREND,
        "APP_STATS": APP_STATS,
        "APPS2": APPS2,
        "APP_EVENTS": APP_EVENTS,
    }

def mon_dashboard_page() -> dict[str, Any]:
    return {"title": "Forge Monitor Dashboard", "sub": "dashboard", **_base()}

def mon_apps_page() -> dict[str, Any]:
    return {"title": "Application Status", "sub": "apps", **_base()}

def mon_agents_page() -> dict[str, Any]:
    return {"title": "AI Agent Monitor", "sub": "agents", **_base()}

def mon_jobs_page() -> dict[str, Any]:
    return {"title": "Automation Job Queue", "sub": "jobs", **_base()}

def mon_logs_page() -> dict[str, Any]:
    return {"title": "Activity Logs", "sub": "logs", **_base()}

def mon_health_page() -> dict[str, Any]:
    return {"title": "System Health & Alerts", "sub": "health", **_base()}

def mon_command_page() -> dict[str, Any]:
    return {"title": "Forge Command Center", "sub": "command", **_base()}


def mon_workstation_page(ws_id: str) -> dict[str, Any]:
    w = deepcopy(WS)
    w["name"] = ws_id
    return {"title": f"Workstation {ws_id}", "sub": "workstation", "w": w, **_base()}

def api_agents_list():
    keys = ("icon", "name", "role", "status", "task", "progress", "uptime")
    return [dict(zip(keys, a)) for a in AGENTS]

def api_monitor_feed():
    import random
    return {
        "cpu": random.randint(18, 40),
        "ram": random.randint(58, 68),
        "disk": 41,
        "up": round(random.uniform(30, 70), 0),
        "down": round(random.uniform(6, 18), 0),
    }

def api_job_action(name: str, action: str):
    return {"job": name, "action": action, "ok": True}
