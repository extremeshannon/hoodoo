# Manual acceptance checklist

Browser automation and device hardware were not used. After a future authorized deploy, a person should do these checks while signed in as staff, and again in a private window as a customer.

## Desktop

- Manufacturing redirects an anonymous visitor to login.
- Inventory value says Not configured when the ledger has no items, and the shop unit list is still there.
- Store says the public catalog is not activated. Activate does not succeed.
- Production shows no seeded work centers.
- Shipping says the Alaska rate is not configured until one is entered.
- Reports do not describe themselves as a general ledger.
- Shop floor accepts a typed code and shows the label, not a price.

## Mobile width

- The shop-floor code field and Look up button remain usable without horizontal scrolling.
- Navigation can be reached.

## Customer session

- Commerce, production, fulfillment, reports, and scan URLs return 404.
- Another customer's design or measurement is not visible.

## Not possible in this session

- Phone camera scan.
- Bluetooth scanner.
- USB wedge scanner on a shop computer.
- A Zebra or other thermal printer.
- A live Stripe payment.
- A purchased shipping label.
