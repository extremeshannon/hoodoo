# Hoodoo Forge UI Mockup North (reference build)

Dropbox source (owner): `/Hoodoo Forge/Dashboard/Hoodoo_Forge_UI_Mockup_North/`

This folder holds the **Cursor handoff** for the standalone FastAPI + Jinja2 reference app that implements Packages **001–005** and **007–011** at **1672×941** (see `CURSOR_HANDOFF.md`). Package **006** is not in the archive.

## Relation to `forge.hoodooak.com`

The production Forge UI lives under `backend/app/templates/forge/` and is registered in `docs/hoodoo-forge/cursor/INTERFACE_IMPLEMENTATION.md`. That register tracks gap vs approved PNGs; this North build is the **pixel spec and shared shell** (`base.html`, `forge.css`, `forge.js`, sprite, macros) to merge into Forge routes incrementally—not a second production site.

## Local run (from Dropbox copy)

```bash
cd Hoodoo_Forge_UI_Mockup_North   # after syncing from Dropbox
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload
# http://127.0.0.1:8000
```

Visual regression: `python tools/shoot.py` with the server running (compare to `reference/`).