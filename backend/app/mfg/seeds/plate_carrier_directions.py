"""Load the Custom Plate Carrier project (RND-PLATE-CARRIER): product, draft build directions, Dev Center item.

  python -m app.mfg.seeds.plate_carrier_directions             load it
  python -m app.mfg.seeds.plate_carrier_directions --dry-run   do the product and directions, then roll back
  python -m app.mfg.seeds.plate_carrier_directions --undo      take it back out (add --dry-run to try that first)

Content comes only from PLATE_CARRIER_HANDOFF.md (2027-01-01) and the CLO3D import check of 2027-01-02. Nothing has
been sewn or tested. The code is temporary on purpose: no permanent HF- number is allocated.

Safe to re-run: a product, variant, instruction or Dev Center item that already exists is left alone. No price,
store listing or customer link is created, and every variant is inactive.

HF-PRO-VST-002 "Plate Carrier" is an older, separate product and is never touched here. If Shannon wants one product
instead of two, run --undo and load the constants below into that one. --undo deletes only what this script made. It
stops with an error, changing nothing, if files, orders, quotes, work orders or stock have been attached since. The
Dev Center item is marked Removed, which keeps its history.
"""

from __future__ import annotations

import sys

from sqlalchemy import delete, select, text
from sqlalchemy.orm import Session

from app.database import SessionLocal
import app.models  # noqa: F401  (register every table)
from app.devcenter import store as dev
from app.mfg.equipment_models import (
    MfgInstruction,
    MfgInstructionCutItem,
    MfgInstructionRevision,
    MfgInstructionStep,
)
from app.mfg.models import (
    MfgProduct,
    MfgProductAudit,
    MfgProductCategory,
    MfgProductOption,
    MfgProductOptionValue,
    MfgProductRequirement,
    MfgProductRevision,
    MfgProductVariant,
    MfgVariantOptionValue,
)
from app.mfg.products import create_product

CODE = "RND-PLATE-CARRIER"
DEV_SLUG = "plate-carrier-project"
SOURCE = "Plate carrier handoff 2027-01-01 and CLO3D import check 2027-01-02"
MAKER = "https://claude.ai/artifact/MmHDFwCKjfAjx829KaW2oK"
AGREEMENT = "https://claude.ai/artifact/YQSEsLP7Cwj85mcD7Cm69M"
RECORDS = "https://claude.ai/artifact/6wr1d5sgB5UYoXeMY9HY6C"
OLD_PRODUCT = "https://forge.hoodooak.com/forge/products/f3b4b482-929d-416f-9275-70567c140dce"
HANDOFF_FOLDER = r"Dropbox\Hoodoo Forge\Plate Carriers\Handoff"
CLO_FILE = r"C:\AI\Hoodoo-CLO3D\output\plate-carrier\RND-PLATE-CARRIER_STARTER-SAMPLE_IMPORT-CHECK.zprj"

DESCRIPTION = (
    "A made-to-measure, over-the-uniform carrier for Alaska state and local police officers. Officers bring their own "
    "armor; Shannon makes only the carrier. On hold: the pattern is drafted, and nothing has been sewn or tested. "
    "The carrier is not armor. Never call it bulletproof or NIJ certified."
)

