"""Load the Tactical Truck Seat Covers project (RND-SEAT-COVERS): product, draft build directions, Dev Center item.

  python -m app.mfg.seeds.seat_cover_directions

Content comes only from Shannon's two docs ("Seat covers: where we're at" and "Tactical truck seat covers:
patterns and materials", both 2027-01-02). Nothing has been sewn or tested. The code is temporary on purpose:
no permanent HF- number is allocated until Shannon picks the category.

Safe to re-run: a product, variant, instruction or Dev Center item that already exists is left alone. No price,
store listing or customer link is created, and every variant is inactive. Lines marked pending are measurements
that do not exist until the seats are scanned or traced.
"""

from __future__ import annotations

from sqlalchemy import select, text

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
    MfgProductVariant,
    MfgVariantOptionValue,
)
from app.mfg.products import create_product

CODE = "RND-SEAT-COVERS"
STATUS_DOC = "https://claude.ai/artifact/YEtJMAdM2qZUF87PLjBqSj"
PLAN_DOC = "https://claude.ai/artifact/Frc7LCGKdonyWbGsXkqJdD"
SOURCE = "Seat cover status page and build plan, 2027-01-02"
DEV_SLUG = "seat-covers-project"

DESCRIPTION = (
    "Tactical, plate-carrier-style seat covers in 1000D Cordura with MOLLE panels and pouches, one set per truck: "
    "2006 Silverado 2500HD extended cab and 2011 F-150 crew cab. Paused until the seats are scanned; start with the "
    "Silverado driver's seat. Nothing has been sewn or tested. Never make a full strapped front cover for a seat "
    "that has side airbags, or if you are unsure."
)

SPECIFICATIONS = {
    "Product kind": "Seat cover",
    "Application": "Automotive",
    "2006 Silverado 2500HD extended cab": {
        "Front seats": "Bench with folding console",
        "Back seat": "Solid bench, per a store listing; check the truck",
        "Front design": "Full strapped design, normal seams",
        "Airbags in the seats": "Shannon says none, and the parts of Chevy's manual that could be read agree",
        "Before cutting front fabric": "Look for a seat tag, and for code AJ7 on the glove box label",
        "Fabric, foam and webbing (early estimate)": "About $425",
    },
    "2011 F-150 crew cab": {
        "Front seats": "Two buckets",
        "Back seat": "Split: single on the right, double on the left",
        "Front design": "Full strapped design only if the no-airbag check passes",
        "Airbags in the seats": "Shannon says none, but Ford listed them as standard, so still to check",
        "Before cutting front fabric": "Seat tag and VIN check",
        "Fabric, foam and webbing (early estimate)": "About $460, or $205 for the back seat alone",
    },
    "About the estimates": "Early estimates. They leave out thread, buckles, pattern plastic and shipping.",
}

NOTES = f"""Status page: {STATUS_DOC}
Build plan: {PLAN_DOC}

DONE
- Build plan: pieces, tracing steps, materials, build order and airbag checks for both trucks.
- Digital patterns, draft 2: MOLLE panel, flap pouch, bottle pouch, puffy square chest panel and a diamond quilting practice piece. Not opened in CLO3D or LightBurn yet; sizes untested. Files are in the Claude project Library, folder seat-cover-patterns.
- Tear-away prototype: a design and a set of sample seams to pull-test.
- No record of any materials being ordered.

SCAN (Silverado driver's seat first)
1. Clear the seat and use even light.
2. Put masking tape along the seams and a few X marks on plain areas.
3. Tape a ruler to the seat.
4. In Polycam on the iPhone Pro, scan in photo mode with lots of overlapping shots, all the way around.
5. Do a second, quick pass in LiDAR mode as a size check.
6. Tape-measure the seatback's widest point and height, and the cushion's width and depth.
7. Send both scans and the measurements to Claude before scanning the other seats.

AFTER THE SCAN
1. Claude turns the scan into seat pattern pieces for CLO3D, Blender and LightBurn.
2. Sew a test cover in cheap fabric, and correct the pattern.
3. Do the last airbag check, then cut the Cordura.

OPEN QUESTIONS
- Green or tan?
- Silverado driver's seat: power or manual?
- Laser type, watts and bed size? The longest piece so far is 22 inches.
- Do 1.5 inch puffy squares look right?
- F-150 front seats: what do the door-side tag and VIN check show?
- F-150 back seat: is there a fold-down armrest?

LATER
- Selling: make covers only for vehicles without airbags in the seats until full airbag testing is done. Check every vehicle first.
- Quilting machine: worth a look if making a lot of sets. Have the dealer sew a sample with our Cordura, foam and thread before buying."""

