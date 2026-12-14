"""Seed data for the loft compliance system.

Everything here comes from a manufacturer or FAA document that was read in full. ``status`` is "Verified" only when
the applicability and action below were checked against the source text; anything else stays "Needs review" and can
only warn, never take a rig out of service. Seeding is idempotent: rows are keyed by ``ref`` and an existing row is
never overwritten (edits made on the site win).
"""
from __future__ import annotations

# ------------------------------------------------------------------ names: (slot, raw text) -> canonical
# slot "*" = any component. Raw text is compared lower-cased with spaces/punctuation collapsed.
MFR_ALIASES = {
    "UPT": ["upt", "united parachute technologies", "united parachute technologies (upt)", "relative workshop",
            "the relative workshop", "rws", "uninsured relative workshop", "uninsured united parachute technologies"],
    "Performance Designs": ["pd", "performance designs", "performance design", "performance designs inc"],
    "Vigil": ["vigil", "aad", "advanced aerospace designs", "aad nv/sa", "vigil america"],
    "Airtec (CYPRES)": ["airtec", "cypres", "ssk", "ssk industries", "airtec gmbh"],
    "MarS (m2)": ["mars", "mars a.s.", "m2"],
    "Aviacom (Argus)": ["aviacom", "argus"],
    "Para-Phernalia": ["para-phernalia", "paraphernalia", "para phernalia", "softie"],
    "National Parachute": ["national", "national parachute", "national parachute industries"],
    "Sun Path": ["sun path", "sunpath", "sun path products", "sun path products inc"],
    "Sunrise (Wings)": ["sunrise", "sunrise manufacturing", "wings"],
    "Aerodyne": ["aerodyne", "aerodyne research"],
    "Mirage": ["mirage", "mirage systems"],
    "Strong": ["strong", "strong enterprises", "paradigm", "paradigm parachute", "paradigm parachute and defense"],
    "Butler": ["butler", "butler parachute systems"],
    "Rigging Innovations": ["rigging innovations", "ri"],
    "Parachute Systems": ["parachute systems"],
    "Firebird": ["firebird"],
    "Fluid Wings": ["fluid wings"],
    "Velocity Sports Equipment": ["velocity sports equipment", "vse"],
    "Precision Aerodynamics": ["precision", "precision aerodynamics"],
}

# (canonical manufacturer, canonical model) -> raw spellings. A model only matches within its manufacturer.
MODEL_ALIASES = {
    ("UPT", "Vector 3 SE"): ["vector se", "vector 3 se", "v3 se", "v3se", "vector3 se"],
    ("UPT", "Vector 3"): ["vector 3", "vector3", "v3", "vector iii"],
    ("UPT", "Vector (model not stated)"): ["vector"],
    ("UPT", "Sigma"): ["sigma", "sigma tandem", "sigma ii", "sigma 2"],
    ("UPT", "Tandem Vector"): ["tandem vector", "vector tandem", "vector ii tandem", "tandem vector ii"],
    ("UPT", "VR-360"): ["vr-360", "vr360", "vr 360", "vtc-iii", "vtc iii"],
    ("Vigil", "Vigil I"): ["vigil i", "vigil 1", "vigil one"],
    ("Vigil", "Vigil II"): ["vigil ii", "vigil 2", "ii", "2"],
    ("Vigil", "Vigil 2+"): ["vigil 2+", "vigil ii+", "vigil ii +", "vigil 2 +", "ii+", "2+"],
    ("Vigil", "Vigil Cuatro"): ["vigil cuatro", "cuatro", "vigil 4", "vigil iv"],
    ("Vigil", "Vigil (model not stated)"): ["vigil", ""],
    ("Airtec (CYPRES)", "CYPRES 2"): ["cypres 2", "cypres2", "cypres ii", "c2"],
    ("Airtec (CYPRES)", "CYPRES 3"): ["cypres 3", "cypres3"],
    ("Performance Designs", "Optimum"): ["optimum", "pd optimum"],
    ("Performance Designs", "PD Reserve"): ["pd reserve", "pdr", "pdr126", "pd-r"],
    ("Performance Designs", "Smart"): ["smart"],
    ("Sun Path", "Javelin Odyssey"): ["javelin odyssey", "odyssey", "ja101"],
    ("Sun Path", "Javelin"): ["javelin", "javelin legacy", "student javelin", "student odyssey"],
    ("Aerodyne", "Icon"): ["icon", "icon nexgen", "icon pre-nexgen"],
    ("Mirage", "G4"): ["g4", "g4.1", "mirage g4"],
    ("Sunrise (Wings)", "Wings"): ["wings"],
}

