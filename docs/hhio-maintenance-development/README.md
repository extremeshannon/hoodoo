# HHIO Parachute Loft — Maintenance Development Center

Authenticated development/review section of Hoodoo Forge at `https://forge.hoodooak.com/forge/loft/mdc`.

- Content (master, structured JSON): `backend/app/loft/mdc/content/`
- Update procedure (for Claude and ChatGPT): `backend/app/loft/mdc/content/UPDATE_PROCEDURE.md` (also shown on the site under "How updates work")
- Code: `backend/app/loft/mdc/` (store, pages, validate), templates `backend/app/templates/forge/loft/mdc/`, assets `backend/app/static/forge/loft/mdc.css|mdc.js`
- Database: `mdc_reviews`, `mdc_approvals` (append-only; migration `b3d5f7a9c1e2`)

DEVELOPMENT DOCUMENTATION — NOT APPROVED FOR OPERATIONAL USE. No operational maintenance functionality is built or activated.
