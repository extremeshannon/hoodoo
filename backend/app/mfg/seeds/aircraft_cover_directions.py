"""Load the Aircraft Covers project (RND-AIRCRAFT-COVERS): product, draft build directions, Dev Center item.

  python -m app.mfg.seeds.aircraft_cover_directions             load it
  python -m app.mfg.seeds.aircraft_cover_directions --dry-run   do the product and directions, then roll back
  python -m app.mfg.seeds.aircraft_cover_directions --undo      take it back out (add --dry-run to try that first)

Content comes only from AIRCRAFT_COVER_HANDOFF.md (2027-01-01), the plan, measuring sheets and cut lists in its zip,
and the CLO3D import check of 2027-01-02. Nothing has been sewn or fitted. The code is temporary on purpose: no
permanent HF- number is allocated.

Safe to re-run: a product, variant, instruction or Dev Center item that already exists is left alone. No price,
store listing or customer link is created, and every variant is inactive. Aircraft records in Get Out Aviation and
SkyForge are never touched: this is a sewing product.

--undo deletes only what this script made. It stops with an error, changing nothing, if files, orders, quotes, work
orders or stock have been attached since. The Dev Center item is marked Removed, which keeps its history.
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

CODE = "RND-AIRCRAFT-COVERS"
DEV_SLUG = "aircraft-covers-project"
SOURCE = "Aircraft cover handoff 2027-01-01 and CLO3D import check 2027-01-02"
MAKER = "https://claude.ai/artifact/Snt52Bg2sTSoX7inda8aRv"
FLIGHTGEAR = "https://sourceforge.net/p/flightgear/fgaddon/HEAD/tree/trunk/Aircraft/"
FOLDER = r"Dropbox\Hoodoo Forge\Aircraft Covers"
ZIP = FOLDER + r"\Handoff\Aircraft_covers_handoff.zip"
CLO_FILE = r"C:\AI\Hoodoo-CLO3D\output\aircraft-covers\RND-AIRCRAFT-COVERS_C150L_IMPORT-CHECK.zprj"

DESCRIPTION = (
    "Wing covers, insulated cowl covers and windscreen covers for parked aircraft in Alaska, starting with Shannon's own "
    "Cessna 150L, P206B and U206F. On hold: wing patterns are drafted for the 150L and P206B, and nothing has been sewn "
    "or fitted. There are no cowl or windscreen patterns yet."
)

C150L_TABLE = {
    "Panel 1": "Cut 2, mirrored pair, solid: 39 1/4 x 85 (997 x 2159 mm), stitch line 37 x 82, seams 82 / 82",
    "Vent A": "Cut 2, mirrored pair, mesh: 5 1/2 x 85 (140 x 2159 mm), stitch line 4 x 82, seams 82 / 82",
    "Panel 2": "Cut 2, mirrored pair, solid: 38 1/2 x 85 (978 x 2159 mm), stitch line 37 x 82, seams 82 / 82",
    "Panel 3": "Cut 2, mirrored pair, solid: 48 1/4 x 84 7/8 (1226 x 2157 mm), stitch line 46 1/4 x 81 3/4, seams 82 / 70",
    "Vent B": "Cut 2, mirrored pair, mesh: 7 1/8 x 73 (181 x 1854 mm), stitch line 5 1/8 x 69 7/8, seams 70 / 69",
    "Panel 4": "Cut 2, mirrored pair, solid: 48 x 71 7/8 (1221 x 1827 mm), stitch line 46 1/8 x 68 3/4, seams 69 / 57",
    "Tip cap": "Cut 2, mirrored pair, solid: 46 1/8 x 6 7/8 (1172 x 175 mm), stitch line 44 1/2 x 5 3/8, 57 around",
    "Spoiler tube": "Cut 8, solid: 30 x 10 (762 x 254 mm)",
    "Warning streamer": "Cut 4, hi-vis red nylon: 3 x 24 (76 x 610 mm)",
    "Solid fabric": "About 20 yards, 60 in wide",
}
P206B_TABLE = {
    "Panel 1": "Cut 2, mirrored pair, solid: 37 1/4 x 90 1/4 (946 x 2293 mm), stitch line 35 x 87 1/4, seams 87 1/4 / 87 1/4",
    "Vent A": "Cut 2, mirrored pair, mesh: 5 1/2 x 90 1/4 (140 x 2293 mm), stitch line 4 x 87 1/4, seams 87 1/4 / 87 1/4",
    "Panel 2": "Cut 2, mirrored pair, solid: 36 1/2 x 90 1/4 (927 x 2293 mm), stitch line 35 x 87 1/4, seams 87 1/4 / 87 1/4",
    "Panel 3": "Cut 2, mirrored pair, solid: 40 1/4 x 90 1/4 (1023 x 2291 mm), stitch line 38 3/8 x 87 1/8, seams 87 1/4 / 78 3/4",
    "Vent B": "Cut 2, mirrored pair, mesh: 7 1/8 x 81 3/4 (180 x 2076 mm), stitch line 5 1/8 x 78 5/8, seams 78 3/4 / 77 7/8",
    "Panel 4": "Cut 2, mirrored pair, solid: 40 1/8 x 80 3/4 (1019 x 2053 mm), stitch line 38 1/4 x 77 3/4, seams 77 7/8 / 69 3/8",
    "Vent C": "Cut 2, mirrored pair, mesh: 6 7/8 x 72 3/8 (176 x 1837 mm), stitch line 5 x 69 1/4, seams 69 3/8 / 68 3/8",
    "Panel 5": "Cut 2, mirrored pair, solid: 40 x 71 3/8 (1015 x 1814 mm), stitch line 38 1/8 x 68 1/4, seams 68 3/8 / 59 7/8",
    "Extension": "Cut 2, mirrored pair, solid: 19 1/2 x 62 7/8 (495 x 1598 mm), stitch line 18 x 59 7/8, seams 59 7/8 / 59 7/8",
    "Tip cap": "Cut 2, mirrored pair, solid: 47 5/8 x 7 1/8 (1210 x 180 mm), stitch line 46 x 5 5/8, 59 7/8 around",
    "Spoiler tube": "Cut 12, solid: 30 x 10 (762 x 254 mm)",
    "Smooth strip": "Cut 8, smooth slick nylon: 54 3/8 x 16 (1381 x 406 mm)",
    "Warning streamer": "Cut 4, hi-vis red nylon: 3 x 24 (76 x 610 mm)",
    "Solid fabric": "About 28 yards, 60 in wide",
}

SPECIFICATIONS = {
    "Product kind": "Covers for parked aircraft: wing, insulated cowl, windscreen",
    "Cessna 150L": {
        "Modifications": "None, stock",
        "Status": "Practice cover ready",
        "Wingspan used": "392 1/2 in (32 ft 8 1/2 in), from Cessna's 1969 to 1976 service manual",
        "Front to back, root / tip": "64 / 44 1/2 in, published for the 152, which has the same spans",
        "Taper starts": "102 in from the middle, from the same manual",
    },
    "Cessna P206B": {
        "Modifications": "Robertson STOL kit, Micro VGs, Wipaire wing extensions",
        "Status": "Fitting cloth ready, must be measured",
        "Wingspan used": "439 in (36 ft 7 in) plus 18 in each side. From Cessna's 1969 to 1976 manual for the 206; the P206B is older than that",
        "Front to back, root / tip": "64 / 43 in from the 1975 Cessna 182, plus 3 in for the STOL cuff",
        "Taper starts": "100 in from the middle, from the 170B",
    },
    "Cessna U206F": {
        "Modifications": "Wing extensions. STOL kit not known",
        "Status": "On hold until Shannon looks up its details. No files made",
        "Stock sizes": "Wingspan 439 in, or 430 in with conical camber tips. Front to back 64 / 43 in",
    },
    "Guesses in the drafts": {
        "Where the cover starts": "24 in from the middle on the 150L, 26 in on the P206B",
        "Taper": "How it splits between the front and back edges",
        "STOL cuff": "3 in on the P206B",
        "Extensions": "18 in per side. Wipaire says its tip adds 18 in but not whether that is per side",
        "Wing curve": "NACA 2412 with no cuff, for every model. The P206B's real nose will differ",
    },
    "Wing cover design": {
        "Panels": "Run front to back: under the back edge, over the top, round the nose and about 12 in back underneath (14 in on the P206B)",
        "Vents": "Mesh, 4 in wide finished, between solid panels",
        "Spoiler tube": "Along the front, holds a pool noodle to spoil lift",
        "Bungees": "Plastic hooks, under the wing between loops on the front and back hems",
        "Smooth strip": "P206B only. Inside, from the nose back past the vortex generators",
        "Streamers": "Red, at each wing root and tip",
        "Tip cap": "Drawn square. Shape it on the wing",
        "Allowances": "Seams 3/4 in. Front, back and root hems 1 1/2 in",
    },
    "Cessna 150L practice cover pieces (inches; seams are inner / outer stitched edge)": C150L_TABLE,
    "P206B fitting cloth pieces: not for cover fabric (inches; seams are inner / outer stitched edge)": P206B_TABLE,
    "Fabric": {
        "First covers": "Standard UV-rated fabric. Nothing has been bought",
        "Suggested": "WeatherMAX 80: solution-dyed polyester, 8 oz, 60 in wide, over 99% UV blocked, 10 year warranty (3 for two reds)",
        "Also sample": "Top Notch 9: 9 oz polyester, 60 in, about $21 a yard, 8 year warranty",
        "Later": "Dye sublimation. Test WeatherMAX 80 in white. Sunbrella is acrylic and can't be sublimated",
        "Printing limits": "Printer is 44 in wide, so printed panels stay at 42 1/2 in or less. The P206B panels already fit; the 150L set needs the print switch on",
        "Print life": "One printer gives sublimated polyester 6 to 24 months outdoors",
        "Wing vents": "Fine winter mesh",
        "Cowl plan": "WeatherMAX shell, Thinsulate-type insulation, soft nylon lining, heat-resistant fabric around the exhaust and preheat openings",
        "Windscreen plan": "Breathable shell such as Sunbrella with a satin or microfiber lining. Vinyl and laminated nylon can craze the plastic",
    },
    "CLO3D import check, 2027-01-02 (CLO3D 2026.2.234)": {
        "150L PANEL_1": "Cut line 996.95 x 2159.12 mm, stitch line 939.8 x 2082.9 mm",
        "150L pieces": "All 9 came in. Every cut and stitch-line size matches the table, and every joining seam matches its neighbor",
        "150L WING_FORM.obj": "4527.55 x 197.54 x 1625.6 mm, right size and position, as an avatar",
    },
}

QUESTIONS = [
    "U206F: which wing extensions and STOL kit does it have, or will it have?",
    "Wipaire extensions: is the 18 in per side?",
    "How big is the laser bed?",
    "Are the covers for sale?",
    "Does the 67 in rotary press feed pieces about 7 1/2 ft long?",
]
QUESTION_LINES = "\n".join(f"- {q}" for q in QUESTIONS)

NOTES = f"""AIRCRAFT STATUS
- Cessna 150L: stock. Practice cover ready to sew in cheap cloth. Wingspan used 392 1/2 in; front to back 64 in at the root, 44 1/2 in at the tip.
- Cessna P206B: Robertson STOL kit, Micro VGs, Wipaire wing extensions. Fitting cloth ready; the wing must be measured first. Wingspan used 439 in plus 18 in each side; front to back 64 / 43 in plus 3 in for the STOL cuff.
- Cessna U206F: wing extensions, STOL kit not known. On hold until Shannon looks up its details. No files made.
- After these: Cessna 150 through 207, Piper PA-12 and PA-14, and other common Alaska tailwheel aircraft.