# ------------------------------------------------------------------ service-life rules
# kind: life (unit/canopy total life), battery, cutter_life, maintenance (mandatory or recommended at given ages),
#       advisory (a manufacturer statement or recommendation with no countable hard limit: shown as information only).
# months are counted from the field named in ``from`` (dom = the component's date of manufacture).
LIFE_RULES = [
    # ---- reserve / emergency parachute and harness/container service life (owner request HHIO-RG-013-B-001, 2026-12-14)
    {"ref": "LR-MARS-ATL-LIFE", "slot": "reserve", "mfr": "MarS (m2)", "models": [], "kind": "life", "months": 180, "from": "dom",
     "mandatory": True, "warn_months": 12,
     "text": "MarS ATL emergency parachutes (ATL-88, ATL-88/90, ATL-88/92-S, ATL-88/98-S and the -1 ETSO versions): standard "
             "service life 15 years from the date of manufacture. The manufacturer can extend it after inspecting and testing the "
             "parachute, by at most 2 years at a time and to 20 years in total; it must be sent before the 15 years run out. "
             "Record an extension as a service event ('Service life extended by the manufacturer') with the new end date.",
     "source": "MarS a.s. Service Bulletin M ATL-02-08, Prolongation of the ATL Emergency Parachutes Service Life",
     "source_url": "https://aeroclub.at/uploads/download/SM090301.pdf", "status": "Verified"},
    {"ref": "LR-MARS-HARNESS-LIFE", "slot": "harness", "mfr": "MarS (m2)", "models": [], "kind": "life", "months": 180, "from": "dom",
     "mandatory": True, "warn_months": 12,
     "text": "MarS: maximum service life of harnesses with packing panels, containers, pilot chutes and other parts 15 years; "
             "parts containing rubber 5 years; reserve parachutes 15 years; main canopies not specified.",
     "source": "MarS a.s. Service Bulletin 1/01/2003, Service Life of the Parts of Parachute Equipment (10 Jan 2003) - copy held by "
               "the APF; not yet read from a clean original, so it warns only",
     "source_url": "https://www.apf.com.au/ArticleDocuments/1406/Sb1012003aj1_Service_Life.pdf.aspx?Embed=Y", "status": "Needs review"},
    {"ref": "LR-PD-RESERVE-RECERT", "slot": "reserve", "mfr": "Performance Designs", "models": [], "kind": "advisory",
     "mandatory": True,
     "text": "PD reserves: no maximum service life is set (condition based), but after 40 repacks or 25 deployments, as logged on the "
             "canopy's packing/deployment label, the reserve must have its permeability tested and be recertified by the factory "
             "before further use. Check the label count at every repack.",
     "source": "Performance Designs Ram Air Reserve Parachute Manual MAN-0012 Rev. I (canopy packing / deployment log; service life)",
     "source_url": "https://www.performancedesigns.com/_files/ugd/cc1125_06023df2cc194effb4d165ff0c5ed2fb.pdf", "status": "Verified"},
    {"ref": "LR-STRONG-SERVICE-LIFE", "slot": "harness", "mfr": "Strong", "models": [], "kind": "advisory", "mandatory": False,
     "text": "Strong / Paradigm: no service life on Tandem, Para-Cushion or sport systems; airworthiness is the rigger's call at "
             "each repack. Paradigm recommends returning the parachute to the factory every 5 to 8 years for a complete "
             "inspection and any updates.",
     "source": "Paradigm Parachute and Defense (Strong), Service Life of Parachute Equipment (8 Dec 2023)",
     "source_url": "https://strongparachutes.com/Portals/strong/docs/Documentation/Repairs/Service%20Life.pdf", "status": "Verified"},
    {"ref": "LR-STRONG-RESERVE-LIFE", "slot": "reserve", "mfr": "Strong", "models": [], "kind": "advisory", "mandatory": False,
     "text": "Strong / Paradigm: no service life on its parachutes; factory inspection recommended every 5 to 8 years.",
     "source": "Paradigm Parachute and Defense (Strong), Service Life of Parachute Equipment (8 Dec 2023)",
     "source_url": "https://strongparachutes.com/Portals/strong/docs/Documentation/Repairs/Service%20Life.pdf", "status": "Verified"},
    {"ref": "LR-PRECISION-RESERVE", "slot": "reserve", "mfr": "Precision Aerodynamics", "models": [], "kind": "advisory",
     "mandatory": False,
     "text": "Precision reserves carry no service life limit (FAA sets none in the USA); airworthiness is by inspection and condition. "
             "Storage 60-80 F, 30-60% RH, no UV.",
     "source": "Precision Aerodynamics, Extended Repack Cycles and Service Life Limitations for Precision Reserve Canopies",
     "source_url": "https://paraorg.dfv.aero/uploads/service_life_limitations_and_extended_repack_cycles_for_precision_aerodynamics_reserve_parachute_canopies_-2-.pdf",
     "status": "Verified"},
    {"ref": "LR-FIREBIRD-LIFE", "slot": "harness", "mfr": "Firebird", "models": [], "kind": "advisory", "mandatory": False,
     "text": "Firebird USA: the 20-year life some Firebird GmbH products were built with does not apply as a fixed limit; continued "
             "use is decided by an FAA Master Rigger at each 180-day repack.",
     "source": "Firebird USA LLC Service Bulletin SB 2018/002, Canopy, Harness and Container Life Limits",
     "source_url": "https://www.flyfirebird.com/fb/sites/default/files/downloads/technical-data/SB-Lifelimits032018.pdf",
     "status": "Needs review"},
    {"ref": "LR-UPT-SIGMA-RESERVE-USES", "slot": "reserve", "mfr": "UPT", "models": [], "kind": "advisory", "mandatory": True,
     "text": "UPT tandem reserve components: Sigma 2 and VR-360/VTC II reserve canopies limited to 25 uses, 40 pack jobs or when all "
             "placard boxes are marked, whichever comes first; reserve pilot chute and Skyhook/RSL limited to 25 uses; a VR-360/VTC "
             "reserve without the inspection-box placard must be inspected, tested and re-certified by UPT after 20 years. At a "
             "limit the component is no longer certified (return to UPT for possible recertification). Check the placard at every repack.",
     "source": "UPT Sigma II Tandem Owner's Manual Man013 Rev 4.2 (11 Aug 2026), Reserve Component Lifespans",
     "source_url": "https://uptvector.com/wp-content/uploads/2026/06/Man013-Rev4-SigmaII-Tandem-Owners-Manual.pdf", "status": "Verified"},
    {"ref": "LR-UPT-TANDEM-LIFETIME", "slot": "harness", "mfr": "UPT", "models": ["Tandem Vector"], "kind": "advisory",
     "mandatory": False,
     "text": "Relative Workshop recommended lifetimes for Tandem Vector components: suspension lines every 200-300 jumps, main "
             "canopy after 600 jumps, drogue centreline every 300, drogue every 600, harness/container inspection every 200 and "
             "replacement every 1000 jumps, reserve canopy limited to 20 uses.",
     "source": "Relative Workshop PSB#081893, Recommended Lifetime on Vector Tandem Components (18 Aug 1993)",
     "source_url": "https://www.pia.com/wp-content/uploads/SB_PSB08189318.pdf", "status": "Verified"},
    {"ref": "LR-VIGIL-LIFE", "slot": "aad", "mfr": "Vigil", "models": [], "kind": "life", "months": 240, "from": "dom",
     "mandatory": True, "warn_months": 6,
     "text": "Vigil unit service life: 20 years from the unit's date of manufacture. Past this the AAD is unusable.",
     "source": "AAD PIB-01-2026 Rev. 1 (6 May 2026); Vigil 2+ and Cuatro user's manuals, section 10",
     "source_url": "https://www.pia.com/wp-content/uploads/PIB-01-2026-Vigil-Cutter-Service-Life-Rev.-1.pdf", "status": "Verified"},
    {"ref": "LR-VIGIL-CUTTER", "slot": "aad", "mfr": "Vigil", "models": [], "kind": "cutter_life", "months": 246, "from": "cutter_dom",
     "mandatory": True, "before_next_repack": True, "warn_months": 6,
     "text": "Vigil cutter service life: 20 years + 6 months from the cutter's date of manufacture. If the cutter's end of life "
             "comes before the next mandatory reserve repack, the cutter must be replaced at the current repack.",
     "source": "AAD PIB-01-2026 Rev. 1 (6 May 2026)",
     "source_url": "https://www.pia.com/wp-content/uploads/PIB-01-2026-Vigil-Cutter-Service-Life-Rev.-1.pdf", "status": "Verified"},
    {"ref": "LR-VIGIL-BATT-2", "slot": "aad", "mfr": "Vigil", "models": ["Vigil I", "Vigil II", "Vigil 2+"], "kind": "battery",
     "months": 123, "from": "dom", "mandatory": True, "warn_months": 6,
     "text": "Vigil I, II and 2+ batteries must be replaced after 10 years + maximum 3 months from the Vigil's date of manufacture, "
             "or at once on 'Bat Low' / 'Bat Rpl'. Factory replacement only (AAD Belgium or Vigil America). After a replacement, "
             "enter the new battery due date from the service card.",
     "source": "AAD Product Advisory ADV-01-2017 (30 Jan 2017); Vigil 2+ user's manual v2.0.3 section 5.2",
     "source_url": "https://www.pia.com/wp-content/uploads/PRODUCT-ADV-01-2017-1.pdf", "status": "Verified"},
    {"ref": "LR-VIGIL-BATT-CUATRO", "slot": "aad", "mfr": "Vigil", "models": ["Vigil Cuatro"], "kind": "battery",
     "months": 144, "from": "dom", "mandatory": True, "warn_from_months": 96,
     "text": "Vigil Cuatro battery: mandatory replacement between 8 and at the latest 12 years after the Vigil's date of manufacture "
             "(units installed from October 2018). Factory replacement only.",
     "source": "Vigil Cuatro user's manual US v2021.05, section 5.2",
     "source_url": "https://paraorg.dfv.aero/uploads/vigil-cuatro-users-manual-us-v2021.05.pdf", "status": "Verified"},
    {"ref": "LR-CYPRES-2015", "slot": "aad", "mfr": "Airtec (CYPRES)", "models": [], "kind": "life", "months": 150, "from": "dom",
     "dom_to": "2015-12-31", "mandatory": True, "warn_months": 6,
     "text": "CYPRES made 2015 or earlier: 12.5-year service life; maintenance at 4 and 8 years is mandatory.",
     "source": "cypres.aero 'Which conditions apply to my unit?' (27 May 2019); Airtec maintenance press release (Apr 2016)",
     "source_url": "https://www.cypres.aero/?p=7225", "status": "Verified"},
    {"ref": "LR-CYPRES-2015-MAINT", "slot": "aad", "mfr": "Airtec (CYPRES)", "models": [], "kind": "maintenance", "ages": [48, 96],
     "window_months": 6, "from": "dom", "dom_to": "2015-12-31", "mandatory": True,
     "text": "CYPRES made 2015 or earlier: mandatory maintenance at 4 and 8 years after DOM (window plus or minus 6 months). "
             "Record each maintenance under 'Service events'.",
     "source": "cypres.aero 'Which conditions apply to my unit?'; CYPRES maintenance FAQ (13 May 2016)",
     "source_url": "https://www.cypres.aero/wp-content/uploads/2016/07/2016-05-13-EN-maintenance-FAQ.pdf", "status": "Verified"},
    {"ref": "LR-CYPRES-2016", "slot": "aad", "mfr": "Airtec (CYPRES)", "models": [], "kind": "life", "months": 150, "from": "dom",
     "dom_from": "2016-01-01", "dom_to": "2016-12-31", "mandatory": True, "warn_months": 6,
     "text": "CYPRES made in 2016: 12.5-year service life; maintenance at 4 and 8 years is voluntary (highly recommended).",
     "source": "cypres.aero 'Which conditions apply to my unit?'", "source_url": "https://www.cypres.aero/?p=7225", "status": "Verified"},
    {"ref": "LR-CYPRES-2017", "slot": "aad", "mfr": "Airtec (CYPRES)", "models": [], "kind": "life", "months": 186, "from": "dom",
     "dom_from": "2017-01-01", "mandatory": True, "warn_months": 6,
     "text": "CYPRES made January 2017 or later: 15.5-year service life; maintenance at 5 and 10 years is voluntary (recommended).",
     "source": "cypres.aero 'Which conditions apply to my unit?'; CYPRES newsletter 'Service life extension' (26 Jan 2017)",
     "source_url": "https://www.cypres.aero/?p=7225", "status": "Verified"},
    {"ref": "LR-CYPRES-2017-MAINT", "slot": "aad", "mfr": "Airtec (CYPRES)", "models": [], "kind": "maintenance", "ages": [60, 120],
     "window_months": 6, "from": "dom", "dom_from": "2017-01-01", "mandatory": False,
     "text": "CYPRES made January 2017 or later: recommended (not mandatory) maintenance at 5 and 10 years.",
     "source": "CYPRES newsletter 'Service life extension' (26 Jan 2017)",
     "source_url": "https://pia.com/wp-content/uploads/20170126_CYPRES_Newsletter_Service_Life_extension.pdf", "status": "Verified"},
]