WARNINGS = """DRAFT: NOT SEWN OR TESTED.

WARNINGS
- No full strapped front cover on any seat with side airbags, or if you are unsure.
- F-150: front side airbags were standard per Ford. Do the seat tag and VIN check before cutting front fabric.
- The tear-away version is never installed on a seat with airbags until a crash lab has tested it.
- Never laser vinyl or PVC: it gives off chlorine gas. Cut foam by hand until the seller confirms what it is made of."""

# (category, quantity, size, description, note, pending)
SHARED_CUT = [
    ("MOLLE panel, 4 rows", "1", '13" x 10"', "Cordura panel", 'Finished 12" x 9".', False),
    ("MOLLE panel, 4 rows", "4", '1" x 13"', "Webbing strips", None, False),
    ("Flap pouch", "2", '7" x 8.5"', "Cordura front and back", 'Finished 6" x 7" x 2.5".', False),
    ("Flap pouch", "1", '3.5" x 22"', "Cordura side-and-bottom strip", None, False),
    ("Flap pouch", "2", '7.5" x 8"', "Cordura flap pieces", None, False),
    ("Flap pouch", "2", '10"', "Webbing straps", "Trim to fit.", False),
    ("Bottle or flashlight pouch", "2", '4" x 8.5"', "Cordura front and back", 'Finished 3" x 7" x 3".', False),
    ("Bottle or flashlight pouch", "1", '4" x 19"', "Cordura side-and-bottom strip", None, False),
    ("Bottle or flashlight pouch", "1", '10"', "Webbing strap", "Trim to fit.", False),
]

# (section, group heading, depth, text, pending)
SHARED_STEPS = [
    ("Before cutting", None, 0, 'Sizes include 1/2" seams and a 1" hem on pouch tops.', False),
    ("Before cutting", None, 0, "These are draft sizes. Make one of each in scrap first.", False),
    ("Before cutting", None, 0, 'Cut the 4" test square in cardboard. Check that the MOLLE panel measures 13" x 10" in CLO3D and LightBurn.', False),
    ("MOLLE panel", None, 0, 'Use 1" webbing with 1" between rows. Start the first row 1" below the finished top edge.', False),
    ("MOLLE panel", None, 0, 'Stitch the webbing down every 1.5", and reinforce each stitch line with a bar tack.', False),
    ("Build order", None, 0, 'Quilt the seat center: Cordura over foam, stitched in a 2" diamond grid. Cut it oversized and trim to the pattern afterward, because quilting shrinks the piece.', False),
    ("Build order", None, 0, "Sew webbing to the MOLLE panels while they are flat.", False),
    ("Build order", None, 0, "Attach the panels to the cover pieces, keeping them off any airbag side.", False),
    ("Build order", None, 0, "Join the center and side pieces, then topstitch the seams.", False),
    ("Build order", None, 0, "Add bottom elastic and the buckled straps that run behind and under the seat.", False),
    ("Build order", None, 0, "Make the pouches last and test the fit with the door closed.", False),
]

TRACE = [
    ("Trace and test fit", None, 0, "Remove the headrest. Photograph every seam, lever, belt opening and airbag tag.", False),
    ("Trace and test fit", None, 0, "Tape clear plastic over one section at a time: center back, each side bolster, center cushion, each cushion side, front edge.", False),
    ("Trace and test fit", None, 0, 'Trace the factory seams with a marker. Label each piece with its name, "up" and "door side".', False),
    ("Trace and test fit", None, 0, 'Add match marks across each seam every 4".', False),
    ("Trace and test fit", None, 0, 'Cut the pieces out and add a 1/2" seam allowance.', False),
    ("Trace and test fit", None, 0, "Sew a test cover from an old sheet or cheap canvas. Fit it, mark changes, and correct the plastic.", False),
    ("Trace and test fit", None, 0, "Check that the belts, recline lever, seat controls and airbag side are clear before cutting Cordura.", False),
]

