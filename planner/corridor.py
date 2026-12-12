"""Which stations lie along a route, and at which distance from its start (ADR 0009, ADR 0010).

Every station within the corridor width of its location precision is projected onto the route:
its position is the distance along the route, from the start, to the closest point of the route.

Lengths along the route are great-circle distances (haversine) between consecutive points of the
geometry, so a position and the route length come from the same measure. Distances from a station
to a segment are measured on an equirectangular projection centred on that segment, whose error is
negligible at the scale of a corridor.

The route is cut in chunks of consecutive segments. Each chunk only looks at the stations inside
its bounding box widened by the widest corridor, so most stations are never compared with most
segments. Everything is vectorised with NumPy.

Plain Python with no Django imports.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

EARTH_RADIUS_M = 6_371_008.8  # mean radius, as in the geolocation
METRES_PER_DEGREE = EARTH_RADIUS_M * np.pi / 180
METRES_PER_MILE = 1609.344
CHUNK_SEGMENTS = 256  # 18 ms for New York to Los Angeles (ADR 0027)

# How far from the route a station may be, by how precisely it is located (ADR 0027).
WIDTH_M = {
    "exit": 1 * METRES_PER_MILE,
    "intersection": 2 * METRES_PER_MILE,
    "city": 10 * METRES_PER_MILE,
}


@dataclass(frozen=True)
class Along:
    """Stations in the corridor, ordered by position along the route."""

    index: np.ndarray  # into the station arrays given to stations_along
    position_m: np.ndarray  # from the start of the route
    offset_m: np.ndarray  # from the route
    route_length_m: float


def cumulative_length_m(lat: np.ndarray, lon: np.ndarray) -> np.ndarray:
    """Distance along the polyline from its first point to each point, in metres."""
    phi, lam = np.radians(lat), np.radians(lon)
    a = (
        np.sin(np.diff(phi) / 2) ** 2
        + np.cos(phi[:-1]) * np.cos(phi[1:]) * np.sin(np.diff(lam) / 2) ** 2
    )
    steps = 2 * EARTH_RADIUS_M * np.arcsin(np.sqrt(a))
    return np.concatenate(([0.0], np.cumsum(steps)))


def stations_along(
    route: list[tuple[float, float]] | np.ndarray,
    station_lat: np.ndarray,
    station_lon: np.ndarray,
    width_m: np.ndarray,
) -> Along:
    """The stations within `width_m` (one width per station) of the route given as (lat, lon)."""
    points = np.asarray(route, dtype=float)
    if len(points) < 2:
        raise ValueError("a route needs at least two points")
    lat, lon = points[:, 0], points[:, 1]
    cumulative = cumulative_length_m(lat, lon)
    margin = float(width_m.max(initial=0.0))

    best_offset = np.full(station_lat.shape, np.inf)
    best_position = np.zeros(station_lat.shape)
    for first in range(0, len(points) - 1, CHUNK_SEGMENTS):
        last = min(first + CHUNK_SEGMENTS, len(points) - 1)  # segments first..last-1
        nearby = _in_box(
            lat[first : last + 1],
            lon[first : last + 1],
            station_lat,
            station_lon,
            margin,
        )
        if not nearby.size:
            continue
        offset, position = _project(
            lat[first : last + 1],
            lon[first : last + 1],
            cumulative[first : last + 1],
            station_lat[nearby],
            station_lon[nearby],
        )
        closer = (
            offset < best_offset[nearby]
        )  # on a tie the earlier part of the route wins
        best_offset[nearby[closer]] = offset[closer]
        best_position[nearby[closer]] = position[closer]

    inside = np.flatnonzero(best_offset <= width_m)
    order = inside[np.argsort(best_position[inside], kind="stable")]
    return Along(order, best_position[order], best_offset[order], float(cumulative[-1]))


def _in_box(
    lat: np.ndarray,
    lon: np.ndarray,
    station_lat: np.ndarray,
    station_lon: np.ndarray,
    margin_m: float,
) -> np.ndarray:
    """Indices of the stations inside the bounding box of the points, widened by `margin_m`.

    The box only saves work: it may let in stations outside the corridor, never leave one out, so
    the margin gets 1% and 1 m extra against rounding.
    """
    lat_margin = (margin_m * 1.01 + 1.0) / METRES_PER_DEGREE
    widest = np.cos(np.radians(np.abs(lat).max() + lat_margin))
    lon_margin = lat_margin / max(widest, 0.01)
    return np.flatnonzero(
        (station_lat >= lat.min() - lat_margin)
        & (station_lat <= lat.max() + lat_margin)
        & (station_lon >= lon.min() - lon_margin)
        & (station_lon <= lon.max() + lon_margin)
    )


def _project(
    lat: np.ndarray,
    lon: np.ndarray,
    cumulative: np.ndarray,
    station_lat: np.ndarray,
    station_lon: np.ndarray,
) -> tuple[np.ndarray, np.ndarray]:
    """Offset from the closest segment and position along the route, for each station.

    Arrays of stations go down the rows and segments across the columns.
    """
    kx = np.cos(np.radians((lat[:-1] + lat[1:]) / 2)) * METRES_PER_DEGREE
    segment_x = (lon[1:] - lon[:-1]) * kx
    segment_y = (lat[1:] - lat[:-1]) * METRES_PER_DEGREE
    station_x = (station_lon[:, None] - lon[None, :-1]) * kx
    station_y = (station_lat[:, None] - lat[None, :-1]) * METRES_PER_DEGREE

    length2 = segment_x**2 + segment_y**2
    along = (station_x * segment_x + station_y * segment_y) / np.where(
        length2 > 0, length2, 1.0
    )
    t = np.clip(along, 0.0, 1.0)  # 0 at the start of the segment, 1 at its end
    offsets = np.hypot(station_x - t * segment_x, station_y - t * segment_y)

    closest = np.argmin(offsets, axis=1)
    rows = np.arange(len(station_lat))
    segment_length = np.diff(cumulative)
    position = cumulative[closest] + t[rows, closest] * segment_length[closest]
    return offsets[rows, closest], position
