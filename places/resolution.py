"""Turn a start or finish location into a point in the contiguous US (ADR 0006, ADR 0025).

Plain Python with no Django imports. No external call: places come from the Census Gazetteer
and the area of the contiguous US from a committed file, both loaded once per process.
"""

from __future__ import annotations

from dataclasses import dataclass

from places.errors import OutsideContiguousUS
from places.gazetteer import Gazetteer
from places.parsing import Coordinates, parse_location
from places.territory import Territory


@dataclass(frozen=True)
class ResolvedLocation:
    lat: float
    lon: float
    label: str  # "Nashville, TN" for a place, "36.16,-86.78" for a point


def resolve(text: str, gazetteer: Gazetteer, territory: Territory) -> ResolvedLocation:
    """Raises a places.errors.LocationError when the text cannot be used."""
    parsed = parse_location(text)
    if isinstance(parsed, Coordinates):
        label = f"{parsed.lat:g},{parsed.lon:g}"
        if not territory.contains(parsed.lat, parsed.lon):
            raise OutsideContiguousUS(label)
        return ResolvedLocation(parsed.lat, parsed.lon, label)
    place = gazetteer.find(parsed.city, parsed.state)
    return ResolvedLocation(place.lat, place.lon, f"{place.name}, {place.state}")
