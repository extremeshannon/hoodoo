"""Help for the GOA side ({name}): aircraft records and maintenance. One section per menu item."""

QR_ARTICLES = [
    {"slug": "qr-what", "title": "What QR & Stock does", "body": [
        ("p", "QR & Stock keeps track of machines, boxes and bins, and parts and materials. Each one gets a QR label. "
              "Scanning a label with a phone camera opens that item's page here (you sign in first)."),
        ("terms", [("Machine", "A tool or machine with its manual, supplies and a service log."),
                   ("Box / bin", "A case or bin with compartments. Its page lists what is inside."),
                   ("Part / material", "One stocked item with quantity, low-stock level, supplier and restock link.")]),
        ("tip", "Codes start with the side's prefix, then M (machine), B (box) or P (part), for example GOA-P-0001."),
    ]},
    {"slug": "qr-use", "title": "Use a part, restock, print labels", "body": [
        ("steps", ["Scan the part's label (or open Parts & Materials and search).",
                   "Tap Used 1 when you take one. The quantity drops and the change is logged in Stock History.",
                   "When a part is at or under its low-stock level it shows on the Restock List. Use Request restock, "
                   "or on the Restock List use Add everything that's low.",
                   "Open the supplier link to buy, then mark the line Ordered. Mark it Received when it arrives, which adds the quantity back.",
                   "Print Labels makes label sheets for machines, boxes or parts."]),
        ("tip", "Import / Export takes a spreadsheet of parts. A box column creates the boxes for you."),
    ]},
]

