"""Load the aircraft covers: one product per cover type and aircraft series, accessories, and a project overview.

  python -m app.mfg.seeds.aircraft_cover_directions             load it
  python -m app.mfg.seeds.aircraft_cover_directions --dry-run   do the product and directions, then roll back
  python -m app.mfg.seeds.aircraft_cover_directions --undo      take it back out (add --dry-run to try that first)

Content comes only from AIRCRAFT_COVER_HANDOFF.md (2027-01-01), the plan, measuring sheets and cut lists in its zip,
the CLO3D import check of 2027-01-02, and Shannon's answers and the U206F fitting cloth pattern of 2027-01-02. Nothing
has been sewn or fitted. The codes are temporary on purpose: no permanent HF- number is allocated.

Layout Shannon approved 2027-01-02: variants are aircraft models only. STOL kit, wing extensions and vortex generators
are options. Accessories are their own products. RND-AIRCRAFT-COVERS is the internal overview and holds the two shared
direction sets. Internal reference notes, such as other makers' prices, are not in this file because the repository is public. Pass them
as JSON ({product code: text}) in COVER_REFERENCE_NOTES. Without it, what is already in Forge stays.
To add a series, add one row to SERIES (and its wing sets to WING_SETS once a pattern exists).

Safe to re-run. What is missing gets created. Text this script wrote earlier (see WRITTEN_BEFORE) is brought up to date;
text somebody changed by hand is left alone and reported. Changed directions are saved as a new draft revision, so the
old one is kept. No price, store listing or customer link is created, and every variant is inactive. Aircraft records in Get Out Aviation and
SkyForge are never touched: this is a sewing product.

--undo deletes only what this script made. It stops with an error, changing nothing, if files, orders, quotes, work
orders or stock have been attached since. The Dev Center item is marked Removed, which keeps its history.
"""

from __future__ import annotations

import hashlib
import json
import json
import os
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
from app.mfg.products import add_option, add_option_value, create_product, create_variant, set_organization_stage, update_product

CODE = "RND-AIRCRAFT-COVERS"
DEV_SLUG = "aircraft-covers-project"
SOURCE = "Aircraft cover handoff 2027-01-01, CLO3D import check 2027-01-02, Shannon's answers 2027-01-02"
UPDATE_ZIP = "Aircraft_covers_update_2027-01-02.zip"
FEEDER = "https://docs.lightburnsoftware.com/2.1/Reference/FeederSetup/"
SPORTSMAN = "https://www.seaplanesnorth.com/sportsman-stol/"
MAKER = "https://claude.ai/artifact/Snt52Bg2sTSoX7inda8aRv"
FLIGHTGEAR = "https://sourceforge.net/p/flightgear/fgaddon/HEAD/tree/trunk/Aircraft/"
FOLDER = r"Dropbox\Hoodoo Forge\Aircraft Covers"
ZIP = FOLDER + r"\Handoff\Aircraft_covers_handoff.zip"
CLO_FILE = r"C:\AI\Hoodoo-CLO3D\output\aircraft-covers\RND-AIRCRAFT-COVERS_C150L_IMPORT-CHECK.zprj"