SPECIFICATIONS = {
    "Product kind": "Plate carrier, over the uniform",
    "Design": {
        "How it is used": "Every day: soft panels front and back with a trauma plate. For a rifle threat: hard plates go in outer pockets, front and back",
        "Shells": "500D Cordura outside, spacer mesh against the body. Bottom stays open to load the soft panel and closes with hook and loop",
        "Hard plate pockets": "Boxed pocket on the front and back shells. Loads from the bottom; a flap wraps under the plate and closes on the pocket face, which carries an ID loop panel and MOLLE webbing",
        "Trauma pocket": "Inside the front shell, open at the top, over the center of the chest. Not for side plates",
        "Shoulder straps and side bands": "Sewn to the back, adjusted with hook and loop on the front",
        "Drag handle": "Two layers of webbing on the back, box-X stitching and bar tacks, through the shell and a webbing backing",
        "Label inside each pocket": "Which armor fits and which side faces the body",
        "Not drawn as pattern pieces": "Hook and loop, buckles, elastic, binding, strap pads and ID patches. Closures are not chosen yet",
    },
    "Materials priced so far (checked January 1, 2027)": {
        "500D Cordura, DTL-32439A Type 3 Class 3, 60 in wide, ranger green": "2 yd at $21.95/yd, Sailrite",
        "1 in MIL-W-17337 nylon webbing": "10 yd at $1.50/yd, MilSpec Monkey",
        "V-69 bonded nylon thread, size 16 or 18 needle": "4 oz, $13.95, Sailrite",
        "2 in hook and loop": "6 ft at $3.50/ft, MilSpec Monkey (may or may not include both sides)",
        "Total": "About $94 before shipping and armor. Quantities are estimates",
        "Not priced": "Mesh, elastic, buckles and binding",
    },
    "How sizes are worked out": {
        "Shell": "Soft panel outline plus 0.25 in plus half the panel thickness, all around. Then 1/2 in seam allowance and a 1 1/4 in bottom hem",
        "With the officer's panels": "The panels set the shell shape. Body measurements set strap and band lengths and drive the fit warnings",
        "With no panels yet": "The page can estimate. Front and back widths add up to the body measurement plus 4 in (2 in overlap per side) plus 2 x pi x panel thickness. Front height is the smaller of standing minus 2.5 or sitting minus 0.5. Back height is back length minus 3",
        "Plate pocket": "Plate width and height plus 0.25 in. Side strip depth is plate thickness plus 0.25 in",
        "Trauma pocket": "Insert width and height, each plus its thickness plus 0.375 in",
        "MOLLE": "1 in webbing rows with 1 in gaps, stitched every 1.5 in",
    },
    "Starter sample pieces: made-up sizes, not for an officer (inches, cut size includes allowance)": {
        "Front shell": "Cut 1, Cordura: 25 15/16 x 20 1/2, finished 24 13/16 x 18 3/4",
        "Front body side": "Cut 1, mesh: 25 15/16 x 20 1/2, finished 24 13/16 x 18 3/4",
        "Back shell": "Cut 1, Cordura: 25 15/16 x 19 1/2, finished 24 13/16 x 17 3/4",
        "Back body side": "Cut 1, mesh: 25 15/16 x 19 1/2, finished 24 13/16 x 17 3/4",
        "Plate pocket face": "Cut 2, Cordura: 11 1/4 x 13 3/4, finished 10 1/4 x 12 1/4",
        "Plate pocket side strip": "Cut 2, Cordura: 33 9/16 x 2 1/4, finished 31 9/16 x 1 1/4",
        "Plate pocket bottom flap": "Cut 2, Cordura: 11 1/4 x 6 3/4, finished 10 1/4 x 5 1/4",
        "Trauma plate pocket": "Cut 1, Cordura: 6 5/8 x 10 1/8, finished 5 5/8 x 8 5/8",
        "Shoulder strap": "Cut 4, Cordura: 11 7/8 x 4, finished 10 7/8 x 3",
        "Side band": "Cut 4, Cordura: 7 11/16 x 7, finished 6 11/16 x 6",
        "MOLLE webbing": "Cut 4, 1 in webbing: 11 1/4 x 1, finished same",
        "Drag handle": "Cut 2, 1 in webbing: 16 x 1, finished same",
    },
}

QUESTIONS = [
    "One product or two? Forge already has HF-PRO-VST-002 \"Plate Carrier\". Keep this one separate, or combine them?",
    "Laser: bed size, type and wattage?",
    "Is a specific officer or department asking for the first one, and what armor do they have?",
    "What color, ID and equipment rules does the department have?",
    "Closures: hook and loop only, or buckles too?",
    "Will any officers have shaped panels, or different plates front and back?",
    "Attorney and insurer: who is responsible if the carrier itself fails?",
]
QUESTION_LINES = "\n".join(f"- {q}" for q in QUESTIONS)