# ------------------------------------------------------------------ applicability of library documents
# Keyed by the library ref (the MDC library's ADSB-NNNN numbers are kept). Missing keys stay "Needs review".
# match: slot + mfr (+ models) and optional DOM/serial limits. certainty "definite" = the match alone proves it applies;
# "possible" = a part we don't track decides it, so a rigger must record Complied or Not applicable.
SPSB009_SERIALS = "38159 38231 38453 38523 38589 38753 38799 38800 38860 38890 38891 38892 38893 38894 38895 38896 38897 38898 38899 38900 38901 38902 38903 38904 38905 38906 38907 38908 38909 38910 38912 38913 38923 38924 38925 38943 38945 38946 38947 38953 38959 38960 38961 38963 38964 38967 38968 38970 38971 38972 38973 38975 38976 38978 38979 38980 38982 38984 38985 38986 38987 38988 38989 38990 38991 38992 38993 38994 38995 38996 38997 38999 39013 39014 39021 39022 39023 39024 39025 39026 39027 39028 39029 39030 39031 39032 39033 39034 39035 39036 39037 39038 39039 39040 39041 39042 39043 39044 39045 39046 39047 39048 39049 39050 39051 39054 39055 39056 39058 39060 39061 39063 39064 39066 39070 39076 39083 39087 39089 39118 39165 39419 39499 39527"

