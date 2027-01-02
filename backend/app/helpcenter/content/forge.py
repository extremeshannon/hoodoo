"""Help for the Forge side ({name}: manufacturing and the online store). One section per menu item."""
from app.helpcenter.content.goa import QR_ARTICLES

SECTIONS = [
    {"key": "start", "title": "Getting started", "icon": "circle-help", "href": "/forge", "open_label": "Dashboard",
     "summary": "What the Forge side does, finding your way, and the sales flow from quote to invoice.",
     "paths": [],
     "articles": [
        {"slug": "what", "title": "What the Forge side is for", "body": [
            ("p", "{name} runs manufacturing and the online store: customers, quotes, orders, production, materials, stock, "
                  "quality, files and invoices. The store and the customer pages read from here."),
            ("tip", "The Forge | Loft | GOA switch at the top of the menu changes sides. Each side has its own Help."),
        ]},
        {"slug": "find", "title": "Finding your way", "body": [
            ("list", ["The menu on the left matches the sections of this help. Sections with more pages open a sub-menu when you are in them.",
                      "The search box at the top (Ctrl + K) finds orders, products, materials and files.",
                      "The ? button at the top of every page opens the help for that page."]),
        ]},
        {"slug": "flow", "title": "The sales flow, start to finish", "body": [
            ("steps", ["The customer exists in Customers (add them first).",
                       "Financials > Quotes: build a quote, Mark Sent, then Customer Accepted.",
                       "Convert to Sales Order. The order carries the pricing, proofs and approvals.",
                       "Approvals: send artwork, 3D designs or measurements for the customer to approve.",
                       "Production: work orders, scheduling and the shop floor make the order.",
                       "Quality: inspect, record defects and rework.",
                       "Financials > Invoices: invoice the order, Approve & Email to Customer, and record the payment."]),
            ("p", "Store orders placed on the website skip the quote and arrive under Orders > Web Orders."),
        ]},
     ]},
    {"key": "dashboard", "title": "Dashboard", "icon": "house", "href": "/forge",
     "summary": "The production queue, what needs attention, quick actions and system status.",
     "paths": ["/forge"],
     "articles": [
        {"slug": "dash", "title": "Reading the dashboard", "body": [
            ("list", ["Production Queue (next 10): the work orders coming up.",
                      "Needs Your Attention: approvals, late work and stock that needs action.",
                      "Quick Actions: shortcuts to the common jobs.",
                      "Application Status, Workstations & Equipment, and Monitor (Live): is everything running."]),
        ]},
     ]},
    {"key": "orders", "title": "Orders", "icon": "shopping-cart", "href": "/forge/orders",
     "summary": "Shop orders from accepted quotes, and web orders from the store.",
     "paths": ["/forge/orders"],
     "articles": [
        {"slug": "shop", "title": "Shop orders", "body": [
            ("p", "Sales orders are created from an accepted quote or from the online store. New Order walks you to Start from a quote: "
                  "build the quote, send it for approval, then convert it, so pricing, proofs and approvals stay with the order."),
            ("p", "Open Order shows the lines and work orders. From the order you can Request Deposit and Invoice Remaining Items (both shown while something is left to invoice). Its invoices are linked on the order and in the Orders list; a draft shows Needs approval, and Review & Approve opens it. Set Fulfillment on the order to Pickup, Ship, Delivered or Dropped Off; it saves as soon as you pick."),
            ("p", "Order status is where the job is: Ordered, Waiting on Approval, Building, Ready, then Shipped, Picked Up, Delivered or Dropped Off. Payment is shown separately and comes from the invoice: Not Invoiced, Invoice Draft, Payment Due, Partly Paid, Overdue or Payment Received. An order can be Dropped Off and still be owed."),
            ("tip", "The customer must exist before a quote can be made for them."),
        ]},
        {"slug": "web", "title": "Web orders", "body": [
            ("p", "Orders placed on the store. Card payments show as Paid (TEST means card test mode, no real money). "
                  "Unpaid orders (shipping to be quoted, or a checkout that wasn't finished) need the total confirmed with the customer. "
                  "Set the status and Save; customers see the status in their account and get an email about it "
                  "(untick “Email the customer” to change a status quietly)."),
            ("p", "For a shipping order, type the carrier and tracking number before you set “Ready / shipped”: the shipped "
                  "email then has a link to follow the parcel. A pickup order gets a “ready for pickup” email instead."),
        ]},
        {"slug": "emails", "title": "Store emails (Orders > Store Emails)", "body": [
            ("p", "Every automatic email the store sends is listed here with what sends it and when: account welcome and "
                  "set-password emails, password reset and “password changed” notices, the order confirmation, one email per "
                  "web order status, cart reminders, message receipts and the shop alerts."),
            ("list", ["Tick or untick an email and Save email settings to turn it on or off. Security and sign-up emails "
                      "(lock icon) always send.",
                      "Preview shows the email with sample data, as an email and as plain text.",
                      "Send test sends that sample to the store mailbox only, never to a customer.",
                      "Cart reminders: set how many hours a cart sits untouched before the first and second reminder. "
                      "Check carts now runs the check straight away (it also runs every 10 minutes).",
                      "The send log shows every email: who it was for, where it went, and whether it was sent, "
                      "turned off or failed."]),
            ("tip", "TEST MODE sends every store email to the store mailbox with the real address in the subject. "
                    "An admin switches to LIVE (type LIVE) when the store opens."),
        ]},
     ]},
    {"key": "approvals", "title": "Approvals", "icon": "circle-check-big", "href": "/forge/approvals",
     "summary": "Customer sign-off on artwork, 3D designs, measurements and agreements.",
     "paths": ["/forge/approvals"],
     "articles": [
        {"slug": "send", "title": "Send something for approval", "body": [
            ("steps", ["Send Approval, pick the customer, the type (artwork, 3D design, measurements, agreement) and the due date.",
                       "The customer approves or asks for changes from their portal link.",
                       "Filter by status, type or customer to see what is waiting."]),
            ("tip", "Customers need sign-in turned on (Customers > the customer) to use the portal."),
        ]},
     ]},
    {"key": "products", "title": "Products", "icon": "box", "href": "/forge/products",
     "summary": "The product library, variants, 3D preview, routing and store listings.",
     "paths": ["/forge/products", "/forge/shop-guide"],
     "articles": [
        {"slug": "guide", "title": "Shop Guide", "body": [
            ("p", "The store starts with Aircraft, Tactical, Jumpsuits, Apparel and Snow Machines. Each has its own landing page. Then it asks one question at a time, such as Wing Covers, Cessna 150 / 152, Cessna 150L, then shows one page with the base price, colors, options and a 3D view. Products > Shop Guide sets those steps."),
            ("list", ["Customers see only paths that end at a product with a price that is turned on in the store, or a model marked as needing a pattern. Staff who are signed in see every path, with what it still needs.",
                      "The price, options and store switch stay on the product page. A model that costs more is a price change on its option choice.",
                      "“Answers this path already gives” fills in an option for the customer, such as MODEL=150L. The option and choice must exist on the product.",
                      "Pattern sets what a model without a finished pattern does: No pattern yet and Pattern in testing show a message and a contact button, with no price or cart. Add many at once puts in a whole list of models.",
                      "Color lists cost nothing extra. Mark a list as real once it matches the fabric on the shelf.",
                      "Undo last change puts back the one before. Removing a step never deletes a product."]),
        ]},
        {"slug": "lib", "title": "Product library", "body": [
            ("p", "Every product the shop makes, with its files, variants, sizing and routing (the steps to make it). Open Product shows its workspace."),
            ("p", "Products marked In Work are left out of the normal list. Show In Work brings them back, and a search says when it also matches hidden ones. "
                  "Change one product under Product list on its page. In Work does not change its orders, files or store listing."),
            ("list", ["Edit Product changes the name, category, status, description and notes.",
                      "Add Variant opens the variants and sizing page.",
                      "Preview Customer Store Product opens the product as a customer would see it in the online store, even if it isn't listed. "
                      "The yellow bar at the top is only for staff and says what is missing. Links and buttons are turned off, and nothing is published.",
                      "3D Preview and Preview Configuration (3D) show a variant on the configurator.",
                      "Edit Routing sets the production steps used by work orders.",
                      "Save store listing controls how it appears in the online store.",
                      "New Order starts an order for this product."]),
        ]},
     ]},
    {"key": "pricing", "title": "Pricing", "icon": "tag", "href": "/forge/pricing",
     "summary": "Guide prices for embroidery, screen printing and dye sublimation.",
     "paths": ["/forge/pricing"],
     "articles": [
        {"slug": "deco", "title": "Decoration pricing", "body": [
            ("p", "These guide prices show on the store's manufacturing pricing page and in the quote estimators, read-only for customers. "
                  "Change them and Save pricing; the store shows them right away. View in store opens the public page. The disclaimer text is shown with the prices."),
        ]},
     ]},
    {"key": "design", "title": "Design", "icon": "pencil-ruler", "href": "/forge/documents/design-library",
     "summary": "The design library of artwork and product designs.",
     "paths": ["/forge/documents/design-library"],
     "articles": [
        {"slug": "design", "title": "Design library", "body": [
            ("p", "Artwork and design files grouped by product and customer, with quick filters. Files live in the shop's Dropbox; Browse Products jumps to the product they belong to."),
        ]},
     ]},
    {"key": "materials", "title": "Materials", "icon": "layers", "href": "/forge/materials",
     "summary": "Fabrics, thread and colours, and where they are used.",
     "paths": ["/forge/materials"],
     "articles": [
        {"slug": "mat", "title": "Materials, thread & colours", "body": [
            ("p", "The materials library lists each material with its description, colours and which products use it. Add Material adds one. "
                  "Stock levels and rolls are under Inventory."),
        ]},
     ]},
    {"key": "inventory", "title": "Inventory", "icon": "archive", "href": "/forge/inventory",
     "summary": "Stock items, material rolls and lots, movements and adjustments.",
     "paths": ["/forge/inventory"],
     "articles": [
        {"slug": "inv", "title": "Inventory pages", "body": [
            ("terms", [("Inventory Dashboard", "What is in stock, low or reserved. Add Item adds a stock item."),
                       ("Material Rolls / Lots", "Each roll or lot with colour and remaining length. Receive Material adds new stock."),
                       ("Stock Movements", "Every change in stock and why."),
                       ("Adjustments", "New Adjustment fixes a count after a stock-take, with a reason.")]),
            ("tip", "Small parts and supplies with QR labels are in QR & Stock."),
        ]},
     ]},
    {"key": "purchasing", "title": "Purchasing", "icon": "shopping-cart", "href": "/forge/purchasing",
     "summary": "Vendors, purchase orders, vendor invoices and paying them.",
     "paths": ["/forge/purchasing"],
     "articles": [
        {"slug": "po", "title": "Ordering from a vendor", "body": [
            ("steps", ["Add the vendor in Vendors, with the email address orders go to and your usual terms with them.",
                       "New Purchase Order: pick the vendor, then Add Item. An item can be a stock item or anything you type in.",
                       "Open the PDF to check what the vendor will get.",
                       "Approve & Email to Vendor sends the PDF and marks it Ordered. Mark Ordered without email is for orders placed by phone or on a website.",
                       "When it arrives, type what came in under Receive What Arrived. Stock items are added to inventory."]),
            ("p", "An ordered purchase order can't be edited. Cancel it if it was wrong, or Close it when nothing more is coming."),
        ]},
        {"slug": "bills", "title": "Vendor invoices and paying them", "body": [
            ("steps", ["When the vendor's invoice comes in, open the purchase order and use Enter Vendor Invoice. With no purchase order (a subscription, for example), use Vendor Invoices instead.",
                       "Type the invoice number, date and amount from their invoice, pick what it was for, and attach the PDF or a photo.",
                       "When you have paid it, Mark as Paid: how, when, how much, and the check number, card type and last 4, or confirmation number."]),
            ("p", "Part payments are fine. The same invoice number can't be entered twice for one vendor. An invoice past its due date shows as Overdue."),
            ("p", "Marking paid only records the payment. It doesn't charge a card or move money. Never type a full card number."),
            ("p", "An invoice counts as a cost in Financials from the date on it. Spending shows totals by vendor and by what it was for."),
            ("p", "A loan payment (an SBA loan, for example) goes in the same way with Loan Payments picked as what it was for. It counts as money paid out but not as a cost, because paying back a loan is not an expense. The interest part is: ask your accountant how to split it, or enter the interest as its own invoice under Other."),
            ("p", "Division says whether the purchase was for Hoodoo or the Parachute Loft. Set it on the draft purchase order (its invoices follow) or on the vendor invoice before it is paid."),
        ]},
     ]},
    {"key": "production", "title": "Production", "icon": "factory", "href": "/forge/production",
     "summary": "Production board, work orders, scheduling, shop floor and finished goods.",
     "paths": ["/forge/production"],
     "articles": [
        {"slug": "board", "title": "Running production", "body": [
            ("terms", [("Production Board", "Every work order by stage."),
                       ("Work Orders", "One job: what to make, the routing steps, materials and its inspection."),
                       ("Scheduling", "Create Work Order and plan the dates and machines."),
                       ("Shop Floor", "The operation steps for the people doing the work."),
                       ("Finished Goods", "What is made, by size and colour, ready to ship."),
                       ("Production History", "Completed work.")]),
            ("tip", "From a work order, Inspection opens its quality inspection."),
        ]},
     ]},
    {"key": "embroidery", "title": "Embroidery", "icon": "spool", "href": "/forge/embroidery",
     "summary": "Thread colors on the ZSK and on the shelf, with cone counts.",
     "paths": ["/forge/embroidery"],
     "articles": [
        {"slug": "thread", "title": "Thread colors and the needle map", "body": [
            ("terms", [("On the ZSK now", "The color and cones on each of the 12 needles. Change puts another color on: its cones come off "
                                          "the shelf (open first, then sealed), and the old color goes back to the shelf as open."),
                       ("On the shelf", "Cones not in the machine, sealed and open. Type a new count and Save."),
                       ("On the machine, none on the shelf", "Colors with no spare when they run out.")]),
            ("p", "Add colors takes Madeira Poly Neon No. 40 numbers, one per line. Each is saved as 4 open cones unless you say otherwise: "
                  "1801 sealed, 1801 x2, or 1801 3 sealed 1 open. The color name and swatch fill in from the Madeira chart."),
            ("tip", "The total for each color is the same one shown in Inventory, so the two always match."),
        ]},
     ]},
    {"key": "quality", "title": "Quality", "icon": "shield-check", "href": "/forge/quality",
     "summary": "Inspections, defects, rework and rejections.",
     "paths": ["/forge/quality"],
     "articles": [
        {"slug": "qc", "title": "Quality control", "body": [
            ("p", "The QC Dashboard shows inspections waiting and recent results. Each inspection belongs to a work order (Open Work Order goes back to it). "
                  "Defects & Rework records what was wrong, what was redone and what was rejected."),
        ]},
     ]},
    {"key": "customers", "title": "Customers", "icon": "users", "href": "/forge/customers",
     "summary": "Customer directory, web inquiries, branding and the customer portal.",
     "paths": ["/forge/customers"],
     "articles": [
        {"slug": "dir", "title": "Customer directory and workspace", "body": [
            ("p", "Each customer has a workspace with their orders, quotes, contacts, addresses, notes, branding and artwork, and communications."),
            ("p", "This is one list shared with the HHIO parachute loft. Name, email, phone, address and Active are the same on both sides; payment terms, type and notes here belong to Hoodoo. "
                  "The workspace also shows their rigs, loft jobs and invoices from both. Use Show to see only Hoodoo buyers or only people with rigs."),
            ("p", "Special Prices on the workspace holds the prices you give that customer. When you add a quote line whose description has the item's words "
                  "(or picks its product), the price fills in, and you can still type a different one. It carries to the order and invoice. "
                  "Existing quotes don't change, and the online store doesn't use these prices."),
        ]},
        {"slug": "portal", "title": "Customer sign-in (portal)", "body": [
            ("p", "Turn on sign-in uses the email in Customer Details. It creates their store login (or links an existing one) and sends a welcome email with a set-password link (while store emails are in test mode, or if the email fails, the link shows on screen to pass on). "
                  "One login works on hoodooak.com and heres-hopin-it-opens.com, and shows their orders, rigs, loft jobs and invoices. Turn off sign-in stops that on both without deleting their account."),
            ("warn", "Customer account pages can be off for the whole shop. An admin turns them on with Turn on customer pages."),
        ]},
        {"slug": "inq", "title": "Web inquiries", "body": [
            ("p", "Contact messages, quote requests and project submissions from the store. Reply by email or phone, then set the status "
                  "(new, reviewing, replied, closed) and add a staff note. Spam is hidden from All; pick Spam to see it."),
        ]},
     ]},
    {"key": "equipment", "title": "Equipment", "icon": "cog", "href": "/forge/equipment",
     "summary": "Machines, preventive maintenance, service history and manuals.",
     "paths": ["/forge/equipment"],
     "articles": [
        {"slug": "eq", "title": "Machines and maintenance", "body": [
            ("list", ["Equipment Dashboard: every machine and its status. Add Equipment adds one.",
                      "A machine's workspace: details, manuals, and its maintenance history.",
                      "Preventive Maintenance: what is due. Log Service records the work done."]),
            ("tip", "Each machine also has a QR label in QR & Stock so anyone can scan it for the manual and supplies."),
        ]},
     ]},
    {"key": "qr", "title": "QR & Stock", "icon": "qr-code", "href": "/forge/qr",
     "summary": "Machines, boxes and parts with QR labels and restock links.",
     "paths": ["/forge/qr"], "articles": QR_ARTICLES},
    {"key": "documents", "title": "Documents", "icon": "file-text", "href": "/forge/documents",
     "summary": "Files in Dropbox, templates, SOPs and revisions.",
     "paths": ["/forge/documents"],
     "articles": [
        {"slug": "docs", "title": "Documents and files", "body": [
            ("terms", [("File Explorer", "The shop's Dropbox folders. Upload adds a file; new files without a home go to Incoming Files."),
                       ("Templates", "Manufacturing templates to start from."),
                       ("SOPs", "Standard operating procedures by category."),
                       ("Preview & Revisions", "See a file and every earlier version of it.")]),
            ("tip", "When a file changes in Dropbox, a new revision is made and the old one is kept."),
        ]},
     ]},
    {"key": "financials", "title": "Financials", "icon": "dollar-sign", "href": "/forge/financials",
     "summary": "Sales, costs, quotes, invoices, emailing invoices and recording payments.",
     "paths": ["/forge/financials"],
     "articles": [
        {"slug": "dashboard", "title": "How the Financial Dashboard counts", "body": [
            ("p", "Sales count on the day a customer invoice is issued. Costs count on the date on a vendor's invoice. Profit is sales less costs, whether or not either has been paid yet."),
            ("p", "Net Cash counts money that moved: payments received less payments to vendors. Drafts and voided records are left out."),
            ("p", "Hoodoo and the Parachute Loft are divisions of one company, so the totals cover both. Use the HHIO (all), Hoodoo and Parachute Loft buttons at the top of the dashboard, Invoicing, Payments & Credits, Vendor Invoices and Financial Reports to see one division. By Division compares them. Get Out Aviation is a separate company and isn't included."),
            ("p", "Invoice numbers stay separate: HO for Hoodoo, HHIO for the loft. Opening a loft invoice takes you to the Loft side."),
            ("p", "A hoodooak.com store order counts as a Hoodoo sale on the day the customer pays online with a real card. It shows with its HAK order number. Test payments, unpaid orders and cancelled orders don't count. If someone pays for a store order another way, make a Forge invoice for it."),
        ]},
        {"slug": "quotes", "title": "Quotes & estimates", "body": [
            ("steps", ["Make the quote for the customer and add the lines.",
                       "Mark Sent when it goes to the customer.",
                       "Customer Accepted or Customer Declined when they answer.",
                       "Convert to Sales Order once accepted."]),
            ("warn", "Set the quote's tax rule (for example AK - no sales tax). An invoice can't be issued without one."),
        ]},
        {"slug": "invoices", "title": "Invoices", "body": [
            ("p", "An invoice starts as a draft from the sales order. Invoice numbers run HO-100001 and up."),
            ("p", "Terms (Due on Receipt, Net 30 and so on) start from the customer's usual terms in Customer Details. Change them on the invoice while it is a draft. The due date counts from the day you issue it."),
            ("terms", [("Approve & Email to Customer", "Issues the draft and emails the PDF to the customer."),
                       ("Issue without email", "Issues it without sending, for example when you hand it over in person."),
                       ("Email Again", "Re-sends an issued invoice."),
                       ("PDF", "Download the invoice."),
                       ("Void", "Cancels an invoice that was wrong.")]),
        ]},
        {"slug": "payments", "title": "Payments", "body": [
            ("p", "Record a Payment on the issued invoice: method, date, amount and the details that go with it (check number and bank, card type and last 4, or a reference). Part payments are fine. The invoice turns Paid when the balance is zero, and Overdue when it is past its due date. Nothing here charges a card; never type a full card number."),
            ("p", "Void a payment entered wrong, or a check that bounced, in Payments & Credits. It stays listed as Void and the invoice is owed again."),
            ("p", "Accountant Export in Payments & Credits downloads invoices, invoice lines, payments, open balances, vendor invoices, payments to vendors, what you owe vendors, and a summary for the dates you pick. The files open in Excel. Hoodoo and the Parachute Loft are in the same files with a Division column, or pick one division. QuickBooks Online downloads customers, invoices and vendor bills ready for its Import data page, plus lists of payments to enter."),
        ]},
     ]},
    {"key": "reports", "title": "Reports", "icon": "chart-no-axes-column-increasing", "href": "/forge/reports",
     "summary": "Analytics, financial, inventory and production reports.",
     "paths": ["/forge/reports"],
     "articles": [
        {"slug": "rpt", "title": "Reports", "body": [
            ("p", "The Analytics Dashboard gives the overview. Report Library lists ready-made reports (Open or Run). Financial, Inventory & Purchasing and "
                  "Production Performance each have their own page. Report Builder makes your own."),
        ]},
     ]},
    {"key": "monitor", "title": "Monitor & Command", "icon": "activity", "href": "/forge/monitor",
     "summary": "System health, workstations, automation jobs and the Command Center.",
     "paths": ["/forge/monitor", "/forge/command"],
     "articles": [
        {"slug": "mon", "title": "Monitor", "body": [
            ("p", "Shows whether the shop's computers, applications and automation are running: workstations, application status, AI agents, "
                  "automation jobs, activity logs, and system health and alerts."),
        ]},
        {"slug": "cmd", "title": "Command Center", "roles": "Admin", "body": [
            ("p", "Where development and automation work is dispatched and checked. Most staff never need it."),
        ]},
     ]},
    {"key": "settings", "title": "Settings", "icon": "settings", "href": "/forge/settings",
     "summary": "Store settings such as maintenance mode.",
     "paths": ["/forge/settings"],
     "articles": [
        {"slug": "store", "title": "Store settings", "body": [
            ("p", "{name} controls the online store. Maintenance mode keeps the store closed to the public while it is being set up. "
                  "Change the setting and Save storefront setting."),
        ]},
     ]},
    {"key": "devcenter", "title": "Dev Center", "icon": "list-checks", "href": "/forge/dev-center",
     "summary": "Admins: track changes and approve new work.",
     "paths": ["/forge/dev-center"],
     "articles": [
        {"slug": "dc", "title": "Using Dev Center", "roles": "Admin", "body": [
            ("p", "Every change to this side has an item (FRG-number) with what was done and its status. Approve moves an idea to Ready to build; "
                  "Request changes sends it back with your note."),
        ]},
     ]},
]