TO_TRACE = "Size comes from the scan or tracing."
EST = "Estimate until the seats are traced."

SILVERADO_CUT = [
    ("Covers to make", "1", None, "Driver back", TO_TRACE + " Belt opening at the top, recline lever.", True),
    ("Covers to make", "1", None, "Driver cushion", TO_TRACE + " Seat controls.", True),
    ("Covers to make", "1", None, "Center console back", TO_TRACE + " Lid must open, latch and fold down fully.", True),
    ("Covers to make", "1", None, "Center cushion", TO_TRACE, True),
    ("Covers to make", "1", None, "Front passenger back", TO_TRACE + " Belt opening at the top.", True),
    ("Covers to make", "1", None, "Front passenger cushion", TO_TRACE + " Passenger airbag sensor: see the passenger seat section.", True),
    ("Covers to make", "1", None, "Rear bench back, one piece", TO_TRACE + " Belts, child seat anchors, and the strap that releases the folding cushion.", True),
    ("Covers to make", "1", None, "Rear bench cushion, one piece", TO_TRACE, True),
    ("Covers to make", None, None, "Headrest covers, where the headrests come off", TO_TRACE, True),
    ("Materials (early estimate, about $425)", "10 yd", '60" wide', "1000D Cordura", "About $280. " + EST, False),
    ("Materials (early estimate, about $425)", "5 yd", '58" wide', '1/4" pleating foam', "About $64. " + EST, False),
    ("Materials (early estimate, about $425)", "40 yd", '1"', "Nylon webbing", "About $80. " + EST, False),
    ("Materials (early estimate, about $425)", "14 of each", '1"', "Side-release buckles and strap adjusters", "Not priced. Thread, pattern plastic and shipping are also left out.", False),
]

SILVERADO_STEPS = [
    ("Airbag check before cutting front Cordura", None, 0, "Look at the sides of the front seats for an airbag tag, and read the option-code label in the glove box.", False),
    ("Airbag check before cutting front Cordura", None, 0, "AK5: front airbags only. Points to no side airbags; confirm there is no tag on the seat.", False),
    ("Airbag check before cutting front Cordura", None, 0, "AJ7: front and side airbags in the front seats. Do not make the full strapped front cover.", False),
    ("Airbag check before cutting front Cordura", None, 0, "AL0: passenger seat sensor. Follow the passenger seat section.", False),
    ("Airbag check before cutting front Cordura", None, 0, "None of these: not settled. Rely on the seat check, or ask a Chevy dealer. The label will not reveal swapped seats.", False),
    ("Airbag check before cutting front Cordura", None, 0, "The code meanings come from owner-posted GM lists, not a 2006 Silverado document.", False),
    *TRACE,
    ("Silverado tracing and fit", None, 0, "Check the seat layout against the truck first: it comes from a store listing (40/20/40 front bench with opening console, belts built into the front seats, solid rear bench).", False),
    ("Silverado tracing and fit", None, 0, "Trace the driver, center and passenger sections separately, so the console still folds on its own.", False),
    ("Silverado tracing and fit", None, 0, "Mark exactly where each front belt leaves the seat. Cut the opening larger than the belt guide and bind its edge, so the belt slides and retracts freely.", False),
    ("Silverado tracing and fit", None, 0, "Keep vest straps, MOLLE and pouches away from the belt's path. On the belt side, run the shoulder strap closer to the headrest.", False),
    ("Silverado tracing and fit", None, 0, "Trace the driver and passenger sides separately. A power driver's seat has different controls from a manual one.", False),
    ("Silverado tracing and fit", None, 0, "Keep pouches slim on the door side. Test with the front door and the rear half door both closed.", False),
    ("Silverado tracing and fit", None, 0, "Buckle every belt and pull it out and back several times with the test cover on.", False),
    ("Passenger seat sensor", None, 0, "The manual warns that seat covers can affect the passenger sensing system, which turns the front passenger airbag on or off.", False),
    ("Passenger seat sensor", None, 0, "If this truck has that system, keep the passenger cushion cover thin, with no foam or pouches.", False),
    ("Passenger seat sensor", None, 0, "After fitting, check that the passenger airbag light reads correctly with the seat empty and with an adult in it. If it reads wrong, take the cover off.", False),
]

