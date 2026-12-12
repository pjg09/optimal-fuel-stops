"""The stations as NumPy arrays for the corridor filter (ADR 0010, ADR 0027).

Built from the stations table on first use, once per process: the table is filled by
import_stations before the server starts (ADR 0022) and never changes while it runs. Building
them at startup is not possible, because `migrate` and `import_stations` load the apps too, before
the table exists or is filled.
"""

from __future__ import annotations

import functools
from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Decimal

import numpy as np

from planner.corridor import WIDTH_M
from stations.models import Station


@dataclass(frozen=True)
class StationArrays:
    stations: tuple[Station, ...]  # row i of every array is stations[i]
    lat: np.ndarray
    lon: np.ndarray
    width_m: np.ndarray  # corridor width for each station's location precision
    price: tuple[Decimal, ...]  # USD per gallon


def build(stations: Sequence[Station]) -> StationArrays:
    return StationArrays(
        stations=tuple(stations),
        lat=np.array([s.latitude for s in stations], dtype=float),
        lon=np.array([s.longitude for s in stations], dtype=float),
        width_m=np.array(
            [WIDTH_M[s.location_precision] for s in stations], dtype=float
        ),
        price=tuple(s.price for s in stations),
    )


@functools.cache
def station_arrays() -> StationArrays:
    return build(list(Station.objects.order_by("opis_id")))