DESCRIPTION = (
    "Internal overview of the aircraft covers project: wing, insulated cowl and windscreen covers for parked aircraft in "
    "Alaska. The covers themselves are separate products, one per cover type and aircraft series. This page holds the "
    "shared notes, the list of products, and the shared directions: Measure the aircraft, and Fit check and testing."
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
U206F_TABLE = {
    "Panel 1": "Cut 2, mirrored pair, solid: 37 1/4 x 89 1/8, stitch line 35 x 86 1/8, seams 86 1/8 / 86 1/8",
    "Vent A": "Cut 2, mirrored pair, mesh: 5 1/2 x 89 1/8, stitch line 4 x 86 1/8, seams 86 1/8 / 86 1/8",
    "Panel 2": "Cut 2, mirrored pair, solid: 36 1/2 x 89 1/8, stitch line 35 x 86 1/8, seams 86 1/8 / 86 1/8",
    "Panel 3": "Cut 2, mirrored pair, solid: 40 1/4 x 89 1/8, stitch line 38 3/8 x 86, seams 86 1/8 / 77 5/8",
    "Vent B": "Cut 2, mirrored pair, mesh: 7 1/8 x 80 5/8, stitch line 5 1/8 x 77 1/2, seams 77 5/8 / 76 3/4",
    "Panel 4": "Cut 2, mirrored pair, solid: 40 1/8 x 79 3/4, stitch line 38 1/4 x 76 5/8, seams 76 3/4 / 68 1/4",
    "Vent C": "Cut 2, mirrored pair, mesh: 6 7/8 x 71 1/8, stitch line 5 x 68, seams 68 1/4 / 67 1/4",
    "Panel 5": "Cut 2, mirrored pair, solid: 40 x 70 1/4, stitch line 38 1/8 x 67 1/8, seams 67 1/4 / 58 3/4",
    "Extension": "Cut 2, mirrored pair, solid: 19 1/2 x 61 3/4, stitch line 18 x 58 3/4, seams 58 3/4 / 58 3/4",
    "Tip cap": "Cut 2, mirrored pair, solid: 46 5/8 x 7, stitch line 45 x 5 1/2, 58 3/4 around",
    "Spoiler tube": "Cut 12, solid: 30 x 10",
    "Warning streamer": "Cut 4, hi-vis red nylon: 3 x 24",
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
        "Wingspan used": "439 in (36 ft 7 in) plus 18 in each side for the extensions (18 in per side confirmed by Shannon). From Cessna's 1969 to 1976 manual for the 206; the P206B is older than that",
        "Front to back, root / tip": "64 / 43 in from the 1975 Cessna 182, plus 3 in for the STOL cuff",
        "Taper starts": "100 in from the middle, from the 170B",
    },
    "Cessna U206F": {
        "Modifications": "Wipaire wing extensions, Sportsman STOL kit. Vortex generators: not known",
        "Status": "Fitting cloth ready, must be measured",
        "Wingspan used": "439 in (published, standard tips) plus 18 in each side for the extensions (18 in per side confirmed by Shannon). Stock with conical camber tips is 430 in",
        "Front to back, root / tip": "64 / 43 in from the 182, plus 2 in for the STOL cuff. A seller says the Sportsman adds about 2 in to the front edge",
        "Taper starts": "100 in from the middle, borrowed",
        "Nose": "Factory drooped front edge, which the draft doesn't show",
    },
    "Guesses in the drafts": {
        "Where the cover starts": "24 in from the middle on the 150L, 26 in on the P206B and U206F",
        "Taper": "How it splits between the front and back edges. Front edge set-back at the tip: 4 7/8 in on the 150L, 5 1/4 in on the 206s",
        "STOL cuff": "3 in on the P206B. The U206F's 2 in is from a seller, not measured",
        "Extension shape": "Drawn as a straight section. Measure the real ones",
        "Wing curve": "NACA 2412 with no cuff, for every model. The real noses on the 206s will differ",
    },
    "Wing cover design": {
        "Panels": "Run front to back: under the back edge, over the top, round the nose and about 12 in back underneath (14 in on the P206B and U206F)",
        "Vents": "Mesh, 4 in wide finished, between solid panels",
        "Spoiler tube": "Along the front, holds a pool noodle to spoil lift",
        "Bungees": "Plastic hooks, under the wing between loops on the front and back hems",
        "Smooth strip": "P206B only. Inside, from the nose back past the vortex generators",
        "Streamers": "Red, at each wing root and tip",
        "Tip cap": "Drawn square. Shape it on the wing",
        "Allowances": "Seams 3/4 in. Front, back and root hems 1 1/2 in",
    },
    "Laser": {
        "Bed": "1600 mm wide x 1000 mm long (63 x 39 3/8 in), automatic material feed. 60 in fabric fits across",
        "Fits on the bed": "Tip caps, spoiler tubes, streamers and smooth strips",
        "Longer than the bed": "Main panels, vents and the 206 extensions, about 62 to 90 in long: 2 to 3 bed lengths each",
        "Not tested": "Cutting one piece across feeds",
        "Machine": "80 W CO2 laser, Chinese made, Ruida controller, run with LightBurn. Auto feed works",
    },
    "Fabric": {
        "First covers": "Standard UV-rated fabric. Nothing has been bought",
        "Suggested": "WeatherMAX 80: solution-dyed polyester, 8 oz, 60 in wide, over 99% UV blocked, 10 year warranty (3 for two reds)",
        "Also sample": "Top Notch 9: 9 oz polyester, 60 in, about $21 a yard, 8 year warranty",
        "Later": "Dye sublimation. Test WeatherMAX 80 in white. Sunbrella is acrylic and can't be sublimated",
        "Printing limits": "Printer is 44 in wide, so printed panels stay at 42 1/2 in or less. The P206B and U206F panels already fit; the 150L set needs the print switch on. The 67 in rotary press takes complete rolls, so panel length is not a limit there",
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

FORGE = "https://forge.hoodooak.com/forge/products/"
OPTIONS = [
    ("STOL", "STOL kit", [("NONE", "None"), ("ROBERTSON", "Robertson"), ("SPORTSMAN", "Sportsman")]),
    ("EXT", "Wing extensions", [("NONE", "None"), ("WIPAIRE", "Wipaire, 18 in per side")]),
    ("VG", "Vortex generators", [("NO", "No"), ("YES", "Yes, adds the smooth strip")]),
    ("TIP", "Wingtips", [("STANDARD", "Standard"), ("DROOPED", "Drooped (conical camber)")]),
]
# One row per aircraft series: code, name, name in a sentence, models (code, label, wing status), Shannon's examples, wing notes, piece tables.
# The three cover products for the series are made from this row.
TIPS_ANSWER = "2027-01-02, Shannon: the 150L, P206B and U206F have standard wingtips, which is what the three patterns are drawn for."
SERIES = [
    {
        "code": "C150", "name": "Cessna 150/152", "a": "a parked Cessna 150 or 152",
        "models": [
            ("150-150K", "Cessna 150 to 150K (1959 to 1970)", "No wing pattern drafted. The 150L pattern is expected to fit with the right tip. Not confirmed on an aircraft."),
            ("150L", "Cessna 150L (1971 to 1974)", "Wing pattern drafted, as a practice cover. Not sewn."),
            ("150M", "Cessna 150M (1975 to 1977)", "No wing pattern drafted. The 150L pattern is expected to fit with the right tip. Not confirmed on an aircraft."),
            ("152", "Cessna 152 (1978 to 1985)", "No wing pattern drafted. The 150L draft borrows its front-to-back sizes from the 152."),
        ],
        "examples": ["Shannon's 150L: stock. No STOL kit, no extensions, no vortex generators."],
        "drafted": "150L with no STOL kit, no extensions, no vortex generators and standard tips",
        "tips": TIPS_ANSWER,
        "changes": {
            "WING": [
                "No source found shows a change to the main wing panel, so one pattern is expected to fit every year with the right tip. NOT confirmed on an aircraft.",
                "Standard tips: 32 ft 8 1/2 in span. The 150L draft uses these.",
                "Drooped tips: 33 ft 2 in span, or 33 ft 4 in with strobes. Standard on the 1970 Commuter, optional otherwise, and in the 1979 Cessna 152 manual drawing.",
                "The 1959 to 1961 150 and 150A have older metal tips. Fiberglass tips came in 1962 and added about 2 in of span. Measure a metal-tip wing before offering one.",
            ],
            "COWL": [
                "Three groups expected. Measure one cowl from each.",
                "1959 to 1970, 150 to 150K: landing light in the wing. Spinner changed in 1962, 1966 and during 1970.",
                "1971 to 1977, 150L and 150M: nose cap reshaped, propeller moved 3 in forward and landing light moved to the nose cowl in 1971. Optional dual lights from 1974.",
                "1978 to 1985, 152: different engine (O-235) and a narrower cowl. One-piece nose in 1978, split nose from 1979. Landing light back in the wing from 1984.",
            ],
            "WINDSCREEN": [
                "No source found shows a change to the windscreen itself. Not confirmed on an aircraft.",
                "Skylights: standard on the 1970 Aerobat, optional on others.",
                "The wraparound rear window (Omni-Vision) came in 1964.",
            ],
            "TAIL": [
                "1959 to 1963 may need its own tail cover: balance horns were added to the elevator and rudder in 1964.",
                "Fin swept back in 1966, and made 6 in taller in 1975.",
                "Fin and stabilizer attachment changed in 1981.",
                "Measure a 1963 or earlier tail and a later one.",
            ],
        },
        "sources": [
            "Cessna Pilots Association model history: http://www.aeroelectric.com/Reference_Docs/Cessna/cessna-misc/C150_ModelHistory_from_CPA.pdf",
            "https://cessna150152club.org/cessna-150-models/",
            "https://en.wikipedia.org/wiki/Cessna_150",
            "https://en.wikipedia.org/wiki/Cessna_152",
            "Cessna 152 manual, 1979",
        ],
        "straps": "16 for a pair of 150L covers",
        "tables": {"Cessna 150L practice cover pieces (inches; seams are inner / outer stitched edge)": C150L_TABLE},
    },
    {
        "code": "C206", "name": "Cessna 205/206/207", "a": "a parked Cessna 205, 206 or 207",
        "models": [
            ("205", "205, 205A (1963 to 1964)", "No wing pattern drafted. Plain front edge."),
            ("206-64-65", "206, U206, P206 (1964 to 1965)", "No wing pattern drafted. Plain front edge."),
            ("P206B", "U206A/B, P206A/B (1966 to 1967)", "Fitting cloth drafted for Shannon's P206B. Not for cover fabric; the wing must be measured."),
            ("206-68-69", "U206C/D, P206C/D (1968 to 1969)", "No wing pattern drafted. Plain front edge."),
            ("206-70-71", "U206E, P206E (1970 to 1971)", "No wing pattern drafted. Plain front edge."),
            ("U206F", "U206F, U206G (1972 to 1986)", "Fitting cloth drafted for Shannon's U206F. Not for cover fabric; the wing must be measured."),
            ("206H", "206H, T206H (1998 and newer)", "No wing pattern drafted. Front edge expected to match the U206G."),
            ("207", "207, 207A (1969 to 1984)", "In the pattern maker. No file made. Plain front edge."),
        ],
        "examples": [
            "Shannon's P206B: Robertson STOL kit, Wipaire extensions, vortex generators.",
            "Shannon's U206F: Sportsman STOL kit, Wipaire extensions. Vortex generators: not known.",
        ],
        "drafted": "P206B with Robertson, Wipaire extensions and vortex generators; U206F with Sportsman, Wipaire extensions and no vortex generators; both with standard tips",
        "tips": TIPS_ANSWER,
        "changes": {
            "WING": [
                "Turbo versions (TU206, TP206, T206, T207) belong in the same year groups.",
                "Two wing shapes. Plain front edge: 205, every 206 through 1971, and the 207. Factory cuffed front edge, called Camber-Lift: U206F and U206G from 1972, and the 206H is expected to match them.",
                "Replacement wingtip kits split the same way: 205, 206 through 1971 and 207 take one style, 206 from 1972 takes another.",
                "Span with standard tips: 36 ft 7 in (439 in). Add 2 in for strobe lights. Both fitting cloths use 439 in plus the extensions.",
                "Span with drooped (conical camber) tips: 35 ft 10 in (430 in). On this series the drooped tip is SHORTER than standard, the opposite of the Cessna 150/152.",
                "Sources disagree on when the U206F started: most say 1972, one table says 1974. Check the front edge of the wing, not just the year.",
            ],
            "COWL": [
                "Four shapes expected. Measure one of each.",
                "205, and 206 models through 1969: chin sticks out. One source says the 206 chin was already smoother than the 205's, so compare them.",
                "1970 to 1986: redesigned cowl with a smooth chin. Landing and taxi lights moved into the nose in 1972, so 1970 to 1971 may need a different cover from 1972 on.",
                "206H: different engine (Lycoming), so expect its own shape.",
                "207: nose is 18 in longer, with a baggage bay.",
                "Turbo cowls may differ. Another maker sells separate turbo and non-turbo covers for the 205. Measure both.",
            ],
            "WINDSCREEN": [
                "Three windscreens, going by one maker's part numbers.",
                "First: the 205, the 206 through serial U206-0437 (1965), and the 1965 P206. The parts list prints that last one as P20, serial 0001 to 0160, which matches the 1965 P206.",
                "Second: U206-0438 and up, and P206-0161 and up (1966 on).",
                "Third: the 207.",
                "The 206H isn't listed. Measure it.",
            ],
            "TAIL": [
                "1964 to 1967: narrower horizontal tail. From 1968: larger, 13 ft across. The 13 ft size is in the 1969 to 1976 service manual.",
                "The 206 tail is reported to be larger than the 205's.",
                "The 1969 floatplane version has a larger fin and rudder.",
                "One owner reports another change in 1977 or 1978. Not confirmed.",
            ],
        },
        "sources": [
            "Cessna 206 service manual, 1969 to 1976: https://uniklmiatamm.weebly.com/uploads/3/9/6/2/39623959/cessna_part_1.pdf",
            "Windscreen part numbers: https://www.aircraftspruce.com/pdf/2027Individual/Cat270200.pdf",
            "Wingtip kits: https://www.aircraftspruce.com/catalog/pdf/WINGTIPS219-1-2.pdf",
            "https://en.wikipedia.org/wiki/Cessna_206",
            "https://seabee.info/noah/cessna_206.htm",
            "Not re-checked when this was loaded, the site blocked it: https://www.aviation.govt.nz/assets/aircraft/type-acceptance-reports/Cessna_206_Series.pdf",
            "Not re-checked, same reason: https://www.flyhpa.com/cessna-206-history-model-205-to-turbo-stationair/",
            "Not re-checked, same reason: https://backcountrypilot.org/forum/what-are-the-best-years-of-206-s-and-why-9734",
        ],
        "straps": "22 for a pair of P206B or U206F covers",
        "tables": {
            "P206B fitting cloth pieces: not for cover fabric (inches; seams are inner / outer stitched edge)": P206B_TABLE,
            "U206F fitting cloth pieces: not for cover fabric (inches; seams are inner / outer stitched edge)": U206F_TABLE,
        },
    },
]
NEXT_SERIES = "Cessna 170, 172, 180/185 and 182; Piper PA-12, PA-14 and PA-18"
# Colors are one shared list in Forge > Shop Guide, so these products have no COLOR option of their own.
COLOR_NOTE = ("Colors come from Forge > Shop Guide (2027-01-02). Planned fabric, not bought or tested: wing and tail 210 denier urethane-coated nylon, "
              "cowl and windscreen WeatherMAX 80. Colors to be confirmed against samples.")
NO_YES = [("NO", "No"), ("YES", "Yes")]
COVER_OPTIONS = {
    "WING": OPTIONS,
    "COWL": [("EXHAUST", "Extended exhaust sleeve", NO_YES), ("SKI", "Ski openings", NO_YES), ("PREHEAT", "Preheat opening", NO_YES)],
    "WINDSCREEN": [("SKYLIGHT", "Skylight cover", NO_YES)],
    "TAIL": [],
}
# cover code, product name ending, store group, customer description ({a} = the aircraft)
COVERS = [
    ("WING", "Wing Covers", "Wing Covers",
     "Wing covers for {a}, with mesh vents between solid fabric panels. Tie-down straps and red warning streamers come with "
     "every set. For parked aircraft only: take every piece off and count them before flight, and check the wing by hand for "
     "frost, snow and ice. Still being designed and tested."),
    ("COWL", "Cowl Cover", "Cowl Covers",
     "Insulated engine cowl cover for {a}. For parked aircraft only: put it on once the exhaust is cool, and take it off and "
     "count every piece before flight. Still being designed; there is no pattern yet."),
    ("WINDSCREEN", "Windscreen Cover", "Windscreen Covers",
     "Windscreen cover for {a}. For parked aircraft only: take it off and count every piece before flight. Still being "
     "designed; there is no pattern yet."),
    ("TAIL", "Tail Covers", "Tail Covers",
     "Tail covers for {a}. For parked aircraft only: take every piece off and count them before flight, and check the tail by "
     "hand for frost, snow and ice. Still being designed; there is no pattern yet."),
]
# Covers that fit by size, not by aircraft series. Code, name, cover type, description, option name, variants, internal notes, guide.
TO_CONFIRM = "The sizes listed come from another maker's range. To be confirmed by Shannon."
EXTRAS = [
    ("RND-SPOILER-STRIPS", "Wing Spoiler Strips", "Spoiler Strips",
     "Spoiler strips for the wings of a parked aircraft, used in place of full wing covers. They do not keep frost, snow or ice off. "
     "Take them off, count them, and clear the whole wing by hand before flight. Still being designed.",
     "", [],
     ["Shannon asked for these on 2027-01-02.", "Used on a bare wing instead of a full cover.", "They don't keep frost, snow or ice off the wing.",
      "A red streamer comes with every set. It is a safety item, not optional.",
      "Measure several wings before saying one size fits them all."], "SPOILER"),
    ("RND-SPINNER-COVER", "Spinner Cover", "Spinner Covers",
     "Spinner cover for a parked aircraft with a 2-blade or 3-blade propeller. Take it off and count it before flight, and never "
     "start the engine with it on. Still being designed.",
     "Propeller", [("2-BLADE", "2-blade propeller"), ("3-BLADE", "3-blade propeller")],
     [TO_CONFIRM], "PROP"),
    ("RND-PROP-COVERS", "Propeller Blade Covers", "Propeller Covers",
     "Covers for the propeller blades of a parked aircraft, sold per blade. Take them off and count them before flight, and never "
     "start the engine with them on. Still being designed.",
     "Type", [("INSULATED", "Insulated"), ("PLAIN", "Not insulated")],
     ["Sold per blade.", "The two types come from another maker's range. To be confirmed by Shannon."], "PROP"),
    ("RND-TIRE-COVERS", "Tire Covers", "Tire Covers",
     "Tire covers for a parked aircraft. Take them off and count them before flight. Still being designed.",
     "Tire size", [("850-6", "8.50-6"), ("26-31", "26 to 31 in"), ("35", "35 in")],
     [TO_CONFIRM], "TIRE"),
    ("RND-FLOAT-COVERS", "Float Covers", "Float Covers",
     "Covers for the floats of a parked aircraft. Take them off and count them before flight. Still being designed.",
     "Float size", [("3400", "Floats up to 3,400 lb"), ("5000", "Floats 3,500 to 5,000 lb")],
     ["Shannon asked for these on 2027-01-02.", TO_CONFIRM], "FLOAT"),
]
ACCESSORIES = [
    ("RND-COVER-STRAPS", "Cover Tie-Down Straps",
     "Spare bungee straps with plastic hooks for aircraft wing covers. Straps come with every wing cover; these are spares or extras.",
     ["Straps come with every wing cover. This product is for spares and extras.",
      "Plastic hooks only, never bare metal.",
      "How many a pair of wing covers uses: 16 on the 150L, 22 on the P206B or U206F.",
      "Each runs under the wing from a front hem loop to a back hem loop. Keep them gentle on ailerons and flaps.",
      "Length, stretch and supplier are not chosen yet."],
     {"Hooks": "Plastic, never bare metal", "Per pair of wing covers": "16 on the 150L, 22 on the P206B or U206F"}),
    ("RND-COVER-BAG", "Cover Storage Bag",
     "Storage bag for aircraft covers. Still being designed.",
     ["NO DESIGN YET. No size, fabric or pattern has been chosen.",
      "Count every cover piece back into the bag before flight."],
     {"Design": "No design yet"}),
    ("RND-COVER-STREAMERS", "Warning Streamers",
     "Spare red warning streamers for aircraft covers, cut 3 x 24 in from hi-vis red nylon. Streamers come with every wing cover; these are spares or extras.",
     ["SAFETY ITEM, NOT OPTIONAL. Streamers come with every wing cover. This product is for spares and extras.",
      "Cut 3 x 24 in, hi-vis red nylon. A pair of wing covers uses 4, one at each wing root and tip.",
      "They make a cover hard to miss on preflight. Replace a faded or missing one before using the cover."],
     {"Size": "3 x 24 in (76 x 610 mm)", "Fabric": "Hi-vis red nylon", "Per pair of wing covers": "4"}),
    ("RND-COWL-PLUGS", "Cowl Plugs",
     "Plugs for the cowl openings of a parked aircraft, with a red streamer and a numbered tag. Remove and count them before flight. Still being designed.",
     ["NO DESIGN YET. They wait for cowl scans and measurements.",
      "Every plug needs a red streamer and a numbered tag.",
      "Remove and count them before flight. The plan cites an RV-8 accident from cowl plugs left in: "
      "https://generalaviationnews.com/2019/09/18/failure-to-remove-engine-cowl-plugs-results-in-crash"],
     {"Design": "No design yet", "Every plug": "Red streamer and numbered tag"}),
]


def cover_code(cover: str, series: dict) -> str:
    return f"RND-{cover}-COVER-{series['code']}"


def product_lines() -> str:
    lines = []
    for series in SERIES:
        lines.append(f"{series['name']} (" + ", ".join(m[1].replace("Cessna ", "") for m in series["models"]) + ")")
        lines += [f"- {ending}: {FORGE}{cover_code(cover, series)}" for cover, ending, *_ in COVERS]
    lines.append("Extras, by size")
    lines += [f"- {extra[1]}: {FORGE}{extra[0]}" for extra in EXTRAS]
    lines.append("Accessories")
    lines += [f"- {name}: {FORGE}{code}" for code, name, *_ in ACCESSORIES]
    return "\n".join(lines)


PRODUCT_LINES = product_lines()
OPTION_EFFECT = {
    "STOL kit": "Changes the size of EVERY panel. Each STOL kit needs its own pattern set from the pattern maker",
    "Wing extensions": "Adds an extension panel on each side",
    "Vortex generators": "Adds the smooth strip inside the nose",
    "Wingtips": "Changes the span and the tip cap. The drooped tip needs its own tip piece, which isn't drawn yet",
}
SPECIFICATIONS["Products"] = {
    f"{s['name']}": ", ".join(cover_code(c[0], s) for c in COVERS) for s in SERIES
} | {"Extras": ", ".join(e[0] for e in EXTRAS), "Accessories": ", ".join(a[0] for a in ACCESSORIES), "Next, once measured": NEXT_SERIES}

OPEN_WORK = [
    "Cowl and windscreen scans and measurements.",
    "P206B and U206F wing measurements.",
    "150L wing sizes: front to back at root and tip, where the taper starts, front edge set-back.",
    "Cessna 150/152 cowls: one from each group, 1959 to 1970, 1971 to 1977, and 1978 to 1985.",
    "Cessna 150/152 tails: one from 1963 or earlier and one later. Also a 1959 to 1961 metal wingtip and a drooped wingtip.",
    "Cessna 205/206/207 cowls: a 205 or 206 through 1969, a 1970 to 1971, a 1972 to 1986, a 206H and a 207. Turbo and non-turbo where both exist.",
    "Cessna 205/206/207 tails: a 205, a 206 from 1964 to 1967, and one from 1968 or later. Also a 1965 P206 and a 206H windscreen.",
]
OPEN_LINES = "\n".join(f"- {q}" for q in OPEN_WORK)
QUESTIONS = [
    "Does the U206F have vortex generators?",
    "Cowl covers: are the exhaust and preheat openings standard, or extras the customer picks?",
    "Red tabs on left covers and green on right, to match the navigation lights: yes or no?",
    "Spinner, propeller and tire covers: does Shannon want to make these, and which first?",
    "Can the laser cut one piece across feeds? Cut one long piece in scrap and check that the joins line up.",
]
QUESTION_LINES = "\n".join(f"- {q}" for q in QUESTIONS)

NOTES = f"""THE PRODUCTS
{PRODUCT_LINES}
Next, once measured: {NEXT_SERIES}. No products made for these yet.

HOW THEY ARE SET UP
- One product per cover type and aircraft series. Variants are aircraft models only.
- On wing covers, the STOL kit, wing extensions, vortex generators and wingtips are options.
- On cowl covers, the exhaust sleeve, ski openings and preheat opening are options. On windscreen covers, the skylight cover is.
- Spoiler strips and float, spinner, propeller and tire covers are one product each, grouped as extras. Their sizes are to be confirmed by Shannon.
- A STOL kit changes the size of every panel, so each STOL kit needs its own pattern set. Extensions add a panel. Vortex generators add the smooth strip.
- Accessories are their own products.

HOW CUSTOMERS WILL SHOP (Shannon, 2027-01-02)
- Cover type, then series, then model, then base price, then colors and options, with a 3D view.
- Customers should see as few products as possible: Wing, Cowl, Windscreen and Tail Covers, with Spoiler Strips and Float, Spinner, Propeller and Tire Covers grouped as extras. Accessories are offered with a cover, not beside it.
- Each model has its own base price. Options add to it. Starting prices are in each product's store listing, and accessories have none yet.
- Colors are one shared list in Forge > Shop Guide, not an option on each product.
- The store can't do all of this yet, and the covers are not in the store.
- 3D view: a 150L demo is in the handoff, folder "5 Configurator 150L". Its airplane model is GPL v2, so a public page must credit the authors and offer the model files.

AIRCRAFT STATUS
- Cessna 150L: stock. Practice cover ready to sew in cheap cloth. Wingspan used 392 1/2 in; front to back 64 in at the root, 44 1/2 in at the tip.
- Cessna P206B: Robertson STOL kit, Micro VGs, Wipaire wing extensions. Fitting cloth ready; the wing must be measured first. Wingspan used 439 in plus 18 in each side; front to back 64 / 43 in plus 3 in for the STOL cuff.
- Cessna U206F: Wipaire wing extensions, Sportsman STOL kit. Fitting cloth ready; the wing must be measured first. Wingspan used 439 in plus 18 in each side; front to back 64 / 43 in plus 2 in for the STOL cuff. It has a factory drooped front edge, so check the nose. Whether it has vortex generators is not known.
- Wipaire extensions are 18 in on each side, confirmed by Shannon. Still measure the real ones, because the pattern draws them as a straight section.
- After these: Cessna 150 through 207, Piper PA-12 and PA-14, and other common Alaska tailwheel aircraft.

DONE
- Wing cover patterns drafted for the 150L, P206B and U206F, and an adjustable pattern maker for 11 models.
- Software checks of 652 pieces: outlines, seam allowance, matching seams, panel width and DXF size.
- U206F fitting cloth pattern, January 2, 2027: software checks on its outline and seams passed. Not measured and not opened in CLO3D.
- CLO3D import check, January 2, 2027, CLO3D 2026.2.234 on HOODOO-BASE: the 150L wing cover came in at the right size. All 9 pieces and every joining seam match. The plain wing shape came in right too. Settings are in the Cessna 150/152 Wing Covers directions.

NEXT
1. Scan and measure the cowls and windscreens on the 150L and P206B, then the P206B and U206F wings. Order is in Build Directions, Measure the aircraft.
2. Sew the 150L practice cover in cheap cloth, fit it on the wing and correct the sizes.
3. Enter the P206B and U206F sizes in the pattern maker and sew their fitting cloths.

STILL NEEDED
{OPEN_LINES}

OPEN QUESTIONS
{QUESTION_LINES}

SELLING
- Shannon will sell these covers. Starting prices are set, not checked against cost yet. They are not in the store.
- Before any sale: test on real aircraft, have an aircraft mechanic look them over, and ask an insurer.

LASER
- 80 W CO2 laser, Chinese made, Ruida controller, run with LightBurn. Shannon says the auto feed works great. No power or speed settings have been tested.
- Bed 1600 mm wide x 1000 mm long (63 x 39 3/8 in) with automatic material feed. 60 in fabric fits across it.
- Tip caps, spoiler tubes, streamers and smooth strips fit on the bed. Main panels, vents and the 206 extensions are about 62 to 90 in long, so 2 to 3 bed lengths each.
- LightBurn's Feeder Setup supports Ruida controllers, and describes feeding between repeats of a job. It does not say one piece can be cut across feeds: {FEEDER}
- So cut one long piece in scrap and check the joins before relying on it. Otherwise chalk out from LAYOUT.pdf and cut by hand.

COWL AND WINDSCREEN COVERS
- No patterns and no build steps yet. They wait for scans and measurements.

FABRIC
- Decided: the first covers use standard fabric, and it must be UV rated. Dye sublimation comes later.
- The 67 in rotary press takes complete rolls, so panel length is not a limit there. The 44 in printer still limits printed panels to 42 1/2 in wide.
- Suggested, not bought: WeatherMAX 80, 60 in wide. Top Notch 9 is also worth a sample.
- Freezing: owners report wet covers refreezing to the wing, coated nylon worst. No freeze tests were found for these fabrics.

WHERE THE FILES ARE
- Everything except the January 2 update: {FOLDER}
- January 2 update (U206F pattern, updated patterns and pattern maker): {UPDATE_ZIP}, in Claude's SkyForge project files under aircraft-covers. NOT in Dropbox yet. The 150L and P206B pattern shapes did not change.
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
- Draping or simulating on the wing shape, the P206B and U206F files in CLO3D, LightBurn, sewing, fit, wind, snow, freezing, and rubbing on paint and VGs."""

WARNINGS = """DRAFT: NOT SEWN OR TESTED.

SAFETY
- Bright covers, red streamers and a numbered tag on every piece. Count them off the aircraft before flight.
- A cover doesn't prove the wing is clean. Check by hand and remove all frost, snow and ice.
- Put the cowl cover on only when the exhaust is cool. Stay with the aircraft while preheating.
- Never seal the fuel vents. The pitot tube needs its own flagged cover.
- Keep bungees gentle on ailerons and flaps.
- One maker recommends taking wing covers off above 35 mph. Tie the aircraft down first.
- Never laser vinyl or PVC."""

SAFETY = WARNINGS.split("\n\n", 1)[1]


def shared_links(overview_id) -> str:
    page = f"{FORGE}{overview_id}?tab=directions&v={CODE}"
    return (f"SHARED DIRECTIONS, on the project overview\n- Measure the aircraft: {page}-1-MEASURE\n"
            f"- Fit check and testing: {page}-4-TEST")


def care_link(overview_id) -> str:
    return f"- Before every flight, and care for all covers: {FORGE}{overview_id}?tab=directions&v={CODE}-6-CARE"


TABS = ("OPEN QUESTION: LEFT AND RIGHT TABS\n- Idea, not decided: red tabs on left covers and green tabs on right covers, matching the "
        "navigation lights. The draft install guide assumes it.\n- The warning streamers stay red on both sides.")


def cover_notes(cover: str, series: dict, overview_id) -> str:
    models = "\n".join(f"- {label}: " + (status if cover == "WING" else "No pattern until it is scanned and measured.")
                       for _, label, status in series["models"])
    parts = [f"MODELS\n{models}", "COLORS AND FABRIC\n- " + COLOR_NOTE]
    if cover == "WING":
        parts.append("OPTIONS\n" + "\n".join(f"- {name}: " + " / ".join(v[1] for v in values) for _, name, values in OPTIONS))
        parts.append("WHAT EACH OPTION DOES TO THE PATTERN\n" + "\n".join(f"- {k}: {v}." for k, v in OPTION_EFFECT.items())
                     + f"\n- Drafted so far: {series['drafted']}. No other combination has a pattern.")
        parts.append("EXAMPLES\n" + "\n".join(f"- {e}" for e in series["examples"]))
        parts.append(f"COMES WITH EVERY SET\n- Red warning streamers, 4 for the pair. They are a safety item, not optional.\n"
                     f"- Tie-down straps, plastic hooks: {series['straps']}.")
        parts.append("STYLE\n- Our standard is solid panels with mesh vents and spoilers. Other makers also sell solid and all-mesh covers.")
    else:
        named = "\n".join(f"- {name}: " + " / ".join(v[1] for v in values) for _, name, values in COVER_OPTIONS[cover])
        parts.append("OPTIONS\n" + named if named else "OPTIONS\n- None yet.")
        if cover == "COWL":
            parts.append("OPEN QUESTION: STANDARD OR EXTRA\n- The plan already has exhaust and preheat openings in the design. Shannon needs to "
                         "decide whether those two are standard or extras the customer picks.")
        parts.append("WAITING FOR\n- Scans and measurements. " + (
            "Plan: WeatherMAX shell, Thinsulate-type insulation, soft nylon lining, heat-resistant fabric around the exhaust and preheat openings. Not tested."
            if cover == "COWL" else
            "No size, fabric or pattern has been chosen." if cover == "TAIL" else
            "Plan: breathable shell such as Sunbrella with a satin or microfiber lining. Vinyl and laminated nylon can craze the plastic. Not tested."))
    if cover == "WING":
        parts.append("WINGTIPS\n- " + series["tips"])
    if series["changes"].get(cover):
        parts.append("MODEL CHANGES, from published sources, not checked on an aircraft\n" + "\n".join(f"- {x}" for x in series["changes"][cover])
                     + "\nSources:\n" + "\n".join(f"- {x}" for x in series["sources"]))
    if cover in ("WING", "TAIL"):
        parts.append(TABS)
    parts += [SAFETY, shared_links(overview_id) + "\n" + care_link(overview_id),
              "STATUS\n- Nothing has been sewn or fitted. Starting price set, not checked against cost yet. Not in the store.\n"
              "- Before any sale: test on real aircraft, have an aircraft mechanic look it over, and ask an insurer.\n"
              f"- Project overview, files and fabric notes: {FORGE}{CODE}"]
    return "\n\n".join(parts)


def cover_specs(cover: str, series: dict) -> dict:
    specs = {"Cover type": dict((c[0], c[2]) for c in COVERS)[cover], "Store group": "Main covers", "Series": series["name"],
             "Model names for customers": {code: label for code, label, _ in series["models"]},
             "Base price": "In the store listing",
             "Colors": "From Forge > Shop Guide",
             "Accessories offered with it": ", ".join(a[1] for a in ACCESSORIES),
             "Models": {label: status if cover == "WING" else "No pattern yet" for _, label, status in series["models"]}}
    if series["changes"].get(cover):
        specs["Model changes, not checked on an aircraft"] = " ".join(series["changes"][cover])
    if COVER_OPTIONS[cover]:
        specs["Options"] = {name: " / ".join(v[1] for v in values) for _, name, values in COVER_OPTIONS[cover]}
    if cover == "WING":
        specs["What each option does to the pattern"] = OPTION_EFFECT
        specs["Drafted so far"] = series["drafted"]
        specs["Comes with every set"] = f"4 red warning streamers; tie-down straps, {series['straps']}"
        specs.update(series["tables"])
    return specs


def extra_notes(extra: tuple, overview_id) -> str:
    _, _, _, _, option, variants, facts, kind = extra
    return "\n\n".join([
        "NO DESIGN YET, NEEDS MEASURING\n" + "\n".join(f"- {x}" for x in facts),
        *([f"{option.upper()}\n" + "\n".join(f"- {label}: no pattern yet." for _, label in variants)] if variants else []),
        "COLORS AND FABRIC\n- " + (COLOR_NOTE if kind == "SPOILER" else "Colors come from Forge > Shop Guide."),
        "OPTIONS\n- None yet.", SAFETY, shared_links(overview_id) + "\n" + care_link(overview_id),
        f"STATUS\n- Nothing has been made or tested. Starting price set, not checked against cost yet. Not in the store.\n- Project overview: {FORGE}{CODE}"])


def extra_specs(extra: tuple) -> dict:
    _, _, kind, _, option, variants, _, _ = extra
    return {"Cover type": kind, "Store group": "Extras", "Series": "Fits by size, not by aircraft series" if variants else "To be decided after measuring several wings",
            **({"Model names for customers": dict(variants), "Picked by": option} if variants else {}),
            "Base price": "In the store listing",
            "Colors": "From Forge > Shop Guide", "Design": "No design yet, needs measuring"}


# Steps: (section, group heading, depth, text, pending)
# The page numbers the steps itself (depth 0 = 1, 2, 3; depth 1 = a, b), so the text carries no numbers.
READY = "Before you start"
COWLS = "First: cowls and windscreens, 150L and P206B"
WING206 = "Second: P206B wing"
U206 = "Third: U206F wing"
WING150 = "Fourth: 150L wing"
BED = "Fifth: laser"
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
    (WING206, None, 0, "Wingtip and extension: from the joint to the very end. Scan each wingtip in its own file. The Wipaire extensions are 18 in per side; measure the real ones, because the pattern draws them as a straight section.", False),
    (WING206, None, 0, "STOL cuff: how far it adds to the front edge, and how far back it runs.", False),
    (WING206, None, 0, "Vortex generators: first and last, out from the middle, and distance back from the nose.", False),
    (WING206, None, 0, "Stall fences: out from the middle, back from the nose, length and height.", False),
    (WING206, None, 0, "Front to back at the root, and where the metal wing meets the tip, straight lines.", False),
    (WING206, None, 0, "From the middle of the cabin roof: to where the taper starts, to where the cover can start, and to the tip joint without the extension.", False),
    (WING206, None, 0, "String along the straight front edge: the gap back to the front edge at the tip.", False),
    (WING206, None, 0, "Nose to the front of the strut, under the wing. The wrap must stop short of this.", False),
    (WING206, None, 0, "Around the wing at the root and the tip: back edge, over the top, nose, to the front of the strut.", False),
    (WING206, None, 0, "Fuel caps, fuel vent, pitot tube, stall warning, aerials and lights: how far out, how far back, which side.", False),
    (U206, None, 0, "Measure it the same way as the P206B, and take photos.", False),
    (U206, None, 0, "Wipaire extensions: 18 in per side. Measure the real ones, because the pattern draws them as a straight section.", False),
    (U206, None, 0, f"Sportsman STOL cuff: how far it adds to the front edge, and how far back it runs. Measure this before cutting cover fabric. A seller says about 2 in: {SPORTSMAN}", False),
    (U206, None, 0, "Check the shape of the nose. It has a factory drooped front edge, which the draft does not show.", False),
    (U206, None, 0, "Does it have vortex generators? If so, measure the row. Waiting on Shannon.", True),
    (WING150, None, 0, "Front to back at the root and tip, where the taper starts, and the front edge set-back. Measure them the same way as the P206B.", False),
    (WING150, None, 0, "Fuel caps, fuel vent, pitot tube, stall warning and aerials: where they are.", False),
    (BED, None, 0, "Bed size is known: 1600 mm wide x 1000 mm long (63 x 39 3/8 in), with automatic material feed.", False),
    (BED, None, 0, "Cut one long piece in scrap across feeds and check that the joins line up. Not done yet.", True),
    (BED, None, 1, f"LightBurn describes feeding between repeats of a job on Ruida and Trocen controllers. It does not say one piece can be cut across feeds: {FEEDER}", False),
    (BED, None, 0, "The laser is an 80 W CO2, Chinese made, with a Ruida controller, run with LightBurn. Shannon says the auto feed works great. No power or speed settings have been tested.", False),
    (ENTER, None, 0, f"On a computer, open Wing_cover_pattern_maker.html in a browser (in the handoff zip, 2 Pattern maker), or the online copy: {MAKER}", False),
    (ENTER, None, 0, "Pick the model and type in the tail number or a name.", False),
    (ENTER, None, 0, "Switch on what the aircraft has: STOL kit, wing extensions, vortex generators, fuel cap, stall fence, aerial or light, pitot tube, stall warning, fuel vent.", False),
    (ENTER, None, 0, "Type in the measured sizes. Distances out are from the middle of the cabin roof.", False),
    (ENTER, None, 1, "Wingspan without extensions: double the distance from the middle of the cabin roof to the tip joint.", False),
    (ENTER, None, 1, "Front to back at root and tip, taper start, cover start, front edge set-back, and wrap under the nose.", False),
    (ENTER, None, 0, "Type in the laser bed size: 63 wide, 39 3/8 deep. The print switch keeps panels to 42 1/2 in for the 44 in printer.", False),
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
    (SOLID, "2", "19 1/2 x 62 7/8 in", "Extension (EXTENSION)", f"{PAIR} Stitch line 18 x 59 7/8. Seams 59 7/8 inner, 59 7/8 outer. 18 in per side is confirmed; measure the real one.", False),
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
U206F_CUT = [
    (SOLID, "2", "37 1/4 x 89 1/8 in", "Panel 1 (PANEL_1)", f"{PAIR} Stitch line 35 x 86 1/8. Seams 86 1/8 inner, 86 1/8 outer.", False),
    (SOLID, "2", "36 1/2 x 89 1/8 in", "Panel 2 (PANEL_2)", f"{PAIR} Stitch line 35 x 86 1/8. Seams 86 1/8 inner, 86 1/8 outer.", False),
    (SOLID, "2", "40 1/4 x 89 1/8 in", "Panel 3 (PANEL_3)", f"{PAIR} Stitch line 38 3/8 x 86. Seams 86 1/8 inner, 77 5/8 outer.", False),
    (SOLID, "2", "40 1/8 x 79 3/4 in", "Panel 4 (PANEL_4)", f"{PAIR} Stitch line 38 1/4 x 76 5/8. Seams 76 3/4 inner, 68 1/4 outer.", False),
    (SOLID, "2", "40 x 70 1/4 in", "Panel 5 (PANEL_5)", f"{PAIR} Stitch line 38 1/8 x 67 1/8. Seams 67 1/4 inner, 58 3/4 outer.", False),
    (SOLID, "2", "19 1/2 x 61 3/4 in", "Extension (EXTENSION)", f"{PAIR} Stitch line 18 x 58 3/4. Seams 58 3/4 inner, 58 3/4 outer. 18 in per side is confirmed; measure the real one.", False),
    (SOLID, "2", "46 5/8 x 7 in", "Tip cap (TIP_CAP)", f"{PAIR} Stitch line 45 x 5 1/2. 58 3/4 around. Drawn square; shape it on the wing.", False),
    (SOLID, "12", "30 x 10 in", "Spoiler tube (SPOILER_TUBE)", "Wraps a 2 1/2 in pool noodle and sews down along its 1 in flange.", False),
    (SOLID, "28 yd", "60 in wide", "Total solid fabric, about", "Cheap cloth only. Do not cut cover fabric from this.", False),
    (MESH, "2", "5 1/2 x 89 1/8 in", "Vent A (VENT_A)", f"{PAIR} Stitch line 4 x 86 1/8. Seams 86 1/8 inner, 86 1/8 outer.", False),
    (MESH, "2", "7 1/8 x 80 5/8 in", "Vent B (VENT_B)", f"{PAIR} Stitch line 5 1/8 x 77 1/2. Seams 77 5/8 inner, 76 3/4 outer.", False),
    (MESH, "2", "6 7/8 x 71 1/8 in", "Vent C (VENT_C)", f"{PAIR} Stitch line 5 x 68. Seams 68 1/4 inner, 67 1/4 outer.", False),
    (RED, "4", "3 x 24 in", "Warning streamer (WARNING_STREAMER)", "One at each wing root and tip.", False),
    (EXTRA, "22", None, "Bungees with plastic hooks, for the pair", "Each from a front hem loop to a back hem loop. Never bare metal hooks.", False),
]

CLO = "Import into CLO3D"
CUT = "Cut"
SEW = "Sewing order"
WORKED = "Settings that worked January 2, 2027 (CLO3D 2026.2.234, set through CLO's import API, not the import window)"
SIZE = "Check the size"
SEGMENTS = "Know before sewing in CLO3D"
LASER = "With the laser: bed 1600 x 1000 mm (63 x 39 3/8 in), automatic feed"


def cut_steps(guess_lines: list[str]) -> list[tuple]:
    return [
        *((CUT, None, 0, line, False) for line in guess_lines),
        (CUT, None, 0, "Cut sizes include seams and hems: seams 3/4 in; front, back and root hems 1 1/2 in.", False),
        (CUT, None, 0, "Every wing piece is drawn once, as the right wing seen from above with the outside of the fabric up. The nose is toward the top and the tip is to the right. Mirror each one for the left wing.", False),
        (CUT, "By hand", 0, "Chalk out the shaped pieces from LAYOUT.pdf and cut them.", False),
        (CUT, LASER, 0, "Cut SCALE_CHECK_4in_square.svg first and measure it. Red cuts, blue marks. Test a scrap of each fabric. LightBurn has not been tested yet.", False),
        (CUT, LASER, 0, "60 in fabric fits across the bed. Tip caps, spoiler tubes, streamers and smooth strips fit on it.", False),
        (CUT, LASER, 0, "Main panels, vents and the 206 extensions are longer than the bed: 2 to 3 bed lengths each. Cut one long piece in scrap first and check that the joins line up. Until that works, cut these by hand.", True),
        (CUT, LASER, 0, "Files made before January 2, 2027 assume a 36 x 24 in bed. Ignore their TOO_BIG sorting.", False),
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
        "Extensions: 18 in per side, confirmed by Shannon. Drawn as a straight section outboard of the standard tip, so measure the real ones.",
        "Borrowed: front-to-back sizes are from the 1975 Cessna 182, the 100 in taper point is from the 170B, and the wingspan is from a 206 manual newer than the P206B.",
        "The wing curve is drawn with no cuff. The real nose will differ.",
        "The CLO3D file for this one has 13 pieces. It has not been opened in CLO3D yet. Use the settings in Cessna 150L practice wing cover.",
    ]),
    (SEW, None, 0, "Join the panels and vents from root to tip, matching the nose notches: Panel 1, Vent A, Panel 2, Panel 3, Vent B, Panel 4, Vent C, Panel 5, Extension.", False),
    (SEW, None, 0, "Sew in the smooth strip: inside, from the nose back past the vortex generators.", False),
    (SEW, None, 1, "Keep it over the mesh at the nose, because mesh snags vortex generators.", False),
    (SEW, None, 0, "Sew on the spoiler tubes along the front.", False),
    *SEW_ENDING,
    (SEW, None, 0, "Fit it on the wing, trim it, and put the corrected sizes in the pattern maker.", False),
]
U206F_STEPS = [
    *cut_steps([
        "Do not cut cover fabric from this. Sew it in cheap cloth, trim it on the wing and correct the sizes.",
        "Measure the wing first, above all the Sportsman STOL cuff. See Measure the aircraft.",
        "Guess: the cover starts 26 in out from the middle of the aircraft.",
        "Guess: the front edge sets back 5 1/4 in at the tip.",
        f"From a seller, not measured: the Sportsman STOL cuff adds about 2 in to the front edge. {SPORTSMAN}",
        "Borrowed: front-to-back sizes, 64 in at the root and 43 in at the tip, are from the 182. The 100 in taper start is borrowed too.",
        "Published: wingspan 439 in with standard tips.",
        "Extensions: 18 in per side, confirmed by Shannon. Drawn as a straight section outboard of the standard tip, so measure the real ones.",
        "The U206F has a factory drooped front edge, which the draft does not show. Check the nose.",
        f"The pattern has 12 pieces. It is in {UPDATE_ZIP}, in Claude's SkyForge project files under aircraft-covers, not in Dropbox yet. It has not been opened in CLO3D. Use the settings in Cessna 150L practice wing cover.",
    ]),
    (SEW, None, 0, "Join the panels and vents from root to tip, matching the nose notches: Panel 1, Vent A, Panel 2, Panel 3, Vent B, Panel 4, Vent C, Panel 5, Extension.", False),
    (SEW, None, 0, "No smooth strip is drawn. If the U206F has vortex generators it needs one, because mesh snags them. Waiting on Shannon.", True),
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
    (FIT, None, 0, "On the P206B and U206F, check how the front edge fits over the STOL cuff and nose.", False),
    (FIT, None, 0, "Put it on and take it off ten times wearing gloves.", False),
    (FIT, None, 0, "Write down every correction, enter it in the pattern maker and download new files.", False),
    (WEATHER, None, 0, "Put a sample of each fabric outside overnight, folded and damp, before buying a roll.", True),
    (WEATHER, None, 0, "Leave the cover on through wind. Owners report that solid covers with no vents balloon. One maker recommends taking wing covers off above 35 mph.", True),
    (WEATHER, None, 0, "Leave it on through wet snow, then a thaw and refreeze. Check whether it freezes to the wing.", True),
    (WEATHER, None, 0, "Check for rubbed paint, snagged VGs and bent edges.", True),
    (WEATHER, None, 0, "Take the cover off and check the wing by hand for frost, snow and ice.", False),
    (HEAT, None, 0, "Waits for a cowl cover. Put it on only when the exhaust is cool. Keep fabric and insulation off the exhaust and heater outlet.", True),
    (HEAT, None, 0, "Check cover temperatures with a thermometer during a full preheat, and stay with the aircraft the whole time.", True),
    (SELL, None, 0, "Shannon will sell these covers. Do all three of these first.", False),
    (SELL, None, 0, "Test them on real aircraft.", True),
    (SELL, None, 0, "Have an aircraft mechanic look over strap positions, vents and control surfaces.", True),
    (SELL, None, 0, "Ask an insurer about covering a product used on aircraft.", True),
    (WAITING, None, 0, "No patterns and no build steps yet. They wait for scans and measurements of each aircraft.", True),
]