F150_CUT = [
    ("1. Rear bench covers (make first)", "1", None, "Right single back", TO_TRACE, True),
    ("1. Rear bench covers (make first)", "1", None, "Right single cushion", TO_TRACE, True),
    ("1. Rear bench covers (make first)", "1", None, "Left double back", TO_TRACE + " Openings for the belts, and for the armrest if there is one.", True),
    ("1. Rear bench covers (make first)", "1", None, "Left double cushion", TO_TRACE + " Openings for the belts.", True),
    ("1. Rear bench covers (make first)", None, None, "Headrest covers, separate pieces", TO_TRACE, True),
    ("2. Front covers (only after the check)", None, None, "Front bucket covers", "DO NOT CUT until the seat tag and VIN check confirm no side airbags. " + TO_TRACE, True),
    ("3. Materials, rear only (about $205)", "About 5 yd", '60" wide', "1000D Cordura", EST, False),
    ("3. Materials, rear only (about $205)", "2 yd", '58" wide', '1/4" cloth-backed pleating foam', EST, False),
    ("3. Materials, rear only (about $205)", "20 yd", '1"', "Nylon webbing", EST, False),
    ("4. Materials, front + rear (about $460)", "11 yd", '60" wide', "1000D Cordura", "About $307. " + EST, False),
    ("4. Materials, front + rear (about $460)", "5 yd", '58" wide', '1/4" cloth-backed pleating foam', "About $64. " + EST, False),
    ("4. Materials, front + rear (about $460)", "45 yd", '1"', "Nylon webbing", "About $90. " + EST, False),
    ("4. Materials, front + rear (about $460)", "1 spool", "V-69", "UV-resistant bonded polyester thread", "Not priced. Avoid standard bonded nylon: truck seats sit in the sun.", False),
    ("4. Materials, front + rear (about $460)", "16 of each", '1"', "Side-release buckles and strap adjusters", "Not priced.", False),
    ("4. Materials, front + rear (about $460)", "1 pack each", "16 or 18", "Needles", "Not priced. Pattern plastic and shipping are also left out.", False),
]

F150_STEPS = [
    ("Rear bench first", None, 0, "Make the two sides as separate covers so each can still fold: single on the right, double on the left.", False),
    ("Rear bench first", None, 0, "Trace each side on its own, and mark the edge where the two meet. Keep that edge flat, with no pouches or buckles.", False),
    ("Rear bench first", None, 0, "Check whether the back seat has a fold-down armrest before tracing the left double.", False),
    *TRACE,
    ("Front seats: airbag check before cutting", None, 0, 'Look for an "Airbag" or "SRS" tag on the outer side of each front seatback.', False),
    ("Front seats: airbag check before cutting", None, 0, "Run the VIN through NHTSA's decoder and look for side airbags.", False),
    ("Front seats: airbag check before cutting", None, 0, "Read the side airbag and seat cover pages in the owner's manual.", False),
    ("Front seats: airbag check before cutting", None, 0, "Ask whether the seats have been replaced, and check the seats that are in the truck now.", False),
    ("Front seats: airbag check before cutting", None, 0, "If any answer shows side airbags or is unclear, do not make the full strapped front cover.", False),
    ("Front seats: airbag check before cutting", None, 0, 'Keep a record of the VIN and photos of both seats. Sew a tag into each front cover: "Only for seats without side airbags".', False),
    ("Front seats: what the check decides", None, 0, "No airbags confirmed: full strapped design with normal strong seams. No tear-away stitching is needed.", False),
    ("Front seats: what the check decides", None, 0, "Airbags found, or still unsure: nothing crosses the door side. The build plan has an open-sided vest, but it is not tested, and Ford's manual says not to use accessory seat covers on seats with side airbags.", False),
    ("Front seats: what the check decides", None, 0, "To follow Ford's manual, leave the front seats uncovered and hang a MOLLE panel on the back of each one.", False),
    ("Front seats: what the check decides", None, 0, "The front passenger seat has a sensing system that switches its airbags on and off. Thick foam or loaded pouches on that seat could affect it.", False),
]