NOTES = f"""LINKS
- Pattern maker (online copy): {MAKER}
- Agreement and fitting form (draft, do not sign): {AGREEMENT}
- Website records handoff: {RECORDS}
- Older product, HF-PRO-VST-002 "Plate Carrier": {OLD_PRODUCT} It holds two older CLO3D projects. Nobody has compared them with this design.
- Handoff files: {HANDOFF_FOLDER}

PRIVACY
- Do not put any officer's measurements or armor details in this product. They are confidential.
- Use a job number, never an officer's name, in pattern files.

DONE
- Adjustable pattern maker and a starter sample (made-up sizes).
- Software checks of piece outlines and seam allowances across about 1,300 random body sizes.
- CLO3D import check, January 2, 2027, CLO3D 2026.2.234 on HOODOO-BASE: the starter sample came in at the right size, with all 12 pieces matching the cut sizes. Settings are in Build Directions, Measure and make the pattern.
- CLO3D file on HOODOO-BASE: {CLO_FILE}

NEXT
1. Trace and measure the real armor.
2. Sew the pockets in scrap and test them.
3. Sew the starter sample, as a shop sample only.

OPEN QUESTIONS
{QUESTION_LINES}

WHAT THE PATTERN CANNOT DO YET
- Soft panels shaped for the bust. They need their own traced pattern.
- Different hard plates front and back.
- A carrier with no soft panels, or with no hard plate pockets.
- Side plates.
- Update inside CLO3D. Each officer is a new DXF; CLO3D does not change a pattern that was already imported.

STILL GUESSED
- Hard plate corner cuts; makers do not publish them.
- Arm and neck curves of the soft panels.
- Pocket ease, strap grip and band grip lengths.

NOT TESTED
- LightBurn import, sewing, fit, strength, and whether the flap holds a heavy plate.
- Whether a trauma plate may stay in with a hard plate. Ask the armor maker.

SELLING
- New York and Connecticut restrict body armor sales, so check state rules before shipping. Alaska's rules are not confirmed."""

WARNINGS = """DRAFT: NOT SEWN OR TESTED.

WARNINGS
- The carrier is not armor. Never call it bulletproof or NIJ certified.
- Never trim, fold, open or resew an armor panel.
- First carriers are for FIT CHECKS ONLY, not duty, until all four clear it: the armor maker, a lab pull test, drop and jump tests, and the officer's department in writing.
- Measure the real armor before cutting final fabric.
- Laser only polyurethane-coated nylon, never vinyl or PVC.
- Nobody signs the draft agreement until an Alaska attorney approves it.
- Use a job number, never an officer's name, in pattern files. Do not put any officer's measurements or armor details in this product."""

# Steps: (section, group heading, depth, text, pending)
OFFICER = "Measure the officer"
SOFT = "Measure the soft panels"
PLATES = "Measure the plates"
PAGE = "Use the pattern maker"
CLO = "Import into CLO3D"
LASER = "LightBurn and laser"
PAPER = "Paper pattern"