DONE
- Wing cover patterns drafted for the 150L and P206B, and an adjustable pattern maker for 11 models.
- Software checks of 652 pieces: outlines, seam allowance, matching seams, panel width and DXF size.
- CLO3D import check, January 2, 2027, CLO3D 2026.2.234 on HOODOO-BASE: the 150L wing cover came in at the right size. All 9 pieces and every joining seam match. The plain wing shape came in right too. Settings are in Build Directions, Cessna 150L practice wing cover.

NEXT
1. Scan and measure the cowls and windscreens on the 150L and P206B, then the P206B wing. Order is in Build Directions, Measure the aircraft.
2. Sew the 150L practice cover in cheap cloth, fit it on the wing and correct the sizes.
3. Enter the P206B sizes in the pattern maker and sew its fitting cloth.

OPEN QUESTIONS
{QUESTION_LINES}

COWL AND WINDSCREEN COVERS
- No patterns and no build steps yet. They wait for scans and measurements.

FABRIC
- Decided: the first covers use standard fabric, and it must be UV rated. Dye sublimation comes later.
- Suggested, not bought: WeatherMAX 80, 60 in wide. Top Notch 9 is also worth a sample.
- Freezing: owners report wet covers refreezing to the wing, coated nylon worst. No freeze tests were found for these fabrics.

