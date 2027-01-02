"""Aircraft the cover steps offer, in the order they show. Lines starting with @ are the series with Forge products, built in
storefront_guide_default. Everything else is a model we would measure. List: aircraft covers project, 2027-01-02.
"""

from __future__ import annotations

# series: models. A line without models is a single aircraft.
SERIES = """
Cessna 120 / 140: 120; 140; 140A
@c150
Cessna 170: 170; 170A; 170B
Cessna 172: 172 Skyhawk; 172RG; R172K Hawk XP; 172R; 172S
Cessna 175 Skylark
Cessna 177: 177 Cardinal; 177RG
Cessna 180 / 185: 180; 185 Skywagon
Cessna 182: 182 Skylane; R182; T182
Cessna 190 / 195: 190; 195
@c206
Cessna 208: 208 Caravan; 208B Grand Caravan
Cessna 210: 210 Centurion; T210; P210
Cessna 305 Bird Dog (L-19 / O-1)
Cessna twins: 310; 337 Skymaster; 402; 421
Piper Cub: J-3; PA-11 Cub Special
Piper PA-18 Super Cub
Piper Cruiser: J-4; J-5; PA-12 Super Cruiser; PA-14 Family Cruiser
Piper short wing: PA-15 / 17 Vagabond; PA-16 Clipper; PA-20 Pacer; PA-22 Tri-Pacer and Colt
Piper Comanche: PA-24; PA-30 Twin Comanche
Piper Cherokee: PA-28 Cherokee; PA-28 Warrior; PA-28 Archer; PA-28 Dakota; PA-28 Arrow
Piper Cherokee Six: PA-32 Cherokee Six; PA-32 Lance; PA-32 Saratoga
Piper twins: PA-23 Apache and Aztec; PA-31 Navajo and Chieftain; PA-34 Seneca
Aeronca: 7AC Champ; 11AC Chief; 15AC Sedan
American Champion / Bellanca: Citabria; Decathlon; Scout
Aviat Husky A-1
Beechcraft: Bonanza; Musketeer and Sundowner; Baron; Twin Bonanza; Model 18; King Air
Britten-Norman Islander
Cirrus: SR20; SR22
CubCrafters: Sport Cub; Carbon Cub; Top Cub; XCub
de Havilland: DHC-2 Beaver; DHC-3 Otter; DHC-6 Twin Otter
Diamond: DA20; DA40
Fairchild 24
Found: Bush Hawk; Expedition
Grumman: AA-1; AA-5 Traveler, Cheetah and Tiger; Goose; Widgeon
Helio Courier
Lake: LA-4; Buccaneer; Renegade
Luscombe 8 Silvaire
Maule: M-4; M-5; M-6; M-7
Mooney M20
Noorduyn Norseman
Pilatus: PC-6 Porter; PC-12
Quest Kodiak 100
Republic RC-3 Seabee
Stinson: 108 Voyager; L-5 Sentinel
Taylorcraft: BC-12D; F-19; F-21; F-22
Kit and homebuilt: Bearhawk; Bushcaddy; Glasair Sportsman and GlaStar; Just Aircraft Highlander and SuperSTOL; Kitfox; Murphy Rebel; Rans S-7 Courier; Van’s RV series; Zenith CH 701 and CH 750; Super Cub replicas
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