PATTERN_STEPS = [
    (OFFICER, None, 0, "Measure in uniform and duty belt, tape snug but not tight. All measurements are in inches.", False),
    (OFFICER, None, 0, "Keep the officer's numbers out of Forge. Record them on the fitting form under a job number.", False),
    (OFFICER, None, 0, "Chest (chest): around the fullest part.", False),
    (OFFICER, None, 0, "Waist (waist): around where the carrier's bottom will sit.", False),
    (OFFICER, None, 0, "Front length, standing (stand): notch at the base of the throat to the top of the belt.", False),
    (OFFICER, None, 0, "Front length, sitting (sit): same points, seated.", False),
    (OFFICER, None, 0, "Back length (back): bottom of the collar to the top of the belt.", False),
    (OFFICER, None, 0, "Notch to underarm (under): straight down from notch height to just under the armpit.", False),
    (OFFICER, None, 0, "Across the chest (across): armpit crease to armpit crease.", False),
    (OFFICER, None, 0, "Over the shoulder (over): notch height in front, over mid-shoulder, to collar height in back.", False),
    (SOFT, None, 0, "Lay each panel flat. Measure front and back separately. Codes start with f for front or b for back.", False),
    (SOFT, None, 0, "A. Width at underarm (wu).", False),
    (SOFT, None, 0, "B. Width at bottom (wb).", False),
    (SOFT, None, 0, "C. Height at middle (hc).", False),
    (SOFT, None, 0, "D. Height at shoulder (ho).", False),
    (SOFT, None, 0, "E. Height at underarm (hu).", False),
    (SOFT, None, 0, "F. Width across the top (sw).", False),
    (SOFT, None, 0, "G. Shoulder width (st).", False),
    (SOFT, None, 0, "Panel thickness (pt): measure one panel. One number covers both sides.", False),
    (SOFT, None, 0, "Flat panels only. Shaped panels need their own traced pattern.", False),
    (PLATES, None, 0, "Hard plate: width, height, thickness, and corner cut across and down. Use 0 for a rectangle. One size is used front and back.", False),
    (PLATES, None, 0, "Always measure the real plate. One maker lists a tolerance of plus or minus 0.375 in, and one plate sold as 10 x 12 measures 9.5 x 11.5.", False),
    (PLATES, None, 0, "Measure the corner cuts on the real plate. The built-in ones are guesses.", False),
    (PLATES, None, 0, "Trauma plate, optional: width, height and thickness.", False),
    (PLATES, None, 0, 'If a hard plate is marked "in conjunction", it is only rated with the exact soft panel named on its label.', False),
    (PAGE, None, 0, f"Open Carrier_pattern_maker.html in a browser on a computer, or the online copy: {MAKER}", False),
    (PAGE, None, 0, "Name the files with a job number.", False),
    (PAGE, None, 0, "Type in the measurements and the laser bed size. The 36 x 24 in bed on the page is a stand-in.", False),
    (PAGE, None, 0, "Laser bed size, type and wattage: waiting on Shannon.", True),
    (PAGE, None, 0, "Read and fix the warnings.", False),
    (PAGE, None, 0, 'Tick "I measured the officer\'s real panels and plates" only when that is true. Until then the files are marked NOT_MEASURED.', False),
    (PAGE, None, 0, "Press Download. The zip has the CLO3D DXF, LightBurn SVGs, a tiled paper PDF, a cut list, a readme and measurements.json, which the page can reopen.", False),
    (CLO, None, 0, "Save any other work first. Each officer is a new DXF; CLO3D does not update a pattern that was already imported.", False),
    (CLO, "Settings that worked January 2, 2027 (CLO3D 2026.2.234, set through CLO's import API, not the import window)", 0, "Scale 1.0 in mm, auto scale OFF.", False),
    (CLO, "Settings that worked January 2, 2027 (CLO3D 2026.2.234, set through CLO's import API, not the import window)", 0, "Convert to seam allowance ON.", False),
    (CLO, "Settings that worked January 2, 2027 (CLO3D 2026.2.234, set through CLO's import API, not the import window)", 0, "Include notches ON. Trace internal lines ON.", False),
    (CLO, "Settings that worked January 2, 2027 (CLO3D 2026.2.234, set through CLO's import API, not the import window)", 0, "Swap cut and sew lines OFF.", False),
    (CLO, "Check the size", 0, "Starter sample front shell: cut line 658.80 x 520.70 mm (25 15/16 x 20 1/2 in), stitch line 630.69 mm wide (24 13/16 in). It measured this on import.", False),
    (CLO, "Check the size", 0, "If the size is wrong by 25.4 times, the scale setting is wrong, not the pattern.", False),
    (CLO, "Check the size", 0, "Expect 12 pieces, with notches and the placement lines for pockets, straps, bands and MOLLE.", False),
    (CLO, "Make the copies by hand: each piece arrives once", 0, "Plate pocket face, side strip and flap: 2 of each.", False),
    (CLO, "Make the copies by hand: each piece arrives once", 0, "Shoulder strap and side band: 4 of each.", False),
    (CLO, "Make the copies by hand: each piece arrives once", 0, "MOLLE webbing: 4. Drag handle: 2.", False),
    (CLO, "Know before sewing in CLO3D", 0, "Arm and neck curves arrive as many short straight segments (101 lines per shell), not smooth curves. Fine for cutting, awkward for sewing in CLO3D.", False),
    (LASER, None, 0, "LightBurn import has not been tested yet.", False),
    (LASER, None, 0, "Run SCALE_CHECK_4in_square.svg first and measure it. It must be 4 in.", False),
    (LASER, None, 0, "Red lines cut, blue lines mark.", False),
    (LASER, None, 0, "Laser only the polyurethane-coated nylon, never vinyl or PVC. Test the mesh in scrap with the exhaust on.", False),
    (LASER, None, 0, "Trauma pocket placement is left off the laser files because it goes on the inside. It is in the CLO3D file and the paper pattern.", False),
    (PAPER, None, 0, "Print PAPER_PATTERN.pdf at 100%, and measure the 4 in square on page 1.", False),
    (PAPER, None, 0, "Lay the real panel on the paper pattern before cutting. The arm and neck curves are guesses.", False),
]