TEAR_CUT = [
    ("Prototype parts", None, None, "Door-side panel: light polyester knit, single layer, separate panel", "Size not set.", True),
    ("Prototype parts", None, None, "Center, console side and cushion: Cordura and foam", "As in the main plan. Size not set.", True),
    ("Prototype parts", None, None, "Tear seam thread: weaker, bright-colored", "No proven thread strength to copy. Pick by pull test.", True),
    ("Prototype parts", "1", None, 'Label marking the door side and "Prototype, not airbag tested"', None, False),
    ("Sample seams to pull-test", "20", '4" x 14"', "Tear-seam samples: 5 of each of 4 recipes", "Two weaker threads and two stitch lengths give four recipes.", False),
    ("Sample seams to pull-test", "5", '4" x 14"', "Samples with the normal strong seam", "25 samples in total.", False),
]

TEAR_STEPS = [
    ("Bench prototype only", None, 0, "Do not install it on a seat with airbags until a lab has fired an airbag through this exact cover.", False),
    ("Bench prototype only", None, 0, "Pull tests show whether the sewing is consistent. They do not show that an airbag will open it in time.", False),
    ("Bench prototype only", None, 0, "Never fire an airbag in the shop, and do not open the seat to measure it.", False),
    ("Design", None, 0, "Put the tear seam where the door-side panel meets the front panel, directly over the factory seam the airbag opens.", False),
    ("Design", None, 0, "Sew the tear seam as one row of plain lockstitch in the weaker, bright-colored thread.", False),
    ("Design", None, 0, "Above and below the tear seam, use the normal strong seam, with a clean change between the two.", False),
    ("Design", None, 0, "Anchor with shoulder straps, straps through the seat gap, and console-side straps, so the seam cannot shift away from the airbag.", False),
    ("Design", None, 0, "Keep webbing, buckles, MOLLE, pouches, foam, quilting, binding, topstitching, backstitching and overlock off the door-side panel and the tear seam.", False),
    ("Design", None, 0, "Tear seam length: get it from Ford service information or the test lab.", True),
    ("Sample seams to pull-test", None, 0, "Use the real materials: door-side knit on one side, Cordura on the other.", False),
    ("Sample seams to pull-test", None, 0, 'Make each sample 4" wide and 14" long, with the seam across it 4" from one end.', False),
    ("Sample seams to pull-test", None, 0, "Write down the thread lot, needle, stitch length, tension settings, machine and operator.", False),
    ("Sample seams to pull-test", None, 0, 'Pull each sample straight apart at 12" a minute, starting with the clamps 3" apart.', False),
    ("Sample seams to pull-test", None, 0, "Record the peak force and what broke: thread, fabric or stitching pulling out.", False),
    ("Sample seams to pull-test", None, 0, "Keep a recipe only if the thread breaks every time, the fabric never tears first, the seam opens along its full width, and it is clearly weaker than the strong seam.", False),
    ("Sample seams to pull-test", None, 0, "Choose the recipe with the smallest spread between its highest and lowest result.", False),
    ("Sample seams to pull-test", None, 0, "Repeat the best recipe on another day with another operator, and after freezing, heat and sun exposure.", False),
    ("Order of work", None, 0, "Pull-test the samples and pick one recipe.", False),
    ("Order of work", None, 0, "Sew one full prototype and check the fit on a spare seat with no airbag in it.", False),
    ("Order of work", None, 0, "Ask a crash lab to quote a deployment test on a 2011 F-150 front seat.", False),
    ("Order of work", None, 0, "Freeze the design after a pass. A change to thread, fabric, stitch or pattern means testing again.", False),
]

