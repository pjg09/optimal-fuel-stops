"""Where a city of the price list is (ADR 0023).

The city point is the city tier itself, and the centre around which the exit and intersection
tiers search. Sources, in order:

1. The US Census Gazetteer of places: incorporated places and census designated places, with
   an internal point each. Public domain, and the same file the API uses for "City, ST" input.
2. OpenStreetMap place nodes with the same name inside the station's state, for the cities the
   Gazetteer does not list under that name (unincorporated communities, consolidated cities).
3. The Census Gazetteer of county subdivisions, for townships and New England towns
   (Montague, NJ; Canton, MI). Last, because their point is the middle of the whole township.

Names are compared by a key that ignores case, accents, punctuation and spaces, and reads "ST",
"FT", "MT", "N", "S", "E" and "W" as "SAINT", "FORT", "MOUNT", "NORTH", "SOUTH", "EAST" and
"WEST". When a source has several places with the same key in a state and none ranks first, the
city is ambiguous in that source.
"""

from __future__ import annotations

import csv
import unicodedata
from collections import defaultdict
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from enum import StrEnum

ABBREVIATIONS = {
    "ST": "SAINT",
    "FT": "FORT",
    "MT": "MOUNT",
    "N": "NORTH",
    "S": "SOUTH",
    "E": "EAST",
    "W": "WEST",
}

# Gazetteer LSAD codes whose descriptor is the last word of the name ("Big Cabin town"). The
# rank prefers incorporated places over census designated places (CDP) with the same name.
CENSUS_DESCRIPTORS = {
    "25": ("city", 0),
    "43": ("town", 0),
    "47": ("village", 0),
    "21": ("borough", 0),
    "53": ("borough", 0),
    "37": ("municipality", 0),
    "57": ("CDP", 1),
}

# County subdivisions that are municipalities, by the last words of their name. Census county
# divisions (CCD), numbered districts and the like are not places a city name refers to.
SUBDIVISION_DESCRIPTORS = (
    "charter township",
    "township",
    "town",
    "borough",
    "city",
    "village",
    "plantation",
)

# OSM place values used, from the most to the least important.
OSM_PLACE_RANKS = {
    value: rank
    for rank, value in enumerate(
        (
            "city",
            "town",
            "village",
            "suburb",
            "hamlet",
            "quarter",
            "neighbourhood",
            "locality",
        )
    )
}


class CitySource(StrEnum):
    CENSUS = "census"
    OSM = "osm"
    CENSUS_SUBDIVISION = "census_subdivision"


@dataclass(frozen=True)
class Place:
    lat: float
    lon: float
    rank: int  # lower is more important, within one source


@dataclass(frozen=True)
class CityPoint:
    lat: float
    lon: float
    source: CitySource


@dataclass(frozen=True)
class CityLookup:
    point: CityPoint | None
    status: str  # a CitySource value, ambiguous or not_found


def place_key(name: str) -> str:
    """The form of a place name used to compare names from different sources."""
    ascii_name = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode()
    words = (
        ascii_name.upper().replace(".", " ").replace("-", " ").replace("'", "").split()
    )
    return "".join(ABBREVIATIONS.get(word, word) for word in words)


def read_census_places(lines: Iterable[str]) -> list[tuple[str, str, Place]]:
    """(state, name, place) for every usable row of the Gazetteer places file."""
    reader = csv.reader(lines, delimiter="|")
    header = [column.strip() for column in next(reader)]
    column = {name: index for index, name in enumerate(header)}
    places = []
    for row in reader:
        descriptor = CENSUS_DESCRIPTORS.get(row[column["LSAD"]].strip())
        if descriptor is None:
            continue  # consolidated governments and Puerto Rico: OSM covers their cities
        word, rank = descriptor
        name = row[column["NAME"]].strip().removesuffix(" " + word)
        place = Place(
            lat=float(row[column["INTPTLAT"]]),
            lon=float(row[column["INTPTLONG"]]),
            rank=rank,
        )
        places.append((row[column["USPS"]].strip(), name, place))
    return places


def read_census_subdivisions(lines: Iterable[str]) -> list[tuple[str, str, Place]]:
    """(state, name, place) for every municipality of the Gazetteer county subdivisions file."""
    reader = csv.reader(lines, delimiter="|")
    header = [column.strip() for column in next(reader)]
    column = {name: index for index, name in enumerate(header)}
    places = []
    for row in reader:
        full_name = row[column["NAME"]].strip()
        for descriptor in SUBDIVISION_DESCRIPTORS:
            if full_name.endswith(" " + descriptor):
                place = Place(
                    lat=float(row[column["INTPTLAT"]]),
                    lon=float(row[column["INTPTLONG"]]),
                    rank=0,
                )
                name = full_name.removesuffix(" " + descriptor)
                places.append((row[column["USPS"]].strip(), name, place))
                break
    return places


class CityLocator:
    """Finds the point of a (city, state) pair in each source in turn."""

    def __init__(
        self,
        census_places: Iterable[tuple[str, str, Place]],
        osm_places: Iterable[tuple[str, Place]],
        census_subdivisions: Iterable[tuple[str, str, Place]],
        in_state: Callable[[str, float, float], bool],
    ) -> None:
        """`in_state(state, lat, lon)` tells whether a point lies inside a state."""
        self.census = _by_state_and_key(census_places)
        self.osm: dict[str, list[Place]] = defaultdict(list)
        for name, place in osm_places:
            self.osm[place_key(name)].append(place)
        self.subdivisions = _by_state_and_key(census_subdivisions)
        self.in_state = in_state

    def locate(self, city: str, state: str) -> CityLookup:
        key = place_key(city)
        found_any = False
        for source, candidates in (
            (CitySource.CENSUS, self.census.get((state, key), [])),
            (
                CitySource.OSM,
                [
                    p
                    for p in self.osm.get(key, [])
                    if self.in_state(state, p.lat, p.lon)
                ],
            ),
            (CitySource.CENSUS_SUBDIVISION, self.subdivisions.get((state, key), [])),
        ):
            best = _single_best(candidates)
            if best is not None:
                return CityLookup(CityPoint(best.lat, best.lon, source), source.value)
            found_any = found_any or bool(candidates)
        return CityLookup(None, "ambiguous" if found_any else "not_found")


def _by_state_and_key(
    places: Iterable[tuple[str, str, Place]],
) -> dict[tuple[str, str], list[Place]]:
    index: dict[tuple[str, str], list[Place]] = defaultdict(list)
    for state, name, place in places:
        index[state, place_key(name)].append(place)
    return index


def _single_best(candidates: list[Place]) -> Place | None:
    """The candidate with the best rank, or None when there is none or several tie."""
    if not candidates:
        return None
    top = min(place.rank for place in candidates)
    best = [place for place in candidates if place.rank == top]
    return best[0] if len(best) == 1 else None