SECTIONS = [
    {"key": "start", "title": "Getting started", "icon": "circle-help", "href": "/goa", "open_label": "Fleet",
     "summary": "What {name} is, who can sign in, and what each role can do.",
     "paths": [],
     "articles": [
        {"slug": "what", "title": "What this side is for", "body": [
            ("p", "{name} keeps the records for the aircraft it owns: logbooks, squawks, groundings, ADs and SBs, "
                  "inspections, work orders, engines, props and parts. It is the official record for these aircraft."),
            ("p", "Jump operations (loads, pilots on duty, flight logs) stay in SkyForge. SkyForge shows the basics of each "
                  "jump plane and sends squawks and hours here."),
            ("list", ["Fleet: every aircraft and what needs attention.",
                      "Squawks: problems reported by pilots and mechanics.",
                      "Work Orders: the work done to fix and inspect aircraft.",
                      "Due & Compliance: inspections, ADs and anything coming due.",
                      "Engines, Props & Parts: life-limited parts and their history.",
                      "Mechanics: who can be named on a sign-off.",
                      "Website Inbox: messages from the public website.",
                      "QR & Stock: hardware and supplies with QR labels."]),
        ]},
        {"slug": "signin", "title": "Signing in", "body": [
            ("p", "Staff sign in with their SkyForge account at the GOA sign-in page. Right now only SkyForge admins and chief pilots get in. "
                  "A SkyForge admin becomes GOA Admin here, and a chief pilot becomes Chief Pilot. If someone's SkyForge role changes, "
                  "their GOA access follows within a few minutes."),
            ("tip", "Hoodoo Forge staff can also reach GOA from the Forge | Loft | GOA switch at the top of the menu."),
        ]},
        {"slug": "roles", "title": "Who can do what", "body": [
            ("terms", [("Pilot", "View everything, report squawks, ground an aircraft."),
                       ("Mechanic", "All of the above, plus update hours, add ADs, inspections, parts and work orders, and work on them."),
                       ("Chief Pilot", "All of the above, plus enter logbook sign-offs, return to service, sign inspections and ADs, complete work orders, answer the inbox."),
                       ("Admin", "Everything, plus add and edit aircraft, the jump plane switch and the mechanics list.")]),
            ("warn", "Any pilot or mechanic can ground an aircraft. Only a chief pilot or admin can return it to service."),
        ]},
        {"slug": "help", "title": "Getting help on any page", "body": [
            ("p", "The ? button at the top of each page opens the help for that page. Use the search box on this page to find a topic by word."),
        ]},
     ]},
    {"key": "fleet", "title": "Fleet & aircraft", "icon": "house", "href": "/goa", "open_label": "Fleet",
     "summary": "The fleet list, an aircraft's page, hours, photo and the jump plane switch.",
     "paths": ["/goa", "/goa/aircraft"],
     "articles": [
        {"slug": "fleet-list", "title": "The fleet page", "body": [
            ("p", "Fleet lists every aircraft with its status, hours and anything coming due. Coming Due and Open Squawks below it "
                  "cover the whole fleet. Click a tail number to open the aircraft."),
            ("p", "Admins add aircraft with Add Aircraft."),
        ]},
        {"slug": "aircraft-page", "title": "An aircraft's page", "body": [
            ("p", "The top shows the tail number, status and whether it is a jump plane. The tabs hold its records:"),
            ("list", ["Overview: hours, engine and propeller, specifications, open squawks, open work orders, what is coming due, notes and groundings.",
                      "Logbooks: signed logbook entries and their scans.",
                      "Squawks, ADs & SBs, Inspections, Work Orders, Engines & Components.",
                      "STC / 337: approvals and field approvals with their files.",
                      "Documents: other papers for the aircraft.",
                      "History: every change made to the record, by whom and when."]),
        ]},
        {"slug": "hours", "title": "Updating hours", "roles": "Mechanic and up", "body": [
            ("p", "Use Update hours on the Overview to set Hobbs and tach. For jump planes, SkyForge also sends the hours from pilot flight logs, "
                  "so you usually only need this for non-jump flights or corrections."),
        ]},
        {"slug": "jump-plane", "title": "The jump plane switch", "roles": "Admin", "body": [
            ("p", "A jump plane shows in SkyForge, where manifest can put it on loads and pilots can see it and report squawks. "
                  "Turn it on or off with Show in SkyForge / Hide from SkyForge on the aircraft page, or the Jump plane box on Edit aircraft."),
            ("tip", "SkyForge checks for changes every minute, so a switch or a grounding shows there within about a minute."),
        ]},
     ]},
    {"key": "squawks", "title": "Squawks", "icon": "triangle-alert", "href": "/goa/squawks",
     "summary": "Reporting problems, and how a squawk becomes work.",
     "paths": ["/goa/squawks"],
     "articles": [
        {"slug": "report", "title": "Report a squawk", "body": [
            ("steps", ["Open the aircraft and go to the Squawks tab, then Report a squawk.",
                       "Give it a title, the system (engine, airframe, avionics and so on), the priority, the date and Hobbs.",
                       "Under What's wrong, describe what you saw: where, when, and what it did. One problem per squawk.",
                       "Report squawk. It shows on the fleet page until it is closed."]),
            ("warn", "A critical squawk doesn't ground the aircraft by itself. Use Ground aircraft if it isn't safe to fly."),
            ("tip", "Pilots can also report squawks from SkyForge on the jump plane's page. Those land here too."),
        ]},
        {"slug": "work", "title": "Working a squawk", "roles": "Mechanic and up", "body": [
            ("p", "Open the squawk to update its status or notes, or start a work order from it. Closing the work order records the fix. "
                  "The Squawks page has a CSV export of the list."),
        ]},
     ]},
    {"key": "grounding", "title": "Grounding & return to service", "icon": "shield-check", "href": "/goa",
     "open_label": "Fleet",
     "summary": "Taking an aircraft out of service and putting it back.",
     "paths": [],
     "articles": [
        {"slug": "ground", "title": "Ground an aircraft", "roles": "Pilot, mechanic and up", "body": [
            ("steps", ["Open the aircraft and use Ground aircraft.",
                       "Give the reason (and the squawk if there is one).",
                       "Save. The aircraft shows Grounded here and in SkyForge, and it can't be put on a load."]),
        ]},
        {"slug": "rts", "title": "Return to service", "roles": "Chief Pilot, Admin", "body": [
            ("steps", ["Make sure the work is done and recorded (work order completed or logbook entry signed).",
                       "Open the aircraft and use Return to service.",
                       "Pick the mechanic who did the work and save. The grounding closes with who, when and the mechanic's certificate."]),
            ("p", "Every grounding stays in the Groundings list on the aircraft's Overview."),
        ]},
     ]},
    {"key": "logbooks", "title": "Logbooks", "icon": "book-open", "href": "/goa",
     "open_label": "Fleet",
     "summary": "Logbook entries are the mechanic's sign-off. How to enter, amend and attach scans.",
     "paths": ["/goa/logbook", "/goa/entry"],
     "articles": [
        {"slug": "entry", "title": "Enter a logbook entry", "roles": "Chief Pilot, Admin", "body": [
            ("p", "The entry is the mechanic's sign-off. A chief pilot or admin enters it and picks the mechanic from the list. Nobody types a signature."),
            ("steps", ["Open the aircraft and choose New logbook entry.",
                       "Pick the type (maintenance, inspection, annual, 100-hour and so on), the date and the hours.",
                       "Write the work done, pick the mechanic, and save the signed entry.",
                       "Add scans of the paper entry to the entry if you have them."]),
        ]},
        {"slug": "amend", "title": "Fix a mistake (Amend)", "body": [
            ("p", "Once saved, an entry is locked. To correct it, open the entry and choose Amend. The original stays in the record and the amendment is added."),
            ("tip", "Entries copied from SkyForge's old records are marked as copied and are locked the same way."),
        ]},
     ]},
    {"key": "work_orders", "title": "Work Orders", "icon": "clipboard-list", "href": "/goa/work-orders",
     "summary": "Plan the work, log parts and hours, and sign it off.",
     "paths": ["/goa/work-orders"],
     "articles": [
        {"slug": "new", "title": "Open a work order", "roles": "Mechanic and up", "body": [
            ("steps", ["Use New work order (or start one from a squawk).",
                       "Pick the aircraft and describe the job. Link the squawks it fixes.",
                       "Save. It shows on the aircraft and on the Work Orders list until completed or cancelled."]),
        ]},
        {"slug": "parts-labor", "title": "Parts and labor", "body": [
            ("list", ["Add part: pick from Parts on the shelf (QR & Stock) to take it out of stock, or type a part that isn't stocked.",
                      "Log hours: add labor time by person. The work order totals it.",
                      "Work performed: write what was actually done. This becomes the logbook wording."]),
        ]},
        {"slug": "complete", "title": "Complete and sign off", "roles": "Chief Pilot, Admin", "body": [
            ("p", "Complete work order needs the work performed written in. It makes the logbook entry from that wording, signed with the mechanic picked from the list, "
                  "and can close the squawks it fixed. Cancel work order closes it without a sign-off."),
        ]},
     ]},
    {"key": "compliance", "title": "Due & Compliance", "icon": "shield-check", "href": "/goa/compliance",
     "summary": "Inspections, ADs and SBs, and what is coming due by date or hours.",
     "paths": ["/goa/compliance"],
     "articles": [
        {"slug": "due", "title": "Reading the due list", "body": [
            ("p", "Due & Compliance lists every inspection, AD and life-limited item with its next due date or hours, worst first. "
                  "Use CSV or Print to take it with you."),
        ]},
        {"slug": "inspections", "title": "Inspections", "body": [
            ("p", "On the aircraft's Inspections tab, Add the standard list adds annual, 100-hour, ELT, transponder, pitot-static and oil. "
                  "Each has an interval in months or hours. Sign inspection records it done and moves the next due."),
        ]},
        {"slug": "ads", "title": "ADs and SBs", "body": [
            ("p", "Mechanics add ADs and SBs on the aircraft's ADs & SBs tab. A chief pilot or admin signs the compliance entry when it is complied with."),
            ("warn", "Recurring ADs don't calculate their next due yet. Note the interval in the AD's notes and check them on the due list."),
        ]},
     ]},
    {"key": "components", "title": "Engines, Props & Parts", "icon": "cog", "href": "/goa/components",
     "summary": "Engines, propellers and life-limited components, with their events.",
     "paths": ["/goa/components"],
     "articles": [
        {"slug": "comp", "title": "Track a component", "body": [
            ("p", "Each component has its serial number, where it is installed, times since new and overhaul, and limits. "
                  "Add events (installed, removed, overhauled, inspected) so the history stays complete."),
        ]},
     ]},
    {"key": "mechanics", "title": "Mechanics", "icon": "wrench", "href": "/goa/mechanics",
     "summary": "The list of mechanics who can be named on sign-offs.",
     "paths": ["/goa/mechanics"],
     "articles": [
        {"slug": "list", "title": "Keep the mechanics list current", "roles": "Admin", "body": [
            ("p", "Add each mechanic with their certificate type and number. Sign-offs pick from this list, so a mechanic must be here before their work can be signed."),
        ]},
     ]},
    {"key": "invoices", "title": "Lease Invoices", "icon": "file-text", "href": "/goa/invoices",
     "summary": "Invoices to the dropzone for leasing the jump planes.",
     "paths": ["/goa/invoices"],
     "articles": [
        {"slug": "lease-invoices", "title": "Review, issue and get paid for lease invoices", "roles": "Admin", "body": [
            ("p", "The dropzone leases {name}'s jump planes. Its SkyForge adds up each period's lease charges from its flight logs "
                  "(per jumper slot, per load, per Hobbs hour, monthly amounts, extra charges) and sends them here as a Draft invoice. "
                  "It can do that by hand or automatically on the 1st for the month before."),
            ("list", ["Open the draft and check the lines and the period.",
                      "Issue invoice sets the issue and due dates. The due date defaults to the lease's payment terms.",
                      "Print / PDF gives a copy to send.",
                      "Record payment as money comes in. Part payments leave it Issued; the full amount marks it Paid.",
                      "Back to draft lets the dropzone resend the period (only before any payment). Void cancels an unpaid invoice."]),
            ("p", "The dropzone sees each invoice's status (draft, issued, paid) on its lease page in SkyForge."),
        ]},
     ]},
    {"key": "inbox", "title": "Website Inbox", "icon": "mail", "href": "/goa/inbox",
     "summary": "Messages sent from the public website.",
     "paths": ["/goa/inbox"],
     "articles": [
        {"slug": "inbox", "title": "Answer website messages", "roles": "Chief Pilot, Admin", "body": [
            ("p", "Messages from the website's Send a Message form land here. Answer them by email or phone, and move junk to Spam. "
                  "Spam keeps messages that the spam check caught; use Not spam to bring one back."),
        ]},
     ]},
    {"key": "qr", "title": "QR & Stock", "icon": "qr-code", "href": "/goa/qr",
     "summary": "Hardware, cases and supplies with QR labels and restock links.",
     "paths": ["/goa/qr"], "articles": QR_ARTICLES},
    {"key": "skyforge", "title": "SkyForge link", "icon": "share-2", "href": None,
     "summary": "What SkyForge shows and sends for jump planes.",
     "paths": [],
     "articles": [
        {"slug": "link", "title": "How the two systems work together", "body": [
            ("list", ["SkyForge shows each jump plane's basics (year, model, serial, hours) and a Grounded banner when it is grounded here.",
                      "Pilots in SkyForge can see and report squawks; they land in this Squawks list.",
                      "Hours from SkyForge flight logs are sent here.",
                      "Lease invoices to the dropzone are drafted from SkyForge's lease rates and flight logs (see Lease Invoices).",
                      "Logbook, AD, STC and maintenance pages in SkyForge send you here for these aircraft.",
                      "Aircraft that {name} doesn't own (for example a leased plane) stay fully in SkyForge."]),
        ]},
     ]},
]