# option value, label, tab description (text before ":" is the tab name), set-specific notes, cut list, steps.
# The page can only reach one set without a variant, so every set gets one.
SETS = [
    ("1-MEASURE", "Measure the aircraft", "Measure the aircraft: what to measure and scan, in order",
     "Cowls and windscreens come first, because they have no patterns yet.", [], MEASURE_STEPS),
    ("4-TEST", "Fit check and testing", "Fit check and testing: what to check before relying on a cover",
     "None of these checks has been done.", [], TEST_STEPS),
]
CARE_SET = ("6-CARE", "Care and before every flight", "Care and before every flight: customer guide, shared by every cover")
# Wing sets, which started out on the overview: old key there -> series code, model code. Same texts, same history.
WING_SETS = [
    ("2-C150L", "Cessna 150L practice wing cover", "Cessna 150L practice wing cover: stock wing, cheap cloth",
     "PRACTICE COVER. Sew it in cheap cloth. The wing has not been measured yet.", C150L_CUT, C150L_STEPS),
    ("3-P206B", "P206B fitting cloth", "P206B fitting cloth: not for cover fabric",
     "DO NOT CUT COVER FABRIC FROM THIS. Fitting cloth only: several sizes are guesses, listed under Cut.", P206B_CUT, P206B_STEPS),
    ("5-U206F", "U206F fitting cloth", "U206F fitting cloth: not for cover fabric",
     "DO NOT CUT COVER FABRIC FROM THIS. Fitting cloth only: several sizes are guesses or borrowed, listed under Cut.", U206F_CUT, U206F_STEPS),
]
WING_HOME = {"2-C150L": ("C150", "150L"), "3-P206B": ("C206", "P206B"), "5-U206F": ("C206", "U206F")}

