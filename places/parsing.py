"""Read a start or finish location written as "City, ST" or "lat,lon" (ADR 0006).

Plain Python with no Django imports. This module only reads the text: whether the place exists
or the point is inside the contiguous US is decided in places.resolution.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from places.errors import EXAMPLE, InvalidLocation, OutsideContiguousUS
from stations.normalization import CANADIAN_PROVINCES, CONTIGUOUS_US

MAX_LENGTH = 100

# Alaska, Hawaii and the territories: real places, but outside what the API serves.
OTHER_US = frozenset({"AK", "HI", "PR", "VI", "GU", "AS", "MP"})

# Decimal degrees, optionally signed, with or without a space after the comma. No exponents.
NUMBER = r"[+-]?\d{1,3}(?:\.\d+)?"
COORDINATES_RE = re.compile(rf"\s*({NUMBER})\s*,\s*({NUMBER})\s*")
PLACE_RE = re.compile(r"\s*([^,]+?)\s*,\s*([A-Za-z]{2})\s*")


@dataclass(frozen=True)
class Coordinates:
    lat: float
    lon: float


@dataclass(frozen=True)
class PlaceName:
    city: str  # inner whitespace collapsed, case kept
    state: str  # upper case postal code


def parse_location(text: str) -> Coordinates | PlaceName:
    if len(text) > MAX_LENGTH:
        raise InvalidLocation(f"A location has at most {MAX_LENGTH} characters.")

    if match := COORDINATES_RE.fullmatch(text):
        lat, lon = float(match[1]), float(match[2])
        if not (-90 <= lat <= 90 and -180 <= lon <= 180):
            raise InvalidLocation(
                f"'{text.strip()}' is not a valid point: write the latitude first (-90 to 90), "
                "then the longitude (-180 to 180)."
            )
        return Coordinates(lat, lon)

    if match := PLACE_RE.fullmatch(text):
        city, state = " ".join(match[1].split()), match[2].upper()
        if state in CONTIGUOUS_US:
            return PlaceName(city, state)
        if state in OTHER_US or state in CANADIAN_PROVINCES:
            raise OutsideContiguousUS(f"{city}, {state}")
        raise InvalidLocation(f"'{match[2]}' is not a US state code. {EXAMPLE}")

    raise InvalidLocation(f"'{text.strip()}' is not a location. {EXAMPLE}")