WHERE THE FILES ARE
- Everything: {FOLDER}
- Full handoff, with the plan and its source links: {ZIP}
- Pattern maker: in that zip, 2 Pattern maker, Wing_cover_pattern_maker.html. Online copy: {MAKER}
- Measuring sheets: {FOLDER}\\Measuring_sheets.pdf
- CLO3D import check on HOODOO-BASE: {CLO_FILE}

3D AIRPLANE MODELS: FOR VIEWING ONLY
- Never cut patterns from them. Only overall size was checked. The Cessna 210 is a stand-in for the P206B.
- They come from FlightGear under the GNU General Public License v2. Keep LICENSE_GPL.txt and the credits in README.txt with any copy. On a public website, credit the authors and offer the model files, including changes.
- Credits: Cessna 150L by Harald Johnsen, Gilberto Agostinho, Bea Wolf. Cessna 180, 210 and Piper PA-18 by Emmanuel Baranger. DHC-2 Beaver by Syd Adams. Cessna 182S by Heiko Schulz, Gilberto Agostinho and others listed in its folder.
- Original files: {FLIGHTGEAR}

NOT TESTED
- Draping or simulating on the wing shape, the P206B file in CLO3D, LightBurn, sewing, fit, wind, snow, freezing, and rubbing on paint and VGs."""

WARNINGS = """DRAFT: NOT SEWN OR TESTED.