# Customer care and install guides. Hoodoo's own wording.
FLIGHT, CARE, ON, OFF = "Before every flight", "Care, all covers", "Putting it on", "Taking it off"
GUIDE = "Customer care and install guide (draft)"
GUIDE_NOTE = "DRAFT: NOT TRIED ON AN AIRCRAFT. CHECK BEFORE A CUSTOMER GETS IT."


def lines(section: str, texts: list[str], group: str | None = None) -> list[tuple]:
    return [(section, group, 0, t, False) for t in texts]


FLIGHT_STEPS = lines(FLIGHT, [
    "Take off every cover, plug and streamer.",
    "Count the numbered tags back into the bag. The count must match the number on the bag.",
    "Check the wings and tail by hand. Remove all frost, snow and ice, even if the aircraft was covered.",
    "Check that the fuel vents, pitot tube and static ports are clear.",
    "Never start the engine with a cowl, propeller or spinner cover on.",
])
CARE_STEPS = FLIGHT_STEPS + [(CARE, group, 0, body, False) for group, body in [
    ("Season", "Use them for the cold months. Long summer sun wears out any fabric faster, so store them when you don't need them."),
    ("Drying", "Hang covers until fully dry before you bag them. A wet cover can freeze to the wing or grow mildew in the bag."),
    ("Frozen on", "Don't pull or pry a frozen cover. Warm the aircraft or wait for a thaw."),
    ("Cleaning", "Brush off dirt, wash by hand with lukewarm water and a mild soap, rinse well and hang to dry. Spot clean oil gently. Don't machine wash, machine dry or iron."),
    ("Cleaning", "Wash only when needed, because scrubbing wears off the water-repellent finish. When water soaks in instead of beading, treat the cover with a fabric water repellent."),
    ("Heated hangar", "Loosen every bungee before you bring a covered aircraft inside, then take the covers off to dry."),
    ("New paint or new fabric", "Wait until the finish has fully cured. Ask your paint shop or the finish maker how long that takes."),
    ("Grit", "Wipe the aircraft and shake out the cover first. Grit under a cover scratches paint and windows."),
    ("Wind", "Tie the aircraft down before you cover it. Take wing covers off if strong wind is forecast."),
    ("Each month", "Look for worn bungees, cracked hooks, loose stitching and rubbed paint. Replace worn bungees in pairs."),
]]
GUIDES = {
    "WING": lines(ON, [
        "Each cover fits one wing. Red tabs mark the left wing and green tabs mark the right, the same as your navigation lights. Left and right are as seen from the pilot's seat.",
        "Clear snow, ice and grit off the wing.",
        "Lay the cover on the wing with the spoiler tubes up and toward the front.",
        "Slip the tip pocket over the wingtip.",
        "Walk toward the cabin, unrolling the cover as you go. Keep the front edge line on the nose of the wing.",
        "Hook the bungee nearest the cabin first, then the one nearest the tip, then the rest. Each runs under the wing from the front hem to the back hem.",
        "Snug the bungees evenly. The cover should lie flat without pulling on the ailerons or flaps.",
        "Check that the fuel vents and pitot tube are not covered. Fit the pitot tube's own flagged cover.",
        "Check that the red streamers hang free at the cabin end and the tip.",
    ]) + lines("With vortex generators", ["Slide the cover on from front to back over the smooth strip. Don't drag it sideways."])
       + lines(OFF, ["Unhook every bungee, fold the cover from the cabin toward the tip, and lift it clear."]),
    "COWL": lines(ON, [
        "Wait until the exhaust is cool enough to touch.",
        "If your cover has an exhaust sleeve, slip it over the exhaust first.",
        "Lay the cover over the top of the cowl and fit the nose piece behind the spinner.",
        "Close the front opening, then pull the cover back snug toward the windscreen.",
        "Fasten the belly strap.",
        "If you have ski openings, close the flaps behind the ski cables.",
    ]) + lines("Preheating", [
        "Use the preheat opening only.",
        "Keep fabric away from the heater outlet, hose and exhaust. Loosen the cover if it touches hot ducting.",
        "Stay with the aircraft the whole time, and keep a fire extinguisher within reach.",
    ]),
    "WINDSCREEN": lines(ON, [
        "Rinse or brush grit off the plastic. Don't rub it dry.",
        "Lay the soft lining against the windscreen.",
        "Fasten the belly strap first, then the others.",
        "Snug them evenly so the cover can't flap. Flapping scratches plastic.",
    ]),
    "TAIL": lines(ON, [
        "Slip the pocket over the tip of the tailplane.",
        "If your tail has brace wires, open the flap, pass it around the wire and close it.",
        "Hook the bungees, then join the left and right covers.",
        "Check that the elevator and rudder are not under load.",
    ]),
    "PROP": lines(ON, [
        "Treat the propeller as live. Check that the key is out, the magnetos are off and the mixture is at idle cutoff.",
        "Slip one cover over each blade and fasten it at the hub.",
        "Fit the spinner cover last. It helps keep blown snow out of the spinner, where it can freeze and cause vibration.",
        "Hang the red streamer where the pilot will see it.",
    ]),
    "FLOAT": lines(ON, [
        "Brush snow and grit off the float decks.",
        "Match the left and right labels, with the label at the bow.",
        "Lay the cover along the top of the float and fit the openings around the struts.",
        "Close the openings, then hook the cords under the hull from one side to the other.",
        "Snug the cords evenly, and check that the water rudder and its cables are clear.",
    ]),
    "SPOILER": lines(ON, [
        "Tie the aircraft down and clear snow, ice and grit off the wing.",
        "Lay the strip along the front of the wing with the tubes up.",
        "Run each strap back over the wing and hook it at the trailing edge.",
        "Snug the straps evenly, without pulling on the ailerons or flaps.",
        "Check that the fuel vents and pitot tube are clear and the red streamer hangs free.",
    ]) + lines("What they don't do", ["Spoiler strips don't keep frost, snow or ice off. Clear the whole wing by hand before flight."]),
    "TIRE": lines(ON, [
        "Chock the wheels first.",
        "Slip the cover over the tire and fasten it behind the wheel, clear of the brake line.",
    ]),
}


