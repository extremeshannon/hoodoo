# Browser test report

Playwright 1.49.1 with Chromium 131 ran headless on this server against `http://127.0.0.1:8016`. That process used the Phase 16 worktree and the disposable database on port 5437. It did not use production.

A disposable staff user signed in through the login form. Desktop was 1280×900. Mobile was 390×844.

Screenshots:

- `hoodoo-browser-shots/desktop-manufacturing.png`
- `hoodoo-browser-shots/desktop-after-nav.png`
- `hoodoo-browser-shots/desktop-product.png`
- `hoodoo-browser-shots/desktop-floor.png`
- `hoodoo-browser-shots/mobile-setup.png`

## What the browser did

- The manufacturing navigation rendered Dashboard through Settings, including Owner setup.
- Owner setup, Products, Inventory, Sales, Production, Shipping, Reports, Shop floor, Store, BOM, and Configurator opened and showed their own text.
- Owner setup showed both "Recorded" and "Not configured". On the disposable database, 14 of 17 sections had rows left by earlier tests. Those counts are not the production counts.
- A product page showed 24 metric buttons, including pattern pieces, materials, thread, cost, inventory, production orders, and the store listing.
- Typing `NOT-A-REAL-CODE` and pressing Enter on the shop floor returned "Code not found". No stock change was involved.
- Instructions opened and listed a disposable sewing instruction created by an earlier test.
- Designs is the only navigation button that stayed disabled. There is no separate designs screen.

## Console and network

The shared site header requested `/api/catalog` and received 401, and `/assets/products/tee-premium.jpg` returned 404. Those requests are not manufacturing module failures. No other console errors were recorded during the walk.

## Not tested in a browser

- The public storefront. It is off.
- Checkout with a card.
- Camera scanning.
- A physical barcode scanner or label printer.
- Production data. The pages above were the disposable database.