RULES = {
    "ADSB-0001": {"slot": "harness", "mfr": "UPT", "models": ["Vector 3 SE"], "dom_from": "2013-05-01", "dom_to": "2021-01-31",
                  "certainty": "definite", "mandatory": True, "deadline": "before_next_jump", "status": "Verified",
                  "action": "Before the next jump: modify the reserve pin cover bottom tuck tab per UPT INSTRUCT-064 Rev 1, or at the "
                            "next reserve packing replace the reserve pin cover per UPT INSTRUCT-065 Rev 0."},
    "ADSB-0002": {"slot": "reserve", "mfr": "MarS (m2)", "models": ["ATL-88/90-1B"], "certainty": "definite", "mandatory": True,
                  "deadline": "before_next_jump", "status": "Verified", "action": "Remove from service (FAA AD 2022-07-05)."},
    "ADSB-0006": {"slot": "harness", "mfr": "UPT", "models": [], "certainty": "possible", "mandatory": True, "deadline": "next_repack",
                  "status": "Verified", "action": "Check the white sleeve on a Spectra reserve ripcord (part 024-029-001..008). Lots "
                  "UPT-2014-01, -08, -10, -11 and UPT-2015-02, -03, -03a..d are affected; lot UPT-2015-04 and later are not. "
                  "Affected ripcords: follow PSB 2015-01."},
    "ADSB-0007": {"slot": "harness", "mfr": "UPT", "models": ["Sigma"], "certainty": "possible", "mandatory": True, "deadline": "next_repack",
                  "status": "Verified", "action": "Tandem student harness model TV3-SH (orange warning label): fit the Retractable "
                  "Y-Strap (part 043-001-005) per SB 20132005."},
    "ADSB-0008": {"slot": "harness", "mfr": "UPT", "models": ["Vector 3", "Vector 3 SE", "Vector (model not stated)"], "certainty": "possible",
                  "mandatory": True, "deadline": "next_repack", "status": "Verified",
                  "action": "If fitted with a bungee 'Reserve Staging Loop' with support washer: remove the washer, tie the double "
                            "overhand knot (staging loop 1 in / 25 mm shorter than the closing loop), inspect the closing loop."},
    "ADSB-0009": {"slot": "harness", "mfr": "UPT", "models": ["Vector 3", "Vector 3 SE"], "certainty": "definite", "mandatory": False,
                  "deadline": "next_repack", "status": "Verified",
                  "action": "Advisory: inspect the top diagonal attachment stitching on Vector 3 sport and SE student containers."},
    "ADSB-0010": {"slot": "harness", "mfr": "UPT", "models": [], "also": {"slot": "aad", "mfr": "Aviacom (Argus)"}, "certainty": "definite",
                  "mandatory": True, "deadline": "before_next_jump", "status": "Verified",
                  "action": "UPT withdrew approval of Argus AADs in all UPT harness/containers. Remove the Argus."},
    "ADSB-0012": {"slot": "reserve", "mfr": "UPT", "models": ["VR-360"], "sn_prefix": "VR360", "sn_from": 1, "sn_to": 5353,
                  "certainty": "definite", "mandatory": True, "deadline": "next_repack", "status": "Verified",
                  "action": "Inspect A-line attachment tabs and steering lines per PD SB 002 / RW SB 230505 (Group A: VR360-004801 to "
                            "-005353, built on or after 1 Jul 2003; Group B: VR360-000001 to -004800). Unknown serial: check the data panel."},
    "ADSB-0013": {"slot": "reserve", "mfr": "UPT", "models": ["VR-360"], "sn_prefix": "VR360", "sn_from": 1, "sn_to": 5353,
                  "certainty": "definite", "mandatory": True, "deadline": "next_repack", "status": "Verified",
                  "action": "Cover letter to PD SB 002 / RW SB 230505: same inspection; report Group A results to UPT."},
    "ADSB-0014": {"slot": "harness", "mfr": "UPT", "models": [], "dom_from": "2003-10-12", "dom_to": "2003-12-01", "certainty": "possible",
                  "mandatory": True, "deadline": "before_next_jump", "status": "Verified",
                  "action": "Skyhook-equipped rigs shipped 12 Oct - 1 Dec 2003: inspect that the Skyhook is sewn to the freebag bridle "
                            "the right way round."},
    "ADSB-0015": {"slot": "harness", "mfr": "*", "models": [], "dom_from": "2001-11-28", "dom_to": "2003-07-15", "certainty": "possible",
                  "mandatory": True, "deadline": "before_next_jump", "status": "Verified",
                  "action": "Capewell ripcord pins/ripcords supplied 28 Nov 2001 - 15 Jul 2003 (MS70107, PS70107, 61C4304, 55A6480): "
                            "one-time pin test (Test 1 or 2) by a senior or master rigger."},
    "ADSB-0016": {"slot": "harness", "mfr": "UPT", "models": ["Sigma"], "certainty": "definite", "mandatory": False, "deadline": "none",
                  "status": "Verified", "action": "Recommended only: tandem component lifetimes (lines 200-300 jumps, main 600, drogue "
                  "centreline 300, drogue 600, H/C inspection every 200, H/C replacement 1000 jumps, reserve 20 uses)."},
    "ADSB-0018": {"slot": "harness", "mfr": "*", "models": [], "certainty": "definite", "mandatory": False, "deadline": "none",
                  "status": "Verified", "action": "Recommended: operate and inspect the 3-ring release every month and after abuse."},
    "ADSB-0019": {"slot": "aad", "mfr": "Vigil", "models": [], "certainty": "definite", "mandatory": True, "deadline": "next_repack",
                  "status": "Verified", "life_rule": "LR-VIGIL-CUTTER",
                  "action": "Track the cutter date of manufacture. A cutter may not be used past 20 years + 6 months from its DOM; "
                            "replace it at this repack if its end of life comes before the next one. (Checked automatically by the "
                            "cutter life rule.)"},
    "ADSB-0020": {"slot": "aad", "mfr": "Vigil", "models": ["Vigil II"], "sn_from": 16000, "sn_to": 21999, "certainty": "possible",
                  "mandatory": True, "deadline": "date", "deadline_date": "2019-12-31", "status": "Verified",
                  "action": "Vigil II serials 16000-21999 (not all affected): check the serial at https://www.vigil.aero/psb-check/ . "
                            "Affected units: factory inspection (was due by 31 Dec 2019)."},
    "ADSB-0022": {"slot": "aad", "mfr": "Vigil", "models": ["Vigil I", "Vigil II", "Vigil 2+"], "certainty": "definite", "mandatory": True,
                  "deadline": "none", "status": "Verified", "life_rule": "LR-VIGIL-BATT-2",
                  "action": "Battery replacement at 10 years + max 3 months from DOM (factory only). Checked automatically by the battery rule."},
    "ADSB-0023": {"slot": "aad", "mfr": "Vigil", "models": [], "cutter_dom_from": "2015-03-01", "cutter_dom_to": "2015-07-31",
                  "certainty": "definite", "mandatory": True, "deadline": "before_next_jump", "status": "Verified",
                  "action": "Cutters made 03/2015 - 07/2015: return for factory inspection and replace every closing loop used with it. "
                            "Inspected cutters carry a blue paint dot and a stamped service card."},
    "ADSB-0024": {"slot": "aad", "mfr": "Airtec (CYPRES)", "models": ["CYPRES 2"], "dom_from": "2009-02-01", "dom_to": "2012-12-31",
                  "certainty": "definite", "mandatory": True, "deadline": "before_next_jump", "status": "Verified",
                  "action": "Click the control unit button after switch-on before every jump and confirm the red LED flash, until the "
                            "unit has had the update at maintenance. Record 'Complied' once the update is done."},
    "ADSB-0029": {"slot": "aad", "mfr": "Airtec (CYPRES)", "models": [], "certainty": "definite", "mandatory": False, "deadline": "none",
                  "status": "Verified", "life_rule": "LR-CYPRES-2016",
                  "action": "Information: maintenance is highly recommended, not mandatory, for civilian CYPRES made from 1 Jan 2016."},
    "ADSB-0033": {"slot": "harness", "mfr": "Aerodyne", "models": ["Icon"], "certainty": "definite", "mandatory": True,
                  "deadline": "before_next_jump", "status": "Verified",
                  "action": "AAD cutter must be above the reserve pilot chute (NexGen IX-I1..I5/S5 and IX-I1L..I4L: flap #3; Pre-NexGen "
                            "IN-I1..I5: flap #2 without MARD, flap #3 with MARD)."},
    "ADSB-0035": {"slot": "harness", "mfr": "Aerodyne", "models": ["Icon"], "certainty": "possible", "mandatory": True, "deadline": "date",
                  "deadline_date": "2018-04-30", "status": "Verified",
                  "action": "Semi-stowless D-bags with side tuck tabs and magnetic mouth closure sold Jun 2015 - 31 Oct 2017: exchange."},
    "ADSB-0037": {"slot": "harness", "mfr": "Sunrise (Wings)", "models": ["Wings"], "certainty": "possible", "mandatory": True,
                  "deadline": "next_repack", "status": "Verified",
                  "action": "Wings with RSL and Reserve Boost MARD: modify the Reserve Boost assembly (SB 081018) at or before the next repack."},
    "ADSB-0050": {"slot": "harness", "mfr": "Sun Path", "models": ["Javelin Odyssey"], "sn_list": SPSB009_SERIALS, "certainty": "definite",
                  "mandatory": True, "deadline": "before_next_jump", "status": "Verified",
                  "action": "Recalled PS70104 housings (124 listed serials): inspect before next jump; replace the housing at the next "
                            "repack (senior/master rigger)."},
    "ADSB-0051": {"slot": "harness", "mfr": "Sun Path", "models": [], "dom_from": "2009-01-01", "dom_to": "2013-02-28", "certainty": "definite",
                  "mandatory": True, "deadline": "next_repack", "status": "Verified",
                  "action": "Main release handle JP068-1: inspect release cable lengths (systems made 1/2009 - 2/2013)."},
    "ADSB-0052": {"slot": "harness", "mfr": "Sun Path", "models": [], "dom_to": "2005-12-31", "certainty": "possible", "mandatory": True,
                  "deadline": "next_repack", "status": "Verified",
                  "action": "Soft ripcord pad/handle SPJ-001-1 with flat plastic stiffener and steel oval insert (systems before 1 Jan 2006): inspect."},
    "ADSB-0053": {"slot": "harness", "mfr": "Sun Path", "models": [], "also": {"slot": "aad", "mfr": "Aviacom (Argus)"}, "certainty": "definite",
                  "mandatory": True, "deadline": "before_next_jump", "status": "Verified",
                  "action": "Sun Path withdrew approval of Argus AADs in Javelin/Odyssey/Legacy/Student systems. Remove the Argus."},
    "ADSB-0055": {"slot": "harness", "mfr": "Mirage", "models": [], "certainty": "definite", "mandatory": False, "deadline": "none",
                  "status": "Verified", "action": "Advisory: Mirage's notice on installing and using an AAD in G3, G4.1 and RTS containers."},
}

# ------------------------------------------------------------------ pages watched by the weekly update check
SOURCES = [
    {"name": "FAA airworthiness directives (Federal Register) - parachutes", "kind": "federal_register",
     "url": "https://www.federalregister.gov/api/v1/documents.json"},
    {"name": "PIA service bulletins", "kind": "page", "url": "https://www.pia.com/resources/service-bulletins/"},
    {"name": "UPT product service bulletins", "kind": "page", "url": "https://uptvector.com/product-service-bulletins/"},
    {"name": "Vigil news and bulletins", "kind": "page", "url": "https://www.vigil.aero/"},
    {"name": "CYPRES news", "kind": "page", "url": "https://www.cypres.aero/"},
    {"name": "Performance Designs safety notices", "kind": "page", "url": "https://www.performancedesigns.com/"},
]
