"""Aircraft the cover steps offer, most common in Alaska first, then alphabetical. Lines starting with @ are the series with Forge products, built in
storefront_guide_default. Everything else is a model we would measure. List: aircraft covers project, 2027-01-02.
"""

from __future__ import annotations

# series: models. For a Cessna or Piper, what is in brackets after a model (years, serial numbers, how to tell it apart) shows under its name. A line without models is a single aircraft.
SERIES = """
Piper PA-18 Super Cub: PA-18-90 and 95, L-18C (90 hp, 1949 to 1961); PA-18-105 (1950 to 1953); PA-18-125, L-21A (1950 to 1952); PA-18-135, L-21B (1952 to 1954); PA-18-150 (1954 to 1994)
Cessna 180 / 185 Skywagon: 180 (1953 to 1954); 180, 180A (1955 to 1958); 180B (1959); 180C to 180F (1960 to 1963); 180G, 180H (1964 to 1972); 180J (1973 to 1976); 180K (1977 to 1981); 185, 185A to 185E, A185E (1961 to 1972); A185F (1973 to 1985)
Cessna 172 Skyhawk: 172 (1956 to 1959); 172A (1960); 172B, 172C (1961 to 1962); 172D to 172G (1963 to 1966); 172H (1967); 172I, 172K (1968 to 1970); 172L (1971 to 1972); 172M, 172N (1973 to 1980); 172P, 172Q (1981 to 1986); 172R, 172S (1996 and newer); R172K Hawk XP (1977 to 1981); 172RG Cutlass (1980 to 1985)
@c206
Piper Cruiser: J-4 Cub Coupe (open cylinders); J-4 Cub Coupe (closed cowl); J-5, J-5A, J-5B (1940 to 1942); J-5C, AE-1 (closed cowl, to 1946); PA-12 Super Cruiser (early round top windscreen); PA-12 Super Cruiser (late square top windscreen); PA-14 Family Cruiser (1947 to 1949)
Cessna 170: 170 (1948); 170A (1949 to 1951); 170B (1952); 170B (1953 to 1956)
Cessna 182 Skylane: 182, 182A (1956 to 1958); 182B (1959); 182C, 182D (1960 to 1961); 182E to 182G (1962 to 1964); 182H to 182M (1965 to 1969); 182N (1970 to 1971); 182P (1972 to 1976); 182Q, 182R, T182 (1977 to 1986); R182, TR182 (1978 to 1986); 182S (1997 to 2000); 182T, T182T (2001 and newer)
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
Cessna 120 / 140: 120, 140 early 1946 (serial 8001 to 8799); 120, 140 (1946 to 1949, serial 8800 and up); 140A (1949 to 1951)
Cessna 175 Skylark: 175 (1958 to 1959); 175A, 175B (1960 to 1961); 175C (1962); P172D (1963)
Cessna 177 Cardinal: 177 (1968); 177A (1969); 177B (1970 to 1972); 177B (1973 to 1978); 177RG (1971 to 1972); 177RG (1973 to 1978)
Cessna 190 / 195: 190 (1947 to 1953); 195, 195A (1947 to 1952); 195B (1952 to 1954)
Cessna 208: 208 Caravan (1984 and newer); 208B Grand Caravan (1986 and newer); 208B Grand Caravan EX (2013 and newer)
Cessna 210 Centurion: 210, 210A (1960 to 1961); 210B to 210F (1962 to 1966); 210G, 210H (1967 to 1968); 210J (1969); 210K (1970 to 1971); 210L, 210M (1972 to 1978); 210N (1979 to 1984); 210R (1985 to 1986); P210N, P210R (1978 to 1986)
Cessna 305 Bird Dog (L-19 / O-1): L-19, O-1 Bird Dog (1950 and newer)
Cessna 310: 310, 310A to 310C (1955 to 1959); 310D (1960); 310F (1961); 310G, 310H (1962 to 1963); 310I to 310K (1964 to 1966); 310L to 310Q (1967 to 1972, before serial 310Q0401); 310Q (1973 to 1974, serial 310Q0401 and up); 310R (1975 to 1981)
Cessna 336 / 337 Skymaster: 336 (1963 to 1964); 337 to 337D (1965 to 1969); 337E, 337F (1970 to 1972); 337G (1973 to 1975); 337G, 337H (1976 to 1980); P337G, P337H (1973 to 1980)
Cessna 340: 340, 340A (1972 to 1984)
Cessna 401 / 402: 402 and short-nose 401 (1967 to 1972); 402A, 402B (1969 to 1978); 402C (1979 to 1985)
Cessna 408: 408 SkyCourier (2022 and newer)
Cessna 421: 421, 421A (1968 to 1970); 421B (1971 to 1975); 421C (1976 to 1985)
Cessna 441: 441 Conquest II (1977 to 1986)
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
Piper Cub: J-2 (1936 to 1938); J-3 (1938 to 1947); L-4 and NE military J-3 (greenhouse windows); PA-11 Cub Special, L-18B (1947 to 1949)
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


def _model(series: str, text: str) -> tuple[str, str]:
    name, years = text.strip(), ""
    if series.startswith(("Cessna", "Piper")) and name.endswith(")"):
        name, years = name[:-1].split(" (", 1)
    return _make(series) + name, years[:1].upper() + years[1:]


def rows() -> list[tuple[str, list[tuple[str, str]]]]:
    """(series, [(full model name, years)]) in order."""
    out = []
    for line in filter(None, (x.strip() for x in SERIES.splitlines())):
        series, _, models = line.partition(": ")
        out.append((series, [_model(series, m) for m in models.split(";")] if models else []))
    return out