def guide_text(kind: str, name: str, overview_id) -> tuple[list, list]:
    """What one product's guide should say, and its steps."""
    steps = FLIGHT_STEPS + GUIDES[kind]
    parts = [GUIDE_NOTE]
    if kind == "WING":
        parts.append("Red and green tabs are an idea, not decided. Change the first step if the answer is no.")
    else:
        parts.append("NO PATTERN YET. Nothing to cut or sew. Scan and measure the aircraft first.")
    parts.append(shared_links(overview_id) + "\n" + care_link(overview_id))
    return [f"{GUIDE}: {name}", "\n\n".join(parts), [], [list(s) for s in steps]], steps


DEV_SUMMARY = f"""Wing covers, insulated cowl covers and windscreen covers for parked aircraft in Alaska, starting with Shannon's own Cessna 150L, P206B and U206F. Shannon will sell these covers. On hold: wing patterns drafted for all three, nothing sewn or fitted.
Laid out as one product per cover type and aircraft series, with models as variants. Spoiler strips and float, spinner, propeller and tire covers are extras, one product each. Accessories are their own products. {CODE} is the overview that links them all.
Temporary RND- codes, in the Aircraft category and In Work. No permanent HF- numbers. Covers and extras have starting prices, accessories don't. Not in the store.
They are sewing products, so they are not in the Get Out Aviation or SkyForge aircraft records.
Safety: covers are for parked aircraft only. Bright fabric, red streamers, a numbered tag on every piece, and count them off before flight. A cover doesn't prove the wing is clean.
Before any sale: test on real aircraft, have an aircraft mechanic look them over, and ask an insurer."""
DEV_DONE = f"""Wing patterns for the 150L (practice cover), P206B and U206F (fitting cloths), a pattern maker for 11 models, and measuring sheets.
CLO3D import check January 2, 2027 (CLO3D 2026.2.234, HOODOO-BASE): the 150L wing cover came in at the right size, all 9 pieces and every joining seam match, and the plain wing shape came in right. Left-wing pieces and extra copies must be made by hand, and side edges arrive as short straight segments.
Answered January 2, 2027: Wipaire extensions are 18 in per side on both 206s. The U206F has a Sportsman STOL kit. The laser is an 80 W CO2, Chinese made, with a Ruida controller, run with LightBurn. Its bed is 1600 x 1000 mm and the auto feed works. The rotary press takes complete rolls. The covers will be sold.
In Forge: 8 cover products (wing, cowl, windscreen and tail for the Cessna 150/152 and 205/206/207), 5 extras (spoiler strips, float, spinner, propeller, tire), 4 accessories, and the overview. Wing, cowl and windscreen covers have options. Draft directions: three wing sets, two shared sets on the overview, and a customer care and install guide for every cover, not tried on an aircraft. Still untested: draping on the wing shape, the P206B and U206F files in CLO3D, LightBurn, sewing, fit, wind, snow, freezing.
Shannon's 150L, P206B and U206F have standard wingtips, which is what the three patterns are drawn for.
Colors come from Forge > Shop Guide. Fabric is planned, not bought or tested.
Cessna 205/206/207 covers are grouped into 8 models by airframe change, from published sources. Nothing is checked on an aircraft."""
DEV_NEXT = f"""Still needed:
{OPEN_LINES}
Questions for Shannon:
{QUESTION_LINES}
Then: sew the 150L practice cover in cheap cloth and fit it; enter the measured 206 sizes in the pattern maker and sew their fitting cloths; make cowl and windscreen patterns from the scans; then add the next series once measured ({NEXT_SERIES}).
Files: {FOLDER}. The U206F pattern and updated pattern maker are in {UPDATE_ZIP}, in Claude's SkyForge project files under aircraft-covers, not in Dropbox yet."""
UPDATE_REPLY = (
    "Cessna 205/206/207 covers are now grouped by when the airframe changed, the same way as the 150/152. From published sources. Nothing is checked on an aircraft yet.\n\n"
    "Groups:\n" + "\n".join(f"- {m[1]}" for m in SERIES[1]["models"]) + "\n\n"
    "Wing: two shapes. Plain front edge on the 205, the 206 through 1971 and the 207. Cuffed front edge on the 206 from 1972. Drooped tips are shorter than standard on this series.\n"
    "Cowl: four shapes expected, and the landing lights moved into the nose in 1972. Turbo cowls may differ.\n"
    "Tail: larger from 1968.\n"
    "Windscreen: one for the 205 and 206 through 1965, one from 1966 on, one for the 207. Measure the 206H.\n\n"
    "Sources:\n" + "\n".join(f"- {x}" for x in SERIES[1]["sources"])
)

