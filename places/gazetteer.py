"""Resolve "City, ST" against the Census Gazetteer of places (ADR 0006, ADR 0025).

The places are the ones the station geolocation reads (incorporated places and census designated
places, ranked in that order), plus the consolidated cities of CONSOLIDATED_CITIES, which the
geolocation finds through OpenStreetMap instead. Names are compared by the same key.

Plain Python with no Django imports.
"""

from __future__ import annotations

import csv
from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass

from places.errors import LocationError, UnknownPlace
from stations.geolocation.places import place_key, read_census_places
from stations.normalization import CONTIGUOUS_US

# Gazetteer rows of consolidated city and county governments, and the name people use for them.
# Their LSAD codes ("00", "UG", "UC"...) are not read as places. Left out: counties without a
# city of the same name (Echols, Webster and Greeley County), and Louisville, KY, which the file
# also lists as an ordinary city.
CONSOLIDATED_CITIES = {
    ("CT", "Milford city (balance)"): "Milford",
    ("GA", "Athens-Clarke County unified government (balance)"): "Athens",
    ("GA", "Augusta-Richmond County consolidated government (balance)"): "Augusta",
    ("GA", "Cusseta-Chattahoochee County unified government"): "Cusseta",
    ("GA", "Georgetown-Quitman County unified government"): "Georgetown",
    ("GA", "Macon-Bibb County"): "Macon",
    ("IN", "Indianapolis city (balance)"): "Indianapolis",
    ("KY", "Lexington-Fayette urban county"): "Lexington",
    ("MT", "Anaconda-Deer Lodge County"): "Anaconda",
    ("MT", "Butte-Silver Bow (balance)"): "Butte",
    ("NJ", "Princeton"): "Princeton",
    ("NV", "Carson City"): "Carson City",
    ("TN", "Hartsville/Trousdale County"): "Hartsville",
    ("TN", "Lynchburg, Moore County metropolitan government"): "Lynchburg",
    ("TN", "Nashville-Davidson metropolitan government (balance)"): "Nashville",
    ("WV", "Ranson corporation"): "Ranson",
}
CONSOLIDATED_RANK = 0  # a city, like the incorporated places


class GazetteerError(ValueError):
    """The Gazetteer file does not have what this module expects."""


@dataclass(frozen=True)
class GazetteerPlace:
    name: str  # as the Gazetteer writes it, without its descriptor ("Dallas")
    state: str
    lat: float
    lon: float
    rank: int  # lower is more important


class AmbiguousPlace(LocationError):
    def __init__(self, text: str, candidates: list[GazetteerPlace]) -> None:
        super().__init__(
            f"'{text}' matches {len(candidates)} places. Use 'lat,lon' for the one you mean."
        )
        self.candidates = candidates


def read_gazetteer(lines: Iterable[str]) -> list[GazetteerPlace]:
    """Every place of the Gazetteer places file in the contiguous US."""
    rows = list(lines)
    places = [
        GazetteerPlace(name, state, place.lat, place.lon, place.rank)
        for state, name, place in read_census_places(rows)
        if state in CONTIGUOUS_US
    ]
    return places + _consolidated_cities(rows)


def _consolidated_cities(rows: list[str]) -> list[GazetteerPlace]:
    reader = csv.reader(rows, delimiter="|")
    header = [column.strip() for column in next(reader)]
    column = {name: index for index, name in enumerate(header)}
    found = {}
    for row in reader:
        key = (row[column["USPS"]].strip(), row[column["NAME"]].strip())
        if key in CONSOLIDATED_CITIES:
            found[key] = GazetteerPlace(
                CONSOLIDATED_CITIES[key],
                key[0],
                float(row[column["INTPTLAT"]]),
                float(row[column["INTPTLONG"]]),
                CONSOLIDATED_RANK,
            )
    missing = [
        f"{name}, {state}"
        for (state, name) in CONSOLIDATED_CITIES
        if (state, name) not in found
    ]
    if missing:
        raise GazetteerError(
            f"consolidated cities not in the file: {'; '.join(missing)}"
        )
    return list(found.values())


class Gazetteer:
    def __init__(self, places: Iterable[GazetteerPlace]) -> None:
        self.index: dict[tuple[str, str], list[GazetteerPlace]] = defaultdict(list)
        for place in places:
            self.index[place.state, place_key(place.name)].append(place)

    def find(self, city: str, state: str) -> GazetteerPlace:
        """The place called `city` in `state`.

        Among the places with the same key, the best ranked wins. If several tie, the one written
        exactly as `city` (ignoring case) wins. Otherwise the name is ambiguous.
        """
        candidates = self.index.get((state, place_key(city)), [])
        if not candidates:
            raise UnknownPlace(f"{city}, {state}")
        top = min(place.rank for place in candidates)
        best = [place for place in candidates if place.rank == top]
        if len(best) > 1:
            best = [p for p in best if p.name.casefold() == city.casefold()] or best
        if len(best) > 1:
            raise AmbiguousPlace(f"{city}, {state}", best)
        return best[0]