# option value, label, tab description (text before ":" is the tab name), set-specific notes, cut list, steps
SETS = [
    ("1-SHARED", "Shared panels and pouches", "Shared panels and pouches: fit any truck",
     "Draft sizes that fit any truck.", SHARED_CUT, SHARED_STEPS),
    ("2-SILVERADO", "2006 Silverado 2500HD", "2006 Silverado 2500HD: extended cab, front bench with folding console",
     "Start here: scan the driver's seat first. Shannon reports no airbags in these seats; take one last look at the "
     "seat tag and glove box label before cutting front Cordura.", SILVERADO_CUT, SILVERADO_STEPS),
    ("3-F150", "2011 F-150", "2011 F-150: crew cab, front buckets, split rear bench",
     "Rear bench first. Front covers only after the no-airbag check. Shannon reports no airbags in the front seats, "
     "but that is not confirmed yet.", F150_CUT, F150_STEPS),
    ("4-TEARAWAY", "Tear-away prototype", "Tear-away prototype: bench only, never on an airbag seat",
     "BENCH PROTOTYPE ONLY. Not for use in any truck.", TEAR_CUT, TEAR_STEPS),
]

DEV_SUMMARY = f"""Tactical seat covers for two trucks: 2006 Silverado 2500HD extended cab and 2011 F-150 crew cab. One project, one set per truck. Paused until the seats are scanned.
Temporary code {CODE}, filed under Research & Development. No permanent HF- number until Shannon picks the category. Not in the store, no price.
Airbags: no full strapped front cover on any seat with side airbags, or if unsure. F-150 front side airbags were standard per Ford, so the seat tag and VIN check comes before cutting front fabric. The tear-away version stays on the bench until a crash lab has tested it."""
DEV_DONE = """Build plan for both trucks. Draft 2 digital patterns (MOLLE panel, flap pouch, bottle pouch, puffy square chest panel, diamond quilting practice piece), not opened in CLO3D or LightBurn yet. Tear-away prototype design and sample-seam test.
In Forge: product page with four draft Build Directions sets. Nothing has been sewn or tested."""
DEV_NEXT = """Scan the Silverado driver's seat (steps are on the status page), then send both scans and the measurements to Claude before scanning the other seats.
Questions for Shannon:
- Green or tan?
- Silverado driver's seat: power or manual?
- Laser type, watts and bed size?
- Do 1.5 inch puffy squares look right?
- F-150 front seats: what do the door-side tag and VIN check show?
- F-150 back seat: is there a fold-down armrest?
- Which category should the permanent product number use?"""


def load_product(db) -> MfgProduct:
    product = db.scalar(select(MfgProduct).where(MfgProduct.code == CODE))
    if product is None:
        category = db.scalar(select(MfgProductCategory).where(MfgProductCategory.code == "RND"))
        product = create_product(db, {
            "category_id": category.id, "code": CODE, "name": "Tactical Truck Seat Covers",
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
                             variant_id=variant.id, notes=f"{WARNINGS}\n\n{intro}\nFrom the build plan: {PLAN_DOC}")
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
    item_id = dev.create(db, "forge", slug=DEV_SLUG, title="Seat covers project (Silverado and F-150)", area="Products",
                         summary=DEV_SUMMARY, done_text=DEV_DONE, next_text=DEV_NEXT,
                         links="\n".join([page, f"{page}?tab=directions", STATUS_DOC, PLAN_DOC]),
                         status="Waiting on Shannon", user_name="Claude")
    today = db.execute(text("SELECT to_char(now() AT TIME ZONE 'America/Anchorage', 'YYYY-MM-DD HH24:MI')")).scalar()
    dev.comment(db, dev.item(db, "forge", item_id),
                f"Added {today} Alaska time: product {CODE} (Concept, on hold, no price, not in the store) and four draft "
                "Build Directions sets: shared panels and pouches, 2006 Silverado 2500HD, 2011 F-150, tear-away prototype. "
                "Sizes that need the scan are marked To be written.", None, "Claude", kind="claude")
    print("added FRG-%s" % item_id)


def run() -> None:
    with SessionLocal() as db:
        product = load_product(db)
        load_dev_item(db, product.id)


if __name__ == "__main__":
    run()