C, M, W = "1. Cordura, 500D", "2. Spacer mesh", "3. Webbing, 1 in"
MAT = "4. Materials (estimates, about $94)"
# (category, quantity, size, description, note, pending)
SAMPLE_CUT = [
    (C, "1", "25 15/16 x 20 1/2 in", "Front shell", "Finished 24 13/16 x 18 3/4.", False),
    (C, "1", "25 15/16 x 19 1/2 in", "Back shell", "Finished 24 13/16 x 17 3/4.", False),
    (C, "2", "11 1/4 x 13 3/4 in", "Plate pocket face", "Finished 10 1/4 x 12 1/4.", False),
    (C, "2", "33 9/16 x 2 1/4 in", "Plate pocket side strip", "Finished 31 9/16 x 1 1/4.", False),
    (C, "2", "11 1/4 x 6 3/4 in", "Plate pocket bottom flap", "Finished 10 1/4 x 5 1/4.", False),
    (C, "1", "6 5/8 x 10 1/8 in", "Trauma plate pocket", "Finished 5 5/8 x 8 5/8.", False),
    (C, "4", "11 7/8 x 4 in", "Shoulder strap", "Two layers each, so 4 pieces make 2. Finished 10 7/8 x 3.", False),
    (C, "4", "7 11/16 x 7 in", "Side band", "Two layers each, so 4 pieces make 2. Finished 6 11/16 x 6.", False),
    (M, "1", "25 15/16 x 20 1/2 in", "Front body side", "Finished 24 13/16 x 18 3/4.", False),
    (M, "1", "25 15/16 x 19 1/2 in", "Back body side", "Finished 24 13/16 x 17 3/4.", False),
    (W, "4", "11 1/4 x 1 in", "MOLLE webbing", None, False),
    (W, "2", "16 x 1 in", "Drag handle", "Two layers.", False),
    (MAT, "2 yd", "60 in wide", "500D Cordura, DTL-32439A Type 3 Class 3, ranger green", "$21.95/yd, Sailrite.", False),
    (MAT, "10 yd", "1 in", "MIL-W-17337 nylon webbing", "$1.50/yd, MilSpec Monkey.", False),
    (MAT, "4 oz", "V-69", "Bonded nylon thread, size 16 or 18 needle", "$13.95, Sailrite.", False),
    (MAT, "6 ft", "2 in", "Hook and loop", "$3.50/ft, MilSpec Monkey. May or may not include both sides.", False),
    (MAT, None, None, "Mesh, elastic, buckles and binding", "Not priced. Closures are not chosen yet.", True),
]

