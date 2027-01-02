"""Aircraft the cover steps offer, most common in Alaska first, then alphabetical. Lines starting with @ are the series with Forge products, built in
storefront_guide_default. Everything else is a model we would measure. List: aircraft covers project, 2027-01-02.
"""

from __future__ import annotations

# series: models. A line without models is a single aircraft.
SERIES = """
Piper PA-18 Super Cub
Cessna 180 / 185: 180; 185 Skywagon
Cessna 172: 172 Skyhawk; 172RG; R172K Hawk XP; 172R; 172S
@c206
Piper Cruiser: J-4; J-5; PA-12 Super Cruiser; PA-14 Family Cruiser
Cessna 170: 170; 170A; 170B
Cessna 182: 182 Skylane; R182; T182
Piper short wing: PA-15 / 17 Vagabond; PA-16 Clipper; PA-20 Pacer; PA-22 Tri-Pacer and Colt
American Champion, Champion and Bellanca: Citabria; Champion 7GC; Decathlon; Scout
@c150
de Havilland: DHC-2 Beaver; DHC-3 Otter; DHC-6 Twin Otter
Maule: M-4; M-5; M-6; M-7
Taylorcraft: BC-12D; F-19; F-21; F-22
Aeronca: 7AC Champ; 11AC Chief; 15AC Sedan
Stinson: 108 Voyager and Station Wagon; 10 Voyager; L-5 Sentinel; Reliant
Aero Commander twins
Arctic Tern
Aviat Husky A-1
Beechcraft: Bonanza; Musketeer and Sundowner; Baron; Twin Bonanza; Model 18; King Air
Boeing Stearman
Britten-Norman Islander
Cessna 120 / 140: 120; 140; 140A
Cessna 175 Skylark
Cessna 177: 177 Cardinal; 177RG
Cessna 190 / 195: 190; 195
Cessna 208: 208 Caravan; 208B Grand Caravan
Cessna 210: 210 Centurion; T210; P210
Cessna 305 Bird Dog (L-19 / O-1)
Cessna twins: 310; 336 and 337 Skymaster; 340; 402; 408 SkyCourier; 421; 441
Cirrus: SR20; SR22
CubCrafters: Sport Cub; Carbon Cub; Top Cub; XCub
Diamond: DA20; DA40
Ercoupe, Alon and Forney
Fairchild 24
Found: Bush Hawk; Expedition
Gippsland GA8 Airvan
Globe Swift
Grumman: AA-1; AA-5 Traveler, Cheetah and Tiger; Goose; Widgeon
Helio: Courier (H-250, H-295, H-391, H-395); Super Courier; Stallion
Howard DGA-15
Interstate Cadet
Kit and homebuilt: Avid Flyer; Bearhawk; Bushcaddy; Challenger; Chinook; Glasair Sportsman and GlaStar; Just Aircraft Highlander and SuperSTOL; Kitfox; Long-EZ; Murphy Rebel; Other Murphy; Rans S-7 Courier; SeaRey; Super Cub replicas; Van’s RV series; Wag-Aero; Zenith CH 701 and CH 750
Lake: LA-4; Buccaneer; Renegade
Luscombe 8 Silvaire
Mooney M20
Navion
Noorduyn Norseman
Pilatus: PC-6 Porter; PC-12
Piper Cherokee: PA-28 Cherokee; PA-28 Warrior; PA-28 Archer; PA-28 Dakota; PA-28 Arrow
Piper Cherokee Six: PA-32 Cherokee Six; PA-32 Lance; PA-32 Saratoga
Piper Comanche: PA-24; PA-30 Twin Comanche
Piper Cub: J-3; PA-11 Cub Special
Piper twins: PA-23 Apache and Aztec; PA-31 Navajo and Chieftain; PA-34 Seneca
Pitts Special
Quest Kodiak 100
Republic RC-3 Seabee
Waco biplanes
Other aircraft
"""


def _make(series: str) -> str:
    """The name that goes in front of a model: "Cessna" for "Cessna 120 / 140"."""
    if series.startswith(("American", "Kit")):
        return ""
    return series.split()[0] + " " if series.startswith(("Cessna", "Piper")) else series + " "


def rows() -> list[tuple[str, list[str]]]:
    """(series, full model names) in order."""
    out = []
    for line in filter(None, (x.strip() for x in SERIES.splitlines())):
        series, _, models = line.partition(": ")
        out.append((series, [_make(series) + m.strip() for m in models.split(";")] if models else []))
    return out
