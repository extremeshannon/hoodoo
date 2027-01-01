"""Help for the Loft side ({name}, {division}). One section per menu item."""
from app.helpcenter.content.goa import QR_ARTICLES

SECTIONS = [
    {"key": "start", "title": "Getting started", "icon": "circle-help", "href": "/loft", "open_label": "Loft Dashboard",
     "summary": "What the Loft side does, how it connects to the website, the app and SkyForge.",
     "paths": [],
     "articles": [
        {"slug": "what", "title": "What the Loft side is for", "body": [
            ("p", "This is the back office for the {division}. It holds every customer, rig and rigging job, and is the official record "
                  "for repacks, inspections, AD/SB compliance and service life."),
            ("list", ["Work Orders: every job on a rig, from drop-off to signed off.",
                      "Invoices & Financials: billing completed work and taking payment.",
                      "Parts & Services: the one price list used everywhere.",
                      "Reserve Repacks: what is due and overdue.",
                      "Customers & Equipment: customers, their rigs and each rig's history.",
                      "Rigging Logbook: the signed record of rigging work.",
                      "Line Sets, Riggers & Certs, QR & Stock, Website Inbox, AD/SB & Service Life."]),
            ("tip", "Use the Forge | Loft | GOA switch at the top of the menu to change sides. The ? button at the top of each page opens its help."),
        ]},
        {"slug": "connected", "title": "Where else this information shows", "body": [
            ("terms", [("Customer website", "Customers see their rigs, repack dates and invoices, pay online and send gear requests. Prices come from Parts & Services."),
                       ("Customer app", "The same as the website, on a phone."),
                       ("SkyForge", "The dropzone reads loft rigs live: dropzone-owned rigs, and jumper rigs whose owner's email matches a SkyForge account. "
                                    "SkyForge only writes pack jobs, jump counts and holds. Rig details are edited only here."),
                       ("Store", "Parts marked Sell in store appear in the online store, with an optional install by the loft.")]),
        ]},
        {"slug": "who", "title": "Who can use it", "body": [
            ("p", "Staff with access to Hoodoo Forge can open the Loft side. Admins also see Dev Center. Customers never see this side; they use the website and app."),
        ]},
     ]},
    {"key": "dashboard", "title": "Loft Dashboard", "icon": "house", "href": "/loft",
     "summary": "Today's jobs, repacks due, action items and quick actions.",
     "paths": ["/loft"],
     "articles": [
        {"slug": "dash", "title": "Reading the dashboard", "body": [
            ("list", ["Recent Rigging Jobs: the latest work orders and their status.",
                      "Reserve Compliance and Repacks Due & Overdue: rigs that need attention soon.",
                      "Action Items: things waiting on someone (unsigned inspections, requests and so on).",
                      "Riggers and Latest Logbook Entries.",
                      "Quick Actions: New Work Order, Record a Repack, Add Customer, Add Equipment, Line Set Builder, Export Logbook."]),
        ]},
     ]},
    {"key": "work_orders", "title": "Work Orders", "icon": "clipboard-list", "href": "/loft/work-orders",
     "summary": "Open a job, inspect and pack with the checklist, add line items, sign off.",
     "paths": ["/loft/work-orders", "/loft/intakes"],
     "articles": [
        {"slug": "new", "title": "Open a work order", "body": [
            ("steps", ["Use New Work Order (or Work Order on a customer or rig page).",
                       "Pick the customer and rig, the type of job and the due date.",
                       "Create work order. It starts as Open."]),
            ("p", "Statuses: Open, Scheduled, In Progress, Completed, Cancelled. Change them with Update on the work order."),
            ("tip", "Customers who use the drop-off QR form get a customer, rig and work order made for them. Check the photos and details on the work order."),
        ]},
        {"slug": "inspect", "title": "Inspection & packing checklist", "body": [
            ("p", "Inspection & Packing on a reserve repack work order opens the packing checklist. The right checklist is picked from the rig's gear type:"),
            ("list", ["Tandem rigs: the UPT Sigma tandem reserve packing checklist.",
                      "Pilot emergency rigs: the pilot emergency parachute checklist.",
                      "Everything else: the sport reserve packing checklist."]),
            ("p", "Only the latest approved revision of a checklist is used. Work through each item, add findings and notes, then Sign & complete. "
                  "On signing, the checked intake values (serial numbers, dates, AAD) become the rig's record."),
            ("warn", "The AAD-installed switch is forced on for tandem and student rigs, because an AAD is always required on those."),
        ]},
        {"slug": "lines", "title": "Line items (I&R, A&R, parts)", "body": [
            ("p", "Edit lines on the work order adds what will be billed. Pick items from Parts & Services: each item can add a part line and a service (install) line."),
            ("terms", [("I&R", "Inspect & Repack."), ("A&R", "Assemble & Repack, one line.")]),
            ("tip", "Once a work order is on a sent invoice its lines are locked. Void the invoice to change them."),
        ]},
     ]},
    {"key": "financials", "title": "Invoices & Financials", "icon": "dollar-sign", "href": "/loft/financials",
     "summary": "Bill completed work, send invoices, record payments, online pay.",
     "paths": ["/loft/financials", "/loft/invoices"],
     "articles": [
        {"slug": "tabs", "title": "The Financials page", "body": [
            ("p", "The tiles show what is ready to invoice, what is owed, overdue, billed and collected this month. The tabs are "
                  "Ready to Invoice, Invoices, Payments, Monthly Totals and Settings. Export CSV gives the list you are looking at."),
            ("p", "Company total at the bottom shows the loft, Hoodoo and the two together. Company Financials opens the full page for both, with vendor invoices and the accountant export."),
        ]},
        {"slug": "invoice", "title": "Make and send an invoice", "body": [
            ("steps", ["On Ready to Invoice (or Create Invoice on a completed work order) choose the customer.",
                       "Tick the completed work orders to include. One invoice is for one customer and can hold many work orders.",
                       "Make draft invoice. Check the lines and notes, then Save draft.",
                       "Send invoice. Sending emails the PDF to the customer and locks the invoice. Send again re-sends it."]),
            ("p", "Invoice numbers run HHIO-20001 and up. Tax is 0 and terms are Due on receipt unless changed in Settings."),
            ("warn", "A sent invoice can't be edited. Void invoice and make a new one if it is wrong."),
        ]},
        {"slug": "pay", "title": "Payments", "body": [
            ("list", ["Record payment for cash, check or card taken in person.",
                      "Online payment: the invoice email has a private pay link. The customer pays by card without signing in, and the payment is recorded after the card company confirms it.",
                      "Customers signed in on the website or app can also pay from their invoices."]),
            ("tip", "Online card payments are in test mode until the owner switches live payments on."),
        ]},
        {"slug": "dz", "title": "Dropzone rigs", "body": [
            ("p", "Rigs owned by the dropzone have no personal owner. Their work is billed to the dropzone's customer account, set in Settings."),
        ]},
     ]},
    {"key": "catalog", "title": "Parts & Services", "icon": "tag", "href": "/loft/catalog",
     "summary": "The one price list for work orders, the website price list and the store.",
     "paths": ["/loft/catalog"],
     "articles": [
        {"slug": "one", "title": "One list, used everywhere", "body": [
            ("p", "Each item has a part price and a service (install) price. The same item feeds work order lines, the price list on the customer website, and the online store."),
            ("terms", [("On price list", "Shows on the website's pricing page."),
                       ("Sell in store", "Shows in the online store under Parachute Parts, with a choice of Part only or Installed by the loft (part + service)."),
                       ("Summary", "The short description shown to customers.")]),
            ("warn", "Change prices only here. The website and store read them from this list."),
        ]},
        {"slug": "import", "title": "Add, import and export", "body": [
            ("p", "New item adds one. Import a list takes a CSV from a spreadsheet. Export CSV downloads the current list."),
            ("tip", "A store order with installation also creates a gear request in Website Inbox, so the loft knows the part is coming in to be installed."),
        ]},
     ]},
    {"key": "repacks", "title": "Reserve Repacks", "icon": "calendar", "href": "/loft/repacks",
     "summary": "Repack schedule and compliance across every customer's rigs.",
     "paths": ["/loft/repacks"],
     "articles": [
        {"slug": "due", "title": "What is due", "body": [
            ("p", "Reserve Repacks lists rigs by repack due date, with overdue first. Search finds a rig or customer, and Export downloads the list."),
            ("p", "The repack interval is 180 days. Record a Repack (on the dashboard) or a signed reserve repack work order sets the new date."),
            ("tip", "Inactive customers and rigs are left out of due and overdue lists."),
        ]},
     ]},
    {"key": "customers", "title": "Customers & Equipment", "icon": "users", "href": "/loft/customers",
     "summary": "Customers, their rigs, each rig's page, and marking things inactive.",
     "paths": ["/loft/customers", "/loft/rigs"],
     "articles": [
        {"slug": "cust", "title": "Customers", "body": [
            ("steps", ["Add customer, fill in name, email and phone, and Save customer.",
                       "Add equipment to give them a rig.",
                       "Work Order starts a job for them."]),
            ("p", "The email links the customer to their website login and, for skydivers, to their SkyForge account."),
            ("p", "This is one list shared with Hoodoo: the same customer shows in Forge > Customers. Name, email, phone, address and Active are the same on both sides. "
                  "The Invoices tab shows loft and Hoodoo invoices together, and the Hoodoo tab shows their orders, quotes and payment terms."),
        ]},
        {"slug": "rig", "title": "A rig's page", "body": [
            ("p", "The rig page shows the harness/container, reserve, main and AAD, its AD/SB & service-life status, its rigging logbook and its work orders. "
                  "Edit changes the components, serial numbers, dates of manufacture and gear type."),
            ("tip", "Gear type matters: it picks the packing checklist and decides which rules apply (tandem, student, pilot rig and so on)."),
        ]},
        {"slug": "inactive", "title": "Inactive customers and rigs", "body": [
            ("p", "Mark inactive hides a customer or rig from lists, counts, due lists, pickers and the customer portal, but keeps all history. "
                  "Marking a customer inactive offers to mark their rigs too. Show inactive brings them back into view, and Reactivate restores them."),
        ]},
     ]},
    {"key": "logbook", "title": "Rigging Logbook", "icon": "book-open", "href": "/loft/logbook",
     "summary": "The signed record of all rigging work.",
     "paths": ["/loft/logbook"],
     "articles": [
        {"slug": "log", "title": "Using the logbook", "body": [
            ("p", "Every signed repack, inspection and repair is written here with the rigger and seal. Filter by kind of work or by rig, search by name or serial, and Export CSV for your records."),
        ]},
     ]},
    {"key": "line_sets", "title": "Line Sets", "icon": "layers", "href": "/loft/line-sets",
     "summary": "Build a line set and print a line cut sheet from manufacturer trim charts.",
     "paths": ["/loft/line-sets"],
     "articles": [
        {"slug": "build", "title": "Build a line set", "body": [
            ("steps", ["Open Line Sets and pick the canopy make, model and size (or start from a rig).",
                       "Choose the line type and check the values.",
                       "Generate line cut sheet, then Print."]),
            ("p", "Manufacturer trim charts lists every chart on file. A rig page links straight to the chart for its main canopy."),
            ("warn", "Always check the manufacturer's current chart before cutting. Some charts are PDF-only."),
        ]},
     ]},
    {"key": "riggers", "title": "Riggers & Certs", "icon": "badge-check", "href": "/loft/riggers",
     "summary": "Riggers and packers, their ratings and seals.",
     "paths": ["/loft/riggers"],
     "articles": [
        {"slug": "riggers", "title": "Keep the list current", "body": [
            ("p", "Add rigger with name, certificate number, rating and seal symbol. Rating is one of Master Rigger, Senior Rigger or Main Parachute."),
            ("warn", "Rigger names are stored on past records. Ask before renaming someone so their history is updated too."),
        ]},
     ]},
    {"key": "qr", "title": "QR & Stock", "icon": "qr-code", "href": "/loft/qr",
     "summary": "Machines, boxes and parts with QR labels and restock links.",
     "paths": ["/loft/qr"], "articles": QR_ARTICLES},
    {"key": "website", "title": "Website Inbox", "icon": "globe", "href": "/loft/website",
     "summary": "Gear requests, contact messages, accounts to confirm and the drop-off QR form.",
     "paths": ["/loft/website", "/loft/intake-qr"],
     "articles": [
        {"slug": "requests", "title": "Gear requests and messages", "body": [
            ("p", "Gear requests come from the website, the app and store orders with installation. Make work order turns one into a job. "
                  "Close it when it's handled. Contact messages are marked Read once answered."),
            ("p", "Spam holds anything the spam check caught. No alert is sent for spam. Not spam moves it back."),
        ]},
        {"slug": "accounts", "title": "Accounts to confirm", "body": [
            ("p", "These people signed up on the website with the email of an existing loft customer. Choose It's them only if you are sure: "
                  "they will see that customer's rigs and history. Otherwise choose Not them."),
        ]},
        {"slug": "dropoff", "title": "Rig drop-off QR form", "body": [
            ("p", "Print manifest QR code makes a poster for the counter. Customers scan it, fill in their rig and photos, and a customer, rig and work order are made for them."),
        ]},
     ]},
    {"key": "emails", "title": "Customer Emails", "icon": "mail", "href": "/loft/emails",
     "summary": "Every email the loft sends: reminders, thank-you notes, account and invoice emails. Switches, previews and history.",
     "paths": ["/loft/emails"],
     "articles": [
        {"slug": "types", "title": "What goes out, and when", "body": [
            ("p", "Customer Emails lists every email {name} sends, grouped as Account, Service, Reminders, Billing and Loft alerts. "
                  "Each row says who gets it, what sends it and when. Preview opens it with sample data; Test sends that sample to the loft mailbox."),
            ("list", ["Coming due reminders: every night at 3:00 AM Alaska. One email per customer lists everything coming due on their rigs: "
                      "reserve repack (30 and 7 days before, and when overdue), AAD service life (90 and 30 days), AAD battery / maintenance / cutter "
                      "(60 and 14 days), and other service-life limits and open ADs/SBs that definitely apply (60 and 14 days).",
                      "Dropzone rigs digest: all dropzone-owned rigs in one email to the dropzone customer set under Invoices & Financials > Settings.",
                      "Thank you for your business: when a work order is marked Completed (signing the inspection does it). It shows the rig's next "
                      "reserve repack due date. Sent once per work order. Dropzone rigs are skipped unless you tick the setting.",
                      "Account emails: welcome on sign-up, My Loft invite, password reset, password changed. Billing: invoice, payment receipt.",
                      "Loft alerts go to the loft mailbox (new drop-off, message, gear request, account to confirm, paid online, store install)."]),
            ("tip", "Each reminder item goes once per due date and stage, so a customer never gets the same reminder twice. "
                    "When their rig is repacked the new due date starts a new cycle."),
        ]},
        {"slug": "switches", "title": "Turn emails on or off", "body": [
            ("p", "Use Turn off / Turn on next to an email. Emails marked Always on are part of a sign-in or billing step (password links, "
                  "the rig check-in email that carries a new account's password link, invoices) and can't be switched off."),
            ("p", "Reminder Settings holds the lead times (days before the due date, separated by commas). Empty a box to stop that kind of reminder."),
        ]},
        {"slug": "overdue", "title": "Old overdue items are held", "body": [
            ("p", "Only items that went overdue within the overdue window (30 days unless you change it) get an overdue email. Anything "
                  "overdue for longer, like reserves that ran out over the winter shutdown, is held: it shows under Next Run Preview > Held "
                  "and never goes out on its own. Call those customers, or widen the window if you want them emailed."),
        ]},
        {"slug": "optout", "title": "Customers who don't want email", "body": [
            ("p", "Every reminder and thank-you email has an unsubscribe link that works without logging in. Customers can also switch "
                  "it in My Loft > Email Preferences. On a customer's page, tick Don't send reminder & thank-you emails to do it for them. "
                  "Account, password and invoice emails still go."),
            ("p", "Inactive customers and inactive rigs never get reminders. Customers with no email on file are listed under Skipped."),
        ]},
        {"slug": "invite", "title": "Invite a customer to My Loft", "body": [
            ("p", "On a customer's page, Invite to My Loft makes their website login (or links the one they have) and emails a link to set "
                  "their password. The link is good for 7 days. Resend My Loft invite sends a fresh link."),
        ]},
        {"slug": "history", "title": "Next run and history", "body": [
            ("p", "Next Run Preview shows exactly who would get an email tonight and what is in it, plus what is held or skipped. Nothing is sent from it. "
                  "Sent History lists every email that went out (or failed), tests, and email preference changes."),
        ]},
     ]},
    {"key": "compliance", "title": "AD/SB & Service Life", "icon": "shield-check", "href": "/loft/compliance",
     "summary": "Automatic AD/SB and service-life checks, and when a rig goes out of service.",
     "paths": ["/loft/compliance"],
     "articles": [
        {"slug": "how", "title": "How the checks work", "body": [
            ("p", "Every active rig is checked against the AD / SB library and the service-life rules when it is added or edited, and every night. "
                  "Check all rigs now runs it straight away."),
            ("terms", [("Verified", "Entries and rules checked against the source. A definite finding takes the rig out of service."),
                       ("Needs review", "Not yet checked against the source. It shows a warning only."),
                       ("Advisory", "Information only, never grounds a rig.")]),
            ("warn", "With automatic out-of-service on, a rig with an open Verified AD or an expired life limit goes out of service by itself. "
                     "It comes back automatically once the record is fixed."),
        ]},
        {"slug": "fix", "title": "Clear a finding", "body": [
            ("steps", ["Open the rig's compliance page (Open compliance on the rig page).",
                       "Record compliance for the AD or SB (complied, with date and rigger), or add the service event, such as an AAD battery change or a life extension.",
                       "Save. The rig is checked again."]),
            ("tip", "If a maker or model name isn't recognised, it shows under Names. Map it to the right maker so the rules apply."),
        ]},
        {"slug": "library", "title": "Library, rules and updates", "body": [
            ("p", "AD / SB Library lists every directive and bulletin with which rigs it applies to. Add AD / SB adds one by hand. "
                  "Service-Life Rules lists the manufacturer limits used. Sources are checked weekly; new finds appear under Updates as Needs review "
                  "until someone adds them to the library or dismisses them."),
        ]},
     ]},
    {"key": "mdc", "title": "Maintenance Dev Center", "icon": "clipboard-pen", "href": "/loft/mdc",
     "summary": "Draft procedures and checklists, reviewed and approved by the owner.",
     "paths": ["/loft/mdc"],
     "articles": [
        {"slug": "mdc", "title": "What the MDC is", "body": [
            ("p", "The Maintenance Development Center holds procedures and checklists while they are written and reviewed. Each item can be commented on, "
                  "and the owner approves a document one revision at a time."),
            ("warn", "Only approved revisions are used for real work. A document becomes an operational checklist only when the owner says so."),
        ]},
     ]},
    {"key": "devcenter", "title": "Dev Center", "icon": "list-checks", "href": "/loft/dev-center", "roles": "admin",
     "summary": "Admins: track changes and approve new work.",
     "paths": ["/loft/dev-center"],
     "articles": [
        {"slug": "dc", "title": "Using Dev Center", "roles": "Admin", "body": [
            ("p", "Every change to this side has an item (LFT-number) with what was done and its status. Approve moves an idea to Ready to build; "
                  "Request changes sends it back with your note."),
        ]},
     ]},
]