BEFORE = "Before cutting"
SEW = "Sewing order"
# The page numbers the steps itself (depth 0 = 1, 2, 3; depth 1 = a, b), so the text carries no numbers.
SAMPLE_STEPS = [
    (BEFORE, None, 0, "Shop sample only. The sizes are made up. Never give it to an officer.", False),
    (BEFORE, None, 0, "Cut sizes include a 1/2 in seam allowance. Shell bottom hem 1 1/4 in. Plate pocket, flap and trauma pocket open-edge hem 1 in.", False),
    (BEFORE, None, 0, "Hook and loop, buckles, elastic, binding, strap pads and ID patches are not drawn as pattern pieces.", False),
    (BEFORE, None, 0, "Closures: hook and loop only, or buckles too. Waiting on Shannon.", True),
    (SEW, None, 0, "Trace and measure the real armor. Sew the pockets in scrap and test them.", False),
    (SEW, None, 0, "Sew the webbing and ID loop to the flat plate pocket faces. MOLLE is 1 in webbing rows with 1 in gaps, stitched every 1.5 in.", False),
    (SEW, None, 0, "Sew the trauma pocket inside the front shell. Do this before the plate pocket, because its stitching crosses the area that pocket covers.", False),
    (SEW, None, 1, "Follow the insert maker's directions on which side of the soft panel the trauma plate goes.", False),
    (SEW, None, 0, "Build the plate pockets and sew them, with their flaps, to the shells.", False),
    (SEW, None, 0, "Anchor the drag handle, straps and side bands. Drag handle: box-X stitching and bar tacks, through the shell and a webbing backing.", False),
    (SEW, None, 0, "Join each shell to its mesh side, leaving the bottom open. Finish the edges.", False),
    (SEW, None, 1, "Each pocket needs a label inside: which armor fits and which side faces the body.", False),
    (SEW, None, 0, "Load the armor and fit it on the officer. Skip this step for the starter sample: it is only for a carrier cut from real measurements.", False),
]

FIT = "Fit targets"
APPROVE = "Required before duty use"
ASK = "Ask the armor maker"
PAPERWORK = "Paperwork"
FIT_STEPS = [
    (FIT, None, 0, "Front and back soft panels overlap about 2 in at each side, front over back.", False),
    (FIT, None, 0, "The front starts just below the throat notch and clears the belt.", False),
    (FIT, None, 0, "Seated, the front does not push into the throat.", False),
    (FIT, None, 0, "The back starts about 2 in below the collar and ends about 1 in above the belt.", False),
    (FIT, None, 0, "The front hard plate's top edge sits level with the throat notch.", False),
    (FIT, None, 0, "Panels must not fold or shift. NIJ's compliance program says an ill-fitting carrier from another maker can fold or shift panels and may void the armor warranty.", False),
    (APPROVE, None, 0, "The armor maker says its armor may be used in this carrier.", True),
    (APPROVE, None, 0, "A lab pull-tests the handle, straps, seams and buckles.", True),
    (APPROVE, None, 0, "Plates stay put in drop and jump tests.", True),
    (APPROVE, None, 0, "The officer's department approves it in writing.", True),
    (ASK, None, 0, "May a trauma plate stay in with a hard plate? Not known yet.", True),
    (ASK, None, 0, '"In conjunction" plates are only rated with the exact soft panel named on the label.', False),
    (PAPERWORK, None, 0, f"Agreement and fitting form (draft): {AGREEMENT} It has nine fit checks and four approvals. Nobody signs until an Alaska attorney approves it.", False),
    (PAPERWORK, None, 0, "Online signing stays off until the lawyer approves the agreement.", False),
    (PAPERWORK, None, 0, "Officer measurements and armor details are confidential. Keep them off this page.", False),
]

# option value, label, tab description (text before ":" is the tab name), set-specific notes, cut list, steps
SETS = [
    ("1-PATTERN", "Measure and make the pattern", "Measure and make the pattern: officer, armor, pattern files",
     "Sizes come from the officer and the real armor. None are recorded here.", [], PATTERN_STEPS),
    ("2-SAMPLE", "Starter sample: cut and sew", "Starter sample: cut and sew, never for an officer",
     "SHOP SAMPLE, MADE-UP SIZES. Never for an officer.", SAMPLE_CUT, SAMPLE_STEPS),
    ("3-FIT", "Fit check and approvals", "Fit check and approvals: what must pass before duty use",
     "Fit checks only until all four approvals below are in hand. None has been done.", [], FIT_STEPS),
]