# Fingerprints of text this script wrote in an earlier version. Anything else found in Forge was changed by hand.
WRITTEN_BEFORE = {
    "RND-TAIL-COVER-C206-BD": {"bf210ff50d0ce431"},
    "RND-TAIL-COVER-C206 description": {"9d0bd5671da64c2f"},
    "RND-TAIL-COVER-C206 name": {"158265d03efb7aec"},
    "RND-WINDSCREEN-COVER-C206 description": {"8f67bf5d5ce744bc"},
    "RND-WINDSCREEN-COVER-C206 name": {"2bcffd3121f57345"},
    "RND-COWL-COVER-C206 description": {"100b423d05bee440"},
    "RND-COWL-COVER-C206 name": {"acc74bc0d781eca3"},
    "RND-WING-COVER-C206-CARE-BD": {"f6dc778d42613d4a"},
    "RND-WING-COVER-C206 description": {"dfd3a2083b66b75f"},
    "RND-WING-COVER-C206 name": {"96b3df26cae9adcd"},
    "RND-FLOAT-COVERS specifications": {"af69f0b89eb51ccf", "156be603816e7501", "cba8f68426092138"},
    "RND-FLOAT-COVERS notes": {"031581b8a5588574", "a3a9b1346002b49a", "4f92ed3609e8773b"},
    "RND-TIRE-COVERS specifications": {"9125bab9d23a7bed", "b9d1434108edd3fa", "9b74786af70f9a56"},
    "RND-TIRE-COVERS notes": {"60454b52f2f99f75", "7c7944370286edaf", "0e71e0b503fbdb37"},
    "RND-PROP-COVERS specifications": {"f348a0990d8be586", "fc34c93625d07f5f", "617ea8108b7712c5"},
    "RND-PROP-COVERS notes": {"212a66db278f294c", "dc156486af066f1b", "b25009543b495e7e"},
    "RND-SPINNER-COVER specifications": {"6a5645e5ffc8a770", "8597ee299537946c", "3405372b2ba5dd0a"},
    "RND-SPINNER-COVER notes": {"346d43c85675cb23", "4e504c2d5a140a78", "1e6158024931f0bf"},
    "RND-SPOILER-STRIPS specifications": {"57af81d9ce7492c5", "af7d6e719da2fe19", "63eeb2809489f995"},
    "RND-SPOILER-STRIPS notes": {"e1d8edf24bb32e2c", "77b7e21ee416e153", "ed0689d860189552"},
    "RND-TAIL-COVER-C206 specifications": {"8de7f943d886b19b", "ef170ff47ea8e2b7", "a031663233974600"},
    "RND-TAIL-COVER-C206 notes": {"d8908f0cc22c4117", "18f4e74f9770f1d7", "f394e6959378ac5d"},
    "RND-TAIL-COVER-C150 specifications": {"d6dad7d57357aa2b", "b70f1f089dc56bcc", "f761b1d53e23f57a", "e3dd22afea1064d5"},
    "RND-TAIL-COVER-C150 notes": {"05a87fdd5f063789", "e76e99718ba4b7f6", "316756cda651a6e8", "bb59a2d80d9ce342"},
    "RND-WINDSCREEN-COVER-C206-BD": {"8d98bdd37ae3efe4", "cd6f35ce670951f6"},
    "RND-WINDSCREEN-COVER-C206 specifications": {"c27152ad372a3307", "dffbde7e175f6053", "4090ead95f70f7ef", "2ff6f7ea9a00d334"},
    "RND-WINDSCREEN-COVER-C206 notes": {"67fda57b1cf96ad6", "0a81569e557f333c", "054516be4d9a4d9c", "59197c99730f3a03"},
    "RND-COWL-COVER-C206-BD": {"da0b7ee252c052aa", "04ac47dd73da986a"},
    "RND-COWL-COVER-C206 specifications": {"eb1434a6218101b5", "64dd8babb407e8fa", "afc8c1318899a8d7", "9d8470c9b44ca47e"},
    "RND-COWL-COVER-C206 notes": {"d046368f544aa1e8", "dfa3c02a3bfb4e13", "6cabc6169a599a7b", "a395f23ce77f66e8"},
    "RND-WING-COVER-C206 specifications": {"966b768b2c483db1", "3b46084f9711d147", "e3bd94d6cdcc26de", "2efd255703a7dd38", "a2655152d7d3fabb", "cdb00dba20611a56"},
    "RND-WING-COVER-C206 notes": {"b09ecd1a87456072", "7692abb97e4f2bb6", "8dedda6788cb2181", "372b4b816c3cdebf", "015c02efd7fb883d", "1f0b01a4e5e79157"},
    "RND-WINDSCREEN-COVER-C150-BD": {"d39381f2e2ab7222"},
    "RND-WINDSCREEN-COVER-C150 specifications": {"01816d82881d2182", "07fa67a6e469c83e", "f69c654ba4742525", "b4c45ccd10c7b153", "69a55e5c3c1f3f0a"},
    "RND-WINDSCREEN-COVER-C150 notes": {"a797e7c551d790f5", "8aa62b38172acd89", "9da92cfe926ef238", "dd5fce4916283586", "5bafb34b03791ffb"},
    "RND-COWL-COVER-C150-BD": {"d7689d79e1d82ca4"},
    "RND-COWL-COVER-C150 specifications": {"4aab86d198f97e16", "de9cf13c057fec30", "bfd6034c0d1406f7", "f58d4f7bb5b60153", "f41d43e9b5e8b155"},
    "RND-COWL-COVER-C150 notes": {"5c6149872b990ec8", "bf21868e525ff187", "9d97d75023f81987", "b415d752287f4337", "b3ed0d847d060005"},
    "RND-WING-COVER-C150 specifications": {"0d67371c3f33218c", "32e288fc4cdcb3af", "ea3d0c5e6b1a9372", "a09e39c73b9e5272", "74e87c660d9c9d8a"},
    "RND-WING-COVER-C150 notes": {"5b0c5beb498c24da", "b281bd0a5db7e560", "76738f6a10fff79a", "8885c2f0346ceaca", "db2b8261975c133d", "cd5fdafe1ee14639"},
    "5-U206F": {"50cd3ee29a264268"},
    "name": {"17603cb3a8802454"},
    "description": {"262f1ba4e7c9e00b", "6a5b7b8f4a62d87f"},
    "specifications": {"c7d8f5e57cd912a6", "7033b9bda5a6387c", "4b2c85c5dda4b03f", "cf0ee1e31671b17f", "6669b955103f564a", "06777c1464cf9c99"},
    "notes": {"0d0b48a86756b2fb", "686f7b8cbb3175a5", "e58d0c47777c3116", "35ae23d5e2228fbf", "846713e8c4d8b15e", "39ee237130221bfb", "8826f3b79e375ff2", "6264e41d9d6cd2fe", "860ed08cc06d90b9"},
    "summary": {"9d80f4c6d89041e5", "02330a294c8287be", "bb10a7fc37611bd0", "043d696adc713e6a", "eb5c3fa272b62ce7"},
    "done_text": {"8ac9575ab72a37fc", "b5901bb781adae45", "5e27806f16e738d1", "1138f602daf6330b", "840d6dac0538aa5f", "8a9aac1b5d0d9043", "1751262196230b4d", "ffb7a02d5c2206e0"},
    "next_text": {"453ee9f9665de86d", "fe1db0981f03202a", "e5f4ac2c744273a6", "c3cf0c8717f9973f", "710a8245431cc52e", "03fb38c9d0c37577", "f553a01a0497cc99"},
    "1-MEASURE": {"1b8fe9c1c9e5238b", "165b30f1fd82a693", "b54c6353a94743d1", "e4afda439fd3b479"},
    "2-C150L": {"3ae74954d8a1c340", "04812f3e10d36ec3"},
    "3-P206B": {"a6f67a3af5a5bd59", "a81b2a86aff16fe9"},
    "4-TEST": {"cb17c8c6272d1cdd", "dca3aa5bf305ee0f"},
}


