"""Read data/station_locations.csv, the committed output of locate_stations (ADR 0023).

Plain Python with no Django imports, like the normalization of the price list. A malformed file
stops the import with its line number.
"""

from __future__ import annotations

import csv
import math
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path

from stations.geolocation.decisions import Precision

COLUMNS = ("opis_id", "latitude", "longitude", "location_precision")


class LocationsError(ValueError):
    """The locations file does not have the expected shape."""


@dataclass(frozen=True)
class Location:
    lat: float
    lon: float
    precision: Precision


def read_locations(path: Path) -> dict[int, Location]:
    with path.open(newline="", encoding="utf-8") as handle:
        return parse_locations(handle)


def parse_locations(lines: Iterable[str]) -> dict[int, Location]:
    reader = csv.DictReader(lines)
    if tuple(reader.fieldnames or ()) != COLUMNS:
        raise LocationsError(f"the header must be {','.join(COLUMNS)}")
    locations: dict[int, Location] = {}
    for row in reader:
        line = reader.line_num
        try:
            opis_id = int(row["opis_id"])
            lat, lon = float(row["latitude"]), float(row["longitude"])
            precision = Precision(row["location_precision"])
        except (TypeError, ValueError) as error:
            raise LocationsError(f"line {line}: {error}") from None
        if not (math.isfinite(lat) and math.isfinite(lon)):
            raise LocationsError(f"line {line}: coordinates must be finite numbers")
        if opis_id in locations:
            raise LocationsError(f"line {line}: OPIS ID {opis_id} appears twice")
        locations[opis_id] = Location(lat, lon, precision)
    return locations