DEV_SUMMARY = f"""Made-to-measure, over-the-uniform plate carrier for Alaska state and local police officers. Officers bring their own armor; Shannon makes only the carrier. On hold: pattern drafted, nothing sewn.
Temporary code {CODE}, filed under Research & Development. No permanent HF- number, no price, not in the store.
Forge also has an older product, HF-PRO-VST-002 "Plate Carrier". It holds two older CLO3D projects that nobody has compared with this design. It was left unchanged.
Safety: the carrier is not armor and is never called bulletproof or NIJ certified. First carriers are for fit checks only until the armor maker, a lab pull test, drop and jump tests, and the officer's department (in writing) have all cleared it."""
DEV_DONE = """Adjustable pattern maker and a starter sample with made-up sizes.
CLO3D import check January 2, 2027 (CLO3D 2026.2.234, HOODOO-BASE): right size, all 12 pieces match the cut sizes. Extra copies must be made by hand, and curves arrive as short straight segments.
In Forge: product page with three draft Build Directions sets. Still untested: LightBurn import, sewing, fit, strength."""
DEV_NEXT = f"""Shannon traces and measures the real armor, sews the pockets in scrap and tests them.
Questions for Shannon:
{QUESTION_LINES}"""


def load_product(db) -> MfgProduct:
    product = db.scalar(select(MfgProduct).where(MfgProduct.code == CODE))
    if product is None:
        category = db.scalar(select(MfgProductCategory).where(MfgProductCategory.code == "RND"))
        product = create_product(db, {
            "category_id": category.id, "code": CODE, "name": "Custom Plate Carrier",
            "description": DESCRIPTION, "specifications": SPECIFICATIONS, "notes": NOTES,
            "product_type": "manufactured", "fulfillment_type": "quote_required", "manufacturing_status": "on_hold",
        }, None, commit=False)
        db.flush()
        print("product", CODE, product.id)
    else:
        print("exists", CODE, product.id)

    option = db.scalar(select(MfgProductOption).where(MfgProductOption.product_id == product.id, MfgProductOption.code == "SET"))
    if option is None:
        option = MfgProductOption(product_id=product.id, code="SET", name="Set", sort_order=1)
        db.add(option)
        db.flush()
    for i, (key, label, description, intro, cut, steps) in enumerate(SETS, start=1):
        value = db.scalar(select(MfgProductOptionValue).where(MfgProductOptionValue.option_id == option.id, MfgProductOptionValue.code == key))
        if value is None:
            value = MfgProductOptionValue(option_id=option.id, code=key, label=label, sort_order=i)
            db.add(value)
            db.flush()
        sku = f"{CODE}-{key}"
        variant = db.scalar(select(MfgProductVariant).where(MfgProductVariant.sku == sku))
        if variant is None:
            variant = MfgProductVariant(product_id=product.id, sku=sku, description=description, active=False, combination_key=f"SET={key}")
            db.add(variant)
            db.flush()
            db.add(MfgVariantOptionValue(variant_id=variant.id, option_id=option.id, option_value_id=value.id))
            db.add(MfgProductAudit(product_id=product.id, action="variant_created", detail={"sku": sku, "source": SOURCE}))
        code = f"{sku}-BD"
        if db.scalar(select(MfgInstruction).where(MfgInstruction.code == code)) is not None:
            print("exists", code)
            continue
        ins = MfgInstruction(code=code, name=f"{label} (draft, not sewn or tested)", kind="assembly", product_id=product.id,
                             variant_id=variant.id, notes=f"{WARNINGS}\n\n{intro}\nFrom: {SOURCE}")
        db.add(ins)
        db.flush()
        rev = MfgInstructionRevision(instruction_id=ins.id, revision=1, status="draft")
        db.add(rev)
        db.flush()
        for pos, (category_name, qty, size, item, note, pending) in enumerate(cut, start=1):
            db.add(MfgInstructionCutItem(revision_id=rev.id, position=pos, category=category_name, quantity=qty, size=size,
                                         description=item, note=note, pending=pending))
        for pos, (section, group, depth, body, pending) in enumerate(steps, start=1):
            db.add(MfgInstructionStep(revision_id=rev.id, position=pos, title=section, body=body, section=section,
                                      group_label=group, depth=depth, pending=pending))
        db.add(MfgProductAudit(product_id=product.id, action="build_directions_loaded", detail={"instruction": code, "source": SOURCE}))
        print("loaded", code, len(cut), "cut lines,", len(steps), "steps")
    db.commit()
    return product