def fingerprint(value) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:16]


def stale(key: str, found, wanted) -> bool:
    """True if this script wrote what is there and it is out of date. Text changed by hand is reported, never replaced."""
    if found == wanted:
        return False
    if fingerprint(found) in WRITTEN_BEFORE.get(key, ()):
        return True
    print("CHANGED BY HAND, left alone:", key)
    return False


def directions(label: str, intro: str, cut: list, steps: list, links: str = "") -> list:
    return [f"{label} (draft, not sewn or tested)", f"{intro}\n\n{WARNINGS}\n\n" + (f"{links}\n\n" if links else "") + f"From: {SOURCE}", [list(c) for c in cut], [list(s) for s in steps]]


def saved_directions(db, ins, rev) -> list:
    cut = db.scalars(select(MfgInstructionCutItem).where(MfgInstructionCutItem.revision_id == rev.id).order_by(MfgInstructionCutItem.position)).all()
    steps = db.scalars(select(MfgInstructionStep).where(MfgInstructionStep.revision_id == rev.id).order_by(MfgInstructionStep.position)).all()
    return [ins.name, ins.notes, [[c.category, c.quantity, c.size, c.description, c.note, c.pending] for c in cut],
            [[s.section, s.group_label, s.depth, s.body, s.pending] for s in steps]]


def add_revision(db, ins, number: int, cut: list, steps: list) -> None:
    rev = MfgInstructionRevision(instruction_id=ins.id, revision=number, status="draft")
    db.add(rev)
    db.flush()
    for pos, (category_name, qty, size, item, note, pending) in enumerate(cut, start=1):
        db.add(MfgInstructionCutItem(revision_id=rev.id, position=pos, category=category_name, quantity=qty, size=size,
                                     description=item, note=note, pending=pending))
    for pos, (section, group, depth, body, pending) in enumerate(steps, start=1):
        db.add(MfgInstructionStep(revision_id=rev.id, position=pos, title=section, body=body, section=section,
                                  group_label=group, depth=depth, pending=pending))


# Choice names this script used earlier. They are brought up to date; a name changed by hand stays.
LABELS_BEFORE = {"Cessna 150L", "Cessna 152", "Cessna P206B", "Cessna U206F", "Cessna 207"}
REFERENCE_MARK = "\n\nINTERNAL REFERENCE, NEVER FOR CUSTOMERS\n"
REFERENCE = json.loads(os.environ.get("COVER_REFERENCE_NOTES") or "{}")


def load_row(db, code: str, name: str, description: str, specifications: dict, notes: str) -> MfgProduct:
    """Create the product through the app, or bring text this script wrote up to date."""
    wanted = {"name": name, "description": description, "specifications": specifications, "notes": notes}
    reference = REFERENCE.get(code, "")
    product = db.scalar(select(MfgProduct).where(MfgProduct.code == code))
    if product is None:
        category = db.scalar(select(MfgProductCategory).where(MfgProductCategory.code == "AIRCRAFT"))
        product = create_product(db, {
            "category_id": category.id, "code": code, **wanted, "notes": notes + (REFERENCE_MARK + reference if reference else ""),
            "product_type": "manufactured", "fulfillment_type": "quote_required", "manufacturing_status": "on_hold",
        }, None)
        set_organization_stage(db, product.id, "in_work", SOURCE, None)
        print("product", code, product.id)
        return product
    print("exists", code, product.id)
    prefix = "" if code == CODE else f"{code} "
    own, _, kept = (product.notes or "").partition(REFERENCE_MARK)
    found = {k: own if k == "notes" else getattr(product, k) for k in wanted}
    changes = {k: v for k, v in wanted.items() if stale(f"{prefix}{k}", found[k], v)}
    if kept and reference and kept != reference:
        print("  reference notes differ, left alone")
    if "notes" in changes or (reference and not kept):
        tail = kept or reference
        changes["notes"] = changes.get("notes", own) + (REFERENCE_MARK + tail if tail else "")
    if changes:
        update_product(db, product.id, changes, None)
        print("  updated", ", ".join(changes))
    return product


def load_options(db, product, options: list) -> dict:
    """Options as Forge stores them: separate from variants, so they do not multiply them. Returns {(option, value): id}."""
    ids = {}
    for n, (code, name, values) in enumerate(options, start=1):
        option = db.scalar(select(MfgProductOption).where(MfgProductOption.product_id == product.id, MfgProductOption.code == code))
        if option is None:
            option = add_option(db, product.id, code, name, None)
            option.sort_order = n
            print("  option", code)
        for m, (value_code, label) in enumerate(values, start=1):
            value = db.scalar(select(MfgProductOptionValue).where(MfgProductOptionValue.option_id == option.id, MfgProductOptionValue.code == value_code))
            if value is None:
                value = add_option_value(db, product.id, option.id, value_code, label, None)
                print("  choice", code, value_code)
            elif value.label != label and value.label in LABELS_BEFORE:
                print("  renamed", value.label, "to", label)
                value.label = label
            value.sort_order = m
            ids[code, value_code] = value.id
    db.commit()
    return ids


def load_variant(db, product, sku: str, description: str, value_id) -> MfgProductVariant:
    variant = db.scalar(select(MfgProductVariant).where(MfgProductVariant.sku == sku))
    if variant is None:
        variant = create_variant(db, product.id, sku, description, [value_id], None)
        variant.active = False
        db.commit()
        print("  variant", sku)
    elif variant.description != description and variant.description in LABELS_BEFORE:
        variant.description = description
    return variant