SAFETY
- Bright covers, red streamers and a numbered tag on every piece. Count them off the aircraft before flight.
- A cover doesn't prove the wing is clean. Check by hand and remove all frost, snow and ice.
- Put the cowl cover on only when the exhaust is cool. Stay with the aircraft while preheating.
- Never seal the fuel vents. The pitot tube needs its own flagged cover.
- Keep bungees gentle on ailerons and flaps.
- One maker recommends taking wing covers off above 35 mph. Tie the aircraft down first.
- Never laser vinyl or PVC."""

# Steps: (section, group heading, depth, text, pending)
# The page numbers the steps itself (depth 0 = 1, 2, 3; depth 1 = a, b), so the text carries no numbers.
READY = "Before you start"
COWLS = "First: cowls and windscreens, 150L and P206B"
WING206 = "Second: P206B wing"
U206 = "Third: U206F"
WING150 = "Fourth: 150L wing"
BED = "Fifth: laser bed"
ENTER = "Enter the sizes in the pattern maker"

MEASURE_STEPS = [
    (READY, None, 0, rf"Print the measuring sheets: {FOLDER}\Measuring_sheets.pdf. They have a diagram and blanks for each part. All sizes are in inches.", False),
    (READY, None, 0, "Park level in even light, out of the wind. Ignition off, keys out, aircraft tied down or chocked.", False),
    (READY, None, 0, "Engine cold. Treat the propeller as live and stay out of its arc.", False),
    (COWLS, "Cowl", 0, "Mark the firewall seam and the middle of the top with tape before scanning.", False),
    (COWLS, "Cowl", 0, "Top length from the cowl front to the firewall seam. Height at the firewall seam and at the front.", False),
    (COWLS, "Cowl", 0, "From the front: height and width at the widest points. Width at the firewall seam.", False),
    (COWLS, "Cowl", 0, "Around the cowl at the firewall seam, halfway forward, and just behind the propeller.", False),
    (COWLS, "Cowl", 0, "Spinner: width, length, and the gap between spinner and cowl.", False),
    (COWLS, "Cowl", 0, "Front of the lower cowl back to the exhaust. Exhaust size, how far it sticks out, and which side.", False),
    (COWLS, "Cowl", 0, "Where the cowl flaps, oil door, drains, landing lights, aerials, steps and preheat hose are.", False),
    (COWLS, "Windscreen", 0, "Clean the plastic first. Use a soft cloth tape and never drag metal or grit across it.", False),
    (COWLS, "Windscreen", 0, "Lay clear plastic sheet over it, tape to the metal only, and trace the edge, every opening and the center line. Photograph it with a ruler beside it.", False),
    (COWLS, "Windscreen", 0, "Across the top and bottom following the curve, up the middle, and up the side post.", False),
    (COWLS, "Windscreen", 0, "Top of the windscreen back to the front of the wing or skylight. Front door post, corner to corner. Side window width and height.", False),
    (COWLS, "Windscreen", 0, "Around the cabin under the belly, where a strap would run. Temperature probe, aerials or compass vent: where and what size. Gap between the wing root fairing and the glass.", False),
    (COWLS, "Scans", 0, "Put low-tack tape strips and a few paper dots on shiny or plain areas. Lay a ruler in view.", False),
    (COWLS, "Scans", 0, "Scan the cowl in one file and the windscreen in another. Walk slowly round twice, once low and once high.", False),
    (COWLS, "Scans", 0, "Clear plastic does not scan. Cover it with paper first.", False),
    (COWLS, "Scans", 0, "Measure three long distances with a tape and write them on the sheet. They set the scale of the scan.", False),
    (WING206, None, 0, "Flaps up, controls level. Measure the right wing, then check the left.", False),
    (WING206, None, 0, "Wingtip and extension: from the joint to the very end. Scan each wingtip in its own file.", False),
    (WING206, None, 0, "STOL cuff: how far it adds to the front edge, and how far back it runs.", False),
    (WING206, None, 0, "Vortex generators: first and last, out from the middle, and distance back from the nose.", False),
    (WING206, None, 0, "Stall fences: out from the middle, back from the nose, length and height.", False),
    (WING206, None, 0, "Front to back at the root, and where the metal wing meets the tip, straight lines.", False),
    (WING206, None, 0, "From the middle of the cabin roof: to where the taper starts, to where the cover can start, and to the tip joint without the extension.", False),
    (WING206, None, 0, "String along the straight front edge: the gap back to the front edge at the tip.", False),
    (WING206, None, 0, "Nose to the front of the strut, under the wing. The wrap must stop short of this.", False),
    (WING206, None, 0, "Around the wing at the root and the tip: back edge, over the top, nose, to the front of the strut.", False),
    (WING206, None, 0, "Fuel caps, fuel vent, pitot tube, stall warning, aerials and lights: how far out, how far back, which side.", False),
    (U206, None, 0, "Take photos. Find out which extensions and STOL kit it has or will have. Waiting on Shannon.", True),
    (WING150, None, 0, "Front to back at the root and tip, where the taper starts, and the front edge set-back. Measure them the same way as the P206B.", False),
    (WING150, None, 0, "Fuel caps, fuel vent, pitot tube, stall warning and aerials: where they are.", False),
    (BED, None, 0, "Laser bed width and depth. The 36 x 24 in in the files is a stand-in. Waiting on Shannon.", True),
    (ENTER, None, 0, f"On a computer, open Wing_cover_pattern_maker.html in a browser (in the handoff zip, 2 Pattern maker), or the online copy: {MAKER}", False),
    (ENTER, None, 0, "Pick the model and type in the tail number or a name.", False),
    (ENTER, None, 0, "Switch on what the aircraft has: STOL kit, wing extensions, vortex generators, fuel cap, stall fence, aerial or light, pitot tube, stall warning, fuel vent.", False),
    (ENTER, None, 0, "Type in the measured sizes. Distances out are from the middle of the cabin roof.", False),
    (ENTER, None, 1, "Wingspan without extensions: double the distance from the middle of the cabin roof to the tip joint.", False),
    (ENTER, None, 1, "Front to back at root and tip, taper start, cover start, front edge set-back, and wrap under the nose.", False),
    (ENTER, None, 0, "Type in the laser bed size. The print switch keeps panels to 42 1/2 in for the 44 in printer.", False),
    (ENTER, None, 0, "Press Download. The zip has new CLO3D, LightBurn, layout and cut list files. Open measurements.json reloads an earlier set.", False),
    (ENTER, None, 0, "Import the new DXF into CLO3D. CLO3D does not update a pattern that was already imported.", False),
    (ENTER, None, 0, "Sew a fitting cloth from the new files before cutting cover fabric.", False),
]

SOLID, MESH, RED, SLICK = "1. Solid cover fabric", "2. Fine winter mesh", "3. Hi-vis red nylon", "4. Smooth slick nylon"
EXTRA = "5. Other parts"
PAIR = "Mirrored pair."
# (category, quantity, size, description, note, pending)
C150L_CUT = [
    (SOLID, "2", "39 1/4 x 85 in", "Panel 1 (PANEL_1)", f"{PAIR} Stitch line 37 x 82. Seams 82 inner, 82 outer.", False),
    (SOLID, "2", "38 1/2 x 85 in", "Panel 2 (PANEL_2)", f"{PAIR} Stitch line 37 x 82. Seams 82 inner, 82 outer.", False),
    (SOLID, "2", "48 1/4 x 84 7/8 in", "Panel 3 (PANEL_3)", f"{PAIR} Stitch line 46 1/4 x 81 3/4. Seams 82 inner, 70 outer.", False),
    (SOLID, "2", "48 x 71 7/8 in", "Panel 4 (PANEL_4)", f"{PAIR} Stitch line 46 1/8 x 68 3/4. Seams 69 inner, 57 outer.", False),
    (SOLID, "2", "46 1/8 x 6 7/8 in", "Tip cap (TIP_CAP)", f"{PAIR} Stitch line 44 1/2 x 5 3/8. 57 around. Drawn square; shape it on the wing.", False),
    (SOLID, "8", "30 x 10 in", "Spoiler tube (SPOILER_TUBE)", "Wraps a 2 1/2 in pool noodle and sews down along its 1 in flange.", False),
    (SOLID, "20 yd", "60 in wide", "Total solid fabric, about", "Use cheap cloth for the practice cover. Cut small pieces from the offcuts.", False),
    (MESH, "2", "5 1/2 x 85 in", "Vent A (VENT_A)", f"{PAIR} Stitch line 4 x 82. Seams 82 inner, 82 outer.", False),
    (MESH, "2", "7 1/8 x 73 in", "Vent B (VENT_B)", f"{PAIR} Stitch line 5 1/8 x 69 7/8. Seams 70 inner, 69 outer.", False),
    (RED, "4", "3 x 24 in", "Warning streamer (WARNING_STREAMER)", "One at each wing root and tip.", False),
    (EXTRA, "16", None, "Bungees with plastic hooks, for the pair", "Each from a front hem loop to a back hem loop. Never bare metal hooks.", False),
]
P206B_CUT = [
    (SOLID, "2", "37 1/4 x 90 1/4 in", "Panel 1 (PANEL_1)", f"{PAIR} Stitch line 35 x 87 1/4. Seams 87 1/4 inner, 87 1/4 outer.", False),
    (SOLID, "2", "36 1/2 x 90 1/4 in", "Panel 2 (PANEL_2)", f"{PAIR} Stitch line 35 x 87 1/4. Seams 87 1/4 inner, 87 1/4 outer.", False),
    (SOLID, "2", "40 1/4 x 90 1/4 in", "Panel 3 (PANEL_3)", f"{PAIR} Stitch line 38 3/8 x 87 1/8. Seams 87 1/4 inner, 78 3/4 outer.", False),
    (SOLID, "2", "40 1/8 x 80 3/4 in", "Panel 4 (PANEL_4)", f"{PAIR} Stitch line 38 1/4 x 77 3/4. Seams 77 7/8 inner, 69 3/8 outer.", False),
    (SOLID, "2", "40 x 71 3/8 in", "Panel 5 (PANEL_5)", f"{PAIR} Stitch line 38 1/8 x 68 1/4. Seams 68 3/8 inner, 59 7/8 outer.", False),
    (SOLID, "2", "19 1/2 x 62 7/8 in", "Extension (EXTENSION)", f"{PAIR} Stitch line 18 x 59 7/8. Seams 59 7/8 inner, 59 7/8 outer. 18 in per side is a guess.", False),
    (SOLID, "2", "47 5/8 x 7 1/8 in", "Tip cap (TIP_CAP)", f"{PAIR} Stitch line 46 x 5 5/8. 59 7/8 around. Drawn square; shape it on the wing.", False),
    (SOLID, "12", "30 x 10 in", "Spoiler tube (SPOILER_TUBE)", "Wraps a 2 1/2 in pool noodle and sews down along its 1 in flange.", False),
    (SOLID, "28 yd", "60 in wide", "Total solid fabric, about", "Cheap cloth only. Do not cut cover fabric from this.", False),
    (MESH, "2", "5 1/2 x 90 1/4 in", "Vent A (VENT_A)", f"{PAIR} Stitch line 4 x 87 1/4. Seams 87 1/4 inner, 87 1/4 outer.", False),
    (MESH, "2", "7 1/8 x 81 3/4 in", "Vent B (VENT_B)", f"{PAIR} Stitch line 5 1/8 x 78 5/8. Seams 78 3/4 inner, 77 7/8 outer.", False),
    (MESH, "2", "6 7/8 x 72 3/8 in", "Vent C (VENT_C)", f"{PAIR} Stitch line 5 x 69 1/4. Seams 69 3/8 inner, 68 3/8 outer.", False),
    (RED, "4", "3 x 24 in", "Warning streamer (WARNING_STREAMER)", "One at each wing root and tip.", False),
    (SLICK, "8", "54 3/8 x 16 in", "Smooth strip (VG_STRIP)", "Sewn inside along the nose, so the cover slides over the vortex generators.", False),
    (EXTRA, "22", None, "Bungees with plastic hooks, for the pair", "Each from a front hem loop to a back hem loop. Never bare metal hooks.", False),
]

CLO = "Import into CLO3D"
CUT = "Cut"
SEW = "Sewing order"
WORKED = "Settings that worked January 2, 2027 (CLO3D 2026.2.234, set through CLO's import API, not the import window)"
SIZE = "Check the size"
SEGMENTS = "Know before sewing in CLO3D"


def cut_steps(guess_lines: list[str]) -> list[tuple]:
    return [
        *((CUT, None, 0, line, False) for line in guess_lines),
        (CUT, None, 0, "Cut sizes include seams and hems: seams 3/4 in; front, back and root hems 1 1/2 in.", False),
        (CUT, None, 0, "Every wing piece is drawn once, as the right wing seen from above with the outside of the fabric up. The nose is toward the top and the tip is to the right. Mirror each one for the left wing.", False),
        (CUT, None, 0, "Chalk out the shaped pieces from LAYOUT.pdf and cut by hand. Most pieces are too big for the 36 x 24 in laser bed the files assume.", False),
        (CUT, None, 0, "If you use the laser: cut SCALE_CHECK_4in_square.svg first and measure it. Red cuts, blue marks. Test a scrap of each fabric. LightBurn has not been tested yet.", False),
    ]


SEW_ENDING = [
    (SEW, None, 0, "Add the tip cap. It is drawn square and real tips are rounded or drooped, so shape it on the wing.", False),
    (SEW, None, 0, "Hem the front, back and root edges, 1 1/2 in.", False),
    (SEW, None, 0, "Add the loops and the red streamers last. Streamers go at each wing root and tip.", False),
    (SEW, None, 0, "Put a numbered tag on every piece.", False),
]

C150L_STEPS = [
    (CLO, None, 0, "Save any open work. Choose File > Import > DXF and open Cessna 150L practice cover, CLO3D, WING_COVER.dxf. Format AAMA, scale mm.", False),
    (CLO, WORKED, 0, "Scale 1.0 in mm, auto scale OFF.", False),
    (CLO, WORKED, 0, "Convert to seam allowance ON.", False),
    (CLO, WORKED, 0, "Include notches ON. Trace internal lines ON.", False),
    (CLO, WORKED, 0, "Swap cut and sew lines OFF.", False),
    (CLO, SIZE, 0, "Expect 9 pieces.", False),
    (CLO, SIZE, 0, "PANEL_1: cut line 996.95 x 2159.12 mm (39 1/4 x 85 in), stitch line 939.8 x 2082.9 mm (37 x 82 in). It measured this on import.", False),
    (CLO, SIZE, 0, "Joining seams from root to tip: 82, 82, 82, 70, 69 and 57 in. Each edge should match its neighbor.", False),
    (CLO, SIZE, 0, "If the size is wrong by 25.4 times, the scale setting is wrong, not the pattern.", False),
    (CLO, SEGMENTS, 0, "Each piece arrives once, for the right wing. Make the mirrored left-wing pieces and the extra copies by hand.", False),
    (CLO, SEGMENTS, 0, "Side edges arrive as many short straight segments, about 130 lines per panel. Fine for cutting, awkward for sewing in CLO3D.", False),
    (CLO, SEGMENTS, 0, "CLO 2026.1 and later locks the seam allowance that comes in with a DXF (Custom Seam Allowance). Unlock it before editing.", False),
    (CLO, "Drape it on the wing shape (not tested yet)", 0, "Import WING_FORM.obj in mm as an avatar. It came in at the right size and position: 4527.55 x 197.54 x 1625.6 mm. It has no flaps, strut, VGs or rounded tip.", False),
    (CLO, "Drape it on the wing shape (not tested yet)", 0, "Wrap the pattern over the top, pin the nose line to the front edge of the wing, and sew the panels from root to tip.", False),
    (CLO, "Drape it on the wing shape (not tested yet)", 0, "Check that the back edge folds under and the hem reaches back under the nose.", False),
    *cut_steps([
        "Use cheap cloth, not cover fabric. This cover checks the basic pattern on a stock wing.",
        "Guesses: the cover starts 24 in out from the middle of the aircraft, and how the taper splits between the front and back edges. The front-to-back sizes are published for the 152.",
    ]),
    (SEW, None, 0, "Join the panels and vents from root to tip, matching the nose notches: Panel 1, Vent A, Panel 2, Panel 3, Vent B, Panel 4.", False),
    (SEW, None, 0, "Sew on the spoiler tubes along the front.", False),
    *SEW_ENDING,
]

P206B_STEPS = [
    *cut_steps([
        "Do not cut cover fabric from this. Sew it in cheap cloth, trim it on the wing and correct the sizes.",
        "Measure the wing first. See Measure the aircraft.",
        "Guess: the cover starts 26 in out from the middle of the aircraft.",
        "Guess: how the taper splits between the front and back edges.",
        "Guess: the STOL cuff adds 3 in front to back. Kits differ.",
        "Guess: the extension is 18 in per side, drawn as a straight section outboard of the standard tip. Wipaire does not say whether its 18 in is per side.",
        "Borrowed: front-to-back sizes are from the 1975 Cessna 182, the 100 in taper point is from the 170B, and the wingspan is from a 206 manual newer than the P206B.",
        "The wing curve is drawn with no cuff. The real nose will differ.",
    ]),
    (CUT, None, 0, "The CLO3D file for this one has 13 pieces. It has not been opened in CLO3D yet. Use the settings in Cessna 150L practice wing cover.", False),
    (SEW, None, 0, "Join the panels and vents from root to tip, matching the nose notches: Panel 1, Vent A, Panel 2, Panel 3, Vent B, Panel 4, Vent C, Panel 5, Extension.", False),
    (SEW, None, 0, "Sew in the smooth strip: inside, from the nose back past the vortex generators.", False),
    (SEW, None, 1, "Keep it over the mesh at the nose, because mesh snags vortex generators.", False),
    (SEW, None, 0, "Sew on the spoiler tubes along the front.", False),
    *SEW_ENDING,
    (SEW, None, 0, "Fit it on the wing, trim it, and put the corrected sizes in the pattern maker.", False),
]

FIT = "Fit on the wing"
WEATHER = "Wind, snow and refreezing"
HEAT = "Cowl heat check"
SELL = "Before selling any"
WAITING = "Cowl and windscreen covers"
TEST_STEPS = [
    (FIT, None, 0, "Tie the aircraft down first.", False),
    (FIT, None, 0, "Fit each size on a real wing. Shape the tip cap there.", False),
    (FIT, None, 0, "Check that the back edge tucks under and the front wraps back under the nose, stopping short of the strut.", False),
    (FIT, None, 0, "Hook the bungees under the wing. Keep them gentle: tight covers have bent aileron edges.", False),
    (FIT, None, 0, "Check that the fuel vents are open and the pitot tube has its own flagged cover.", False),
    (FIT, None, 0, "On the P206B, check that the smooth strip slides over the vortex generators without snagging.", False),
    (FIT, None, 0, "Put it on and take it off ten times wearing gloves.", False),
    (FIT, None, 0, "Write down every correction, enter it in the pattern maker and download new files.", False),
    (WEATHER, None, 0, "Put a sample of each fabric outside overnight, folded and damp, before buying a roll.", True),
    (WEATHER, None, 0, "Leave the cover on through wind. Owners report that solid covers with no vents balloon. One maker recommends taking wing covers off above 35 mph.", True),
    (WEATHER, None, 0, "Leave it on through wet snow, then a thaw and refreeze. Check whether it freezes to the wing.", True),
    (WEATHER, None, 0, "Check for rubbed paint, snagged VGs and bent edges.", True),
    (WEATHER, None, 0, "Take the cover off and check the wing by hand for frost, snow and ice.", False),
    (HEAT, None, 0, "Waits for a cowl cover. Put it on only when the exhaust is cool. Keep fabric and insulation off the exhaust and heater outlet.", True),
    (HEAT, None, 0, "Check cover temperatures with a thermometer during a full preheat, and stay with the aircraft the whole time.", True),
    (SELL, None, 0, "Whether the covers are for sale: waiting on Shannon.", True),
    (SELL, None, 0, "Test them on real aircraft.", True),
    (SELL, None, 0, "Have an aircraft mechanic look over strap positions, vents and control surfaces.", True),
    (SELL, None, 0, "Ask an insurer about covering a product used on aircraft.", True),
    (WAITING, None, 0, "No patterns and no build steps yet. They wait for scans and measurements of each aircraft.", True),
]

# option value, label, tab description (text before ":" is the tab name), set-specific notes, cut list, steps.
# The page can only reach one set without a variant, so every set gets one. Steps None = no directions yet.
SETS = [
    ("1-MEASURE", "Measure the aircraft", "Measure the aircraft: what to measure and scan, in order",
     "Cowls and windscreens come first, because they have no patterns yet.", [], MEASURE_STEPS),
    ("2-C150L", "Cessna 150L practice wing cover", "Cessna 150L practice wing cover: stock wing, cheap cloth",
     "PRACTICE COVER. Sew it in cheap cloth. The wing has not been measured yet.", C150L_CUT, C150L_STEPS),
    ("3-P206B", "P206B fitting cloth", "P206B fitting cloth: not for cover fabric",
     "DO NOT CUT COVER FABRIC FROM THIS. Fitting cloth only: several sizes are guesses, listed under Cut.", P206B_CUT, P206B_STEPS),
    ("4-TEST", "Fit check and testing", "Fit check and testing: what to check before relying on a cover",
     "None of these checks has been done.", [], TEST_STEPS),
    ("5-U206F", "Cessna U206F (on hold)", "Cessna U206F: on hold until its extensions and STOL kit are known", "", [], None),
]

DEV_SUMMARY = f"""Wing covers, insulated cowl covers and windscreen covers for parked aircraft in Alaska, starting with Shannon's own Cessna 150L, P206B and U206F. On hold: wing patterns drafted for the 150L and P206B, nothing sewn or fitted.
Temporary code {CODE}, filed under Research & Development. No permanent HF- number, no price, not in the store.
It is a sewing product, so it is not in the Get Out Aviation or SkyForge aircraft records.
Safety: covers are for parked aircraft only. Bright fabric, red streamers, a numbered tag on every piece, and count them off before flight. A cover doesn't prove the wing is clean."""
DEV_DONE = """Wing patterns for the 150L (practice cover) and P206B (fitting cloth), a pattern maker for 11 models, and measuring sheets.
CLO3D import check January 2, 2027 (CLO3D 2026.2.234, HOODOO-BASE): the 150L wing cover came in at the right size, all 9 pieces and every joining seam match, and the plain wing shape came in right. Left-wing pieces and extra copies must be made by hand, and side edges arrive as short straight segments.
In Forge: product page with four draft Build Directions sets. Still untested: draping on the wing shape, the P206B file in CLO3D, LightBurn, sewing, fit, wind, snow, freezing."""
DEV_NEXT = f"""1. Shannon scans and measures the cowls and windscreens on the 150L and P206B, then the P206B wing, the U206F and the 150L wing.
2. Sew the 150L practice cover in cheap cloth, fit it and correct the sizes.
3. Enter the P206B sizes in the pattern maker and sew its fitting cloth.
4. Cowl and windscreen patterns, once the scans are in.
Questions for Shannon:
{QUESTION_LINES}
Files: {FOLDER}"""