def load_dev_item(db, product_id) -> None:
    found = db.execute(text("SELECT id FROM dev_items WHERE slug = :s"), {"s": DEV_SLUG}).scalar()
    if found:
        print("exists FRG-%s" % found)
        return
    page = f"https://forge.hoodooak.com/forge/products/{product_id}"
    item_id = dev.create(db, "forge", slug=DEV_SLUG, title="Plate carrier project", area="Products",
                         summary=DEV_SUMMARY, done_text=DEV_DONE, next_text=DEV_NEXT,
                         links="\n".join([page, f"{page}?tab=directions", MAKER, AGREEMENT, RECORDS, OLD_PRODUCT]),
                         status="Waiting on Shannon", user_name="Claude")
    today = db.execute(text("SELECT to_char(now() AT TIME ZONE 'America/Anchorage', 'YYYY-MM-DD HH24:MI')")).scalar()
    dev.comment(db, dev.item(db, "forge", item_id),
                f"Added {today} Alaska time: product {CODE} (Concept, on hold, no price, not in the store) and three draft "
                "Build Directions sets: measure and make the pattern, starter sample, fit check and approvals. "
                "HF-PRO-VST-002 was not changed. Keeping them as two products is a default that can be undone; "
                "Shannon has not decided yet.", None, "Claude", kind="claude")
    print("added FRG-%s" % item_id)


def undo(db) -> None:
    product = db.scalar(select(MfgProduct).where(MfgProduct.code == CODE))
    if product is None:
        print("no product", CODE)
    else:
        pid = product.id
        variants = select(MfgProductVariant.id).where(MfgProductVariant.product_id == pid)
        codes = [f"{CODE}-{s[0]}-BD" for s in SETS]
        # Anything attached later is held by a RESTRICT foreign key, so the whole undo fails and rolls back.
        db.execute(delete(MfgInstruction).where(MfgInstruction.code.in_(codes), MfgInstruction.product_id == pid))
        db.execute(delete(MfgVariantOptionValue).where(MfgVariantOptionValue.variant_id.in_(variants)))
        db.execute(delete(MfgProductRequirement).where(MfgProductRequirement.product_id == pid))
        db.execute(delete(MfgProductVariant).where(MfgProductVariant.product_id == pid))
        db.execute(delete(MfgProductRevision).where(MfgProductRevision.product_id == pid))
        db.execute(delete(MfgProduct).where(MfgProduct.id == pid))
        db.commit()
        print("removed", CODE, pid)
    item_id = db.execute(text("SELECT id FROM dev_items WHERE slug = :s"), {"s": DEV_SLUG}).scalar()
    if item_id:
        dev.set_status(db, dev.item(db, "forge", item_id), "Removed", None, "Claude", f"Product {CODE} was taken back out.")
        print("marked Removed FRG-%s" % item_id)


def run(args: list[str]) -> None:
    unknown = set(args) - {"--dry-run", "--undo"}
    if unknown:
        raise SystemExit(f"Unknown option: {', '.join(sorted(unknown))}")
    dry = "--dry-run" in args
    with SessionLocal() as live:
        engine = live.get_bind()
    with engine.connect() as conn:
        outer = conn.begin()
        # Each commit inside only releases a savepoint. The outer transaction decides whether anything is kept.
        with Session(bind=conn, join_transaction_mode="create_savepoint") as db:
            if "--undo" in args:
                undo(db)
            else:
                product = load_product(db)
                if dry:
                    print("dry run: Dev Center item skipped, so no FRG number is used up")
                else:
                    load_dev_item(db, product.id)
        if dry:
            outer.rollback()
            print("dry run: rolled back, nothing saved")
        else:
            outer.commit()


if __name__ == "__main__":
    run(sys.argv[1:])