def load_directions(db, product, variant, code: str, key: str, wanted: list, cut: list, steps: list, old_code: str | None = None) -> None:
    ins = db.scalar(select(MfgInstruction).where(MfgInstruction.code == code))
    if ins is None and old_code:
        ins = db.scalar(select(MfgInstruction).where(MfgInstruction.code == old_code))
        if ins is not None:  # same record, so every revision moves with it
            db.add(MfgProductAudit(product_id=ins.product_id, action="build_directions_moved", detail={"instruction": old_code, "to": code}))
            db.add(MfgProductAudit(product_id=product.id, action="build_directions_moved", detail={"instruction": code, "from": old_code}))
            ins.code, ins.product_id, ins.variant_id = code, product.id, variant.id
            db.flush()
            print("  moved", old_code, "to", code)
    if ins is None:
        ins = MfgInstruction(code=code, name=wanted[0], kind="assembly", product_id=product.id,
                             variant_id=variant.id if variant is not None else None, notes=wanted[1])
        db.add(ins)
        db.flush()
        number, action = 1, "build_directions_loaded"
    else:
        rev = db.scalar(select(MfgInstructionRevision).where(MfgInstructionRevision.instruction_id == ins.id)
                        .order_by(MfgInstructionRevision.revision.desc()))
        saved = saved_directions(db, ins, rev)
        if not stale(key, saved, wanted):
            print("  no change", code, "revision", rev.revision)
            return
        ins.name, ins.notes = wanted[0], wanted[1]
        if saved[2:] == wanted[2:]:
            db.flush()
            print("  notes updated", code, "revision", rev.revision, "kept")
            return
        number, action = rev.revision + 1, "build_directions_updated"
    add_revision(db, ins, number, cut, steps)
    db.add(MfgProductAudit(product_id=product.id, action=action, detail={"instruction": code, "revision": number, "source": SOURCE}))
    print(" ", action, code, "revision", number, len(cut), "cut lines,", len(steps), "steps")


def drop_moved_variants(db, overview) -> None:
    """The overview's placeholder variants for the moved wing sets. Only removed when nothing at all points at them."""
    for key in WING_HOME:
        variant = db.scalar(select(MfgProductVariant).where(MfgProductVariant.sku == f"{CODE}-{key}", MfgProductVariant.product_id == overview.id))
        if variant is None:
            continue
        uses = 0
        for table, column in db.execute(text(
                "SELECT c.conrelid::regclass::text, a.attname FROM pg_constraint c JOIN pg_attribute a ON a.attrelid = c.conrelid "
                "AND a.attnum = c.conkey[1] WHERE c.contype = 'f' AND c.confrelid = 'mfg_product_variants'::regclass")).all():
            if table != "mfg_variant_option_values":
                uses += db.execute(text(f"SELECT count(*) FROM {table} WHERE {column} = :v"), {"v": variant.id}).scalar()
        if uses:
            print("  kept", variant.sku, "because something uses it")
            continue
        values = [v.option_value_id for v in db.scalars(select(MfgVariantOptionValue).where(MfgVariantOptionValue.variant_id == variant.id)).all()]
        db.execute(delete(MfgVariantOptionValue).where(MfgVariantOptionValue.variant_id == variant.id))
        db.execute(delete(MfgProductVariant).where(MfgProductVariant.id == variant.id))
        db.execute(delete(MfgProductOptionValue).where(MfgProductOptionValue.id.in_(values)))
        db.add(MfgProductAudit(product_id=overview.id, action="variant_removed", detail={"sku": f"{CODE}-{key}", "moved_to": "-".join(WING_HOME[key])}))
        print("  removed empty variant", f"{CODE}-{key}")


def drop_empty_color(db, product) -> None:
    """The empty COLOR placeholder this script used to add. One with choices was filled in by someone, so it stays."""
    option = db.scalar(select(MfgProductOption).where(MfgProductOption.product_id == product.id, MfgProductOption.code == "COLOR"))
    if option is None:
        return
    if db.scalar(select(MfgProductOptionValue.id).where(MfgProductOptionValue.option_id == option.id).limit(1)):
        print("  kept COLOR, it has choices")
        return
    db.execute(delete(MfgProductOption).where(MfgProductOption.id == option.id))
    db.add(MfgProductAudit(product_id=product.id, action="option_removed", detail={"code": "COLOR", "reason": "empty, colors come from the Shop Guide"}))
    db.commit()
    db.expire(product)
    print("  removed empty option COLOR")


def load_products(db) -> MfgProduct:
    overview = load_row(db, CODE, "Aircraft Covers (project overview)", DESCRIPTION, SPECIFICATIONS, NOTES)
    ids = load_options(db, overview, [("SET", "Set", [(s[0], s[1]) for s in SETS + [CARE_SET]])])
    for key, label, tab, intro, cut, steps in SETS:
        variant = load_variant(db, overview, f"{CODE}-{key}", tab, ids["SET", key])
        load_directions(db, overview, variant, f"{CODE}-{key}-BD", key, directions(label, intro, cut, steps), cut, steps)
    variant = load_variant(db, overview, f"{CODE}-{CARE_SET[0]}", CARE_SET[2], ids["SET", CARE_SET[0]])
    load_directions(db, overview, variant, f"{CODE}-{CARE_SET[0]}-BD", CARE_SET[0],
                    [f"{GUIDE}: before every flight, and care for all covers", f"{GUIDE_NOTE}\n\nShared by every cover. Each cover's own guide has its install steps.",
                     [], [list(s) for s in CARE_STEPS]], [], CARE_STEPS)
    links = shared_links(overview.id)
    for series in SERIES:
        for cover, ending, _, description in COVERS:
            code = cover_code(cover, series)
            product = load_row(db, code, f"{series['name']} {ending}", description.format(a=series["a"]),
                               cover_specs(cover, series), cover_notes(cover, series, overview.id))
            options = [("MODEL", "Model", [(m[0], m[1]) for m in series["models"]])] + COVER_OPTIONS[cover]
            drop_empty_color(db, product)
            ids = load_options(db, product, options)
            variants = {m[0]: load_variant(db, product, f"{code}-{m[0]}", m[1], ids["MODEL", m[0]]) for m in series["models"]}
            guide_code = f"{code}-CARE-BD" if cover == "WING" else f"{code}-BD"
            wanted, steps = guide_text(cover, f"{series['name']} {ending}", overview.id)
            load_directions(db, product, None, guide_code, guide_code, wanted, [], steps)
            if cover != "WING":
                continue
            for key, label, _, intro, cut, steps in WING_SETS:
                home, model = WING_HOME[key]
                if home != series["code"]:
                    continue
                load_directions(db, product, variants[model], f"{code}-{model}-BD", key, directions(label, intro, cut, steps, links), cut, steps,
                                old_code=f"{CODE}-{key}-BD")
    drop_moved_variants(db, overview)
    for extra in EXTRAS:
        code, name, _, description, option, variants, _, kind = extra
        product = load_row(db, code, name, description, extra_specs(extra), extra_notes(extra, overview.id))
        drop_empty_color(db, product)
        ids = load_options(db, product, [("MODEL", option, variants)] if variants else [])
        for value, label in variants:
            load_variant(db, product, f"{code}-{value}", label, ids["MODEL", value])
        wanted, steps = guide_text(kind, name, overview.id)
        load_directions(db, product, None, f"{code}-BD", f"{code}-BD", wanted, [], steps)
    for code, name, description, facts, specs in ACCESSORIES:
        notes = "\n".join(f"- {x}" for x in facts)
        load_row(db, code, name, description, {"Cover type": "Accessory", "How it is sold": "Offered with a cover, not listed beside the covers", "Price": "Price not set", **specs},
                 f"NOTES\n{notes}\n\n{SAFETY}\n\nSTATUS\n- Nothing has been made or tested. No price, not in the store.\n- Project overview: {FORGE}{CODE}")
    db.commit()
    return overview


def alaska_time(db) -> str:
    return db.execute(text("SELECT to_char(now() AT TIME ZONE 'America/Anchorage', 'YYYY-MM-DD HH24:MI')")).scalar()


def load_dev_item(db, product_id) -> None:
    found = db.execute(text("SELECT id FROM dev_items WHERE slug = :s"), {"s": DEV_SLUG}).scalar()
    if found:
        print("exists FRG-%s" % found)
        it = dev.item(db, "forge", found)
        wanted = {"summary": DEV_SUMMARY.strip(), "done_text": DEV_DONE.strip(), "next_text": DEV_NEXT.strip()}
        changes = {k: v for k, v in wanted.items() if stale(k, it[k], v)}
        if changes:
            dev.edit(db, it, changes, None, "Claude")
            dev.comment(db, it, f"Updated {alaska_time(db)} Alaska time. {UPDATE_REPLY}", None, "Claude", kind="claude")
            print("updated FRG-%s" % found, ", ".join(changes))
        return
    page = f"https://forge.hoodooak.com/forge/products/{product_id}"
    item_id = dev.create(db, "forge", slug=DEV_SLUG, title="Aircraft covers project", area="Products",
                         summary=DEV_SUMMARY, done_text=DEV_DONE, next_text=DEV_NEXT,
                         links="\n".join([page, f"{page}?tab=directions", MAKER]),
                         status="Waiting on Shannon", user_name="Claude")
    dev.comment(db, dev.item(db, "forge", item_id),
f"Added {alaska_time(db)} Alaska time. {UPDATE_REPLY}", None, "Claude", kind="claude")
    print("added FRG-%s" % item_id)


def undo(db) -> None:
    codes = [CODE] + [cover_code(c[0], s) for s in SERIES for c in COVERS] + [e[0] for e in EXTRAS] + [a[0] for a in ACCESSORIES]
    made = [f"{CODE}-{s[0]}-BD" for s in SETS + [CARE_SET] + WING_SETS] + [f"{e[0]}-BD" for e in EXTRAS]
    made += [f"{cover_code('WING', s)}-CARE-BD" for s in SERIES]
    made += [f"{cover_code(c[0], s)}-BD" for s in SERIES for c in COVERS]
    made += [f"{cover_code('WING', s)}-{m[0]}-BD" for s in SERIES for m in s["models"]]
    for code in codes:
        pid = db.scalar(select(MfgProduct.id).where(MfgProduct.code == code))
        if pid is None:
            print("no product", code)
            continue
        variants = select(MfgProductVariant.id).where(MfgProductVariant.product_id == pid)
        # Anything attached later is held by a RESTRICT foreign key, so the whole undo fails and rolls back.
        db.execute(delete(MfgInstruction).where(MfgInstruction.code.in_(made), MfgInstruction.product_id == pid))
        db.execute(delete(MfgVariantOptionValue).where(MfgVariantOptionValue.variant_id.in_(variants)))
        db.execute(delete(MfgProductRequirement).where(MfgProductRequirement.product_id == pid))
        db.execute(delete(MfgProductVariant).where(MfgProductVariant.product_id == pid))
        db.execute(delete(MfgProductRevision).where(MfgProductRevision.product_id == pid))
        db.execute(delete(MfgProduct).where(MfgProduct.id == pid))
        print("removed", code, pid)
    db.commit()
    item_id = db.execute(text("SELECT id FROM dev_items WHERE slug = :s"), {"s": DEV_SLUG}).scalar()
    if item_id:
        dev.set_status(db, dev.item(db, "forge", item_id), "Removed", None, "Claude", "The aircraft cover products were taken back out.")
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
                product = load_products(db)
                if dry and not db.execute(text("SELECT 1 FROM dev_items WHERE slug = :s"), {"s": DEV_SLUG}).scalar():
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