def load_product(db) -> MfgProduct:
    product = db.scalar(select(MfgProduct).where(MfgProduct.code == CODE))
    if product is None:
        category = db.scalar(select(MfgProductCategory).where(MfgProductCategory.code == "RND"))
        product = create_product(db, {
            "category_id": category.id, "code": CODE, "name": "Aircraft Covers",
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
        if steps is None:
            print("variant only", sku)
            continue
        code = f"{sku}-BD"
        if db.scalar(select(MfgInstruction).where(MfgInstruction.code == code)) is not None:
            print("exists", code)
            continue
        ins = MfgInstruction(code=code, name=f"{label} (draft, not sewn or tested)", kind="assembly", product_id=product.id,
                             variant_id=variant.id, notes=f"{intro}\n\n{WARNINGS}\n\nFrom: {SOURCE}")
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
    item_id = dev.create(db, "forge", slug=DEV_SLUG, title="Aircraft covers project", area="Products",
                         summary=DEV_SUMMARY, done_text=DEV_DONE, next_text=DEV_NEXT,
                         links="\n".join([page, f"{page}?tab=directions", MAKER]),
                         status="Waiting on Shannon", user_name="Claude")
    today = db.execute(text("SELECT to_char(now() AT TIME ZONE 'America/Anchorage', 'YYYY-MM-DD HH24:MI')")).scalar()
    dev.comment(db, dev.item(db, "forge", item_id),
                f"Added {today} Alaska time: product {CODE} (Concept, on hold, no price, not in the store) and four draft "
                "Build Directions sets: measure the aircraft, Cessna 150L practice wing cover, P206B fitting cloth, fit "
                "check and testing. The U206F is listed as on hold. Cowl and windscreen covers have no build steps until "
                "they are scanned and measured.", None, "Claude", kind="claude")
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
