"""Whether a point lies inside the contiguous United States (ADR 0025).

The area is the union of the OSM boundaries of the 48 contiguous states and DC, simplified and
committed as data/contiguous_states.geojson by `make export-states`. Simplifying each state on
its own leaves thin slivers between neighbours, so a point also counts when one of eight points
around it, MARGIN_M away, is inside a state.

Plain Python with no Django imports. The export command reads the OSM layer and writes the file.
"""

from __future__ import annotations

import math
from collections.abc import Iterable, Iterator

from stations.geolocation.geometry import (
    LocalProjection,
    Region,
    point_segment_distance,
)
from stations.geolocation.osm import read_features
from stations.normalization import CONTIGUOUS_US

SIMPLIFY_TOLERANCE_M = 100.0
MARGIN_M = 250.0  # wider than the slivers, which are at most twice the tolerance
COORDINATE_DECIMALS = 5  # about 1 m

Ring = list[list[float]]  # [lon, lat] pairs, closed, as GeoJSON writes them


def simplify_line(points: list[tuple[float, float]], tolerance: float) -> list[int]:
    """Indices of the points that Douglas-Peucker keeps, for planar (x, y) points.

    The first and last points are always kept. Between them, the point farthest from the
    straight line is kept when it is more than `tolerance` away, and both halves are simplified
    the same way. A stack replaces recursion: borders have tens of thousands of points.
    """
    keep = {0, len(points) - 1}
    stack = [(0, len(points) - 1)]
    while stack:
        first, last = stack.pop()
        farthest, distance = first, 0.0
        for index in range(first + 1, last):
            d, _ = point_segment_distance(points[index], points[first], points[last])
            if d > distance:
                farthest, distance = index, d
        if distance > tolerance:
            keep.add(farthest)
            stack.extend(((first, farthest), (farthest, last)))
    return sorted(keep)


def simplify_ring(ring: Ring, tolerance_m: float) -> Ring | None:
    """A closed ring simplified to `tolerance_m`, or None when too little of it is left.

    A closed ring starts and ends at the same point, so it is cut in two at the point farthest
    from its start and each half is simplified as a line. Distances are measured on a projection
    centred on the ring's mean latitude.
    """
    lat0 = sum(lat for _, lat in ring) / len(ring)
    projection = LocalProjection(lat0, 0.0)
    xy = [projection.to_xy(lat, lon) for lon, lat in ring]
    cut = max(range(len(xy)), key=lambda i: math.dist(xy[0], xy[i]))
    if cut == 0:
        return None  # every point is the same
    first_half = simplify_line(xy[: cut + 1], tolerance_m)
    second_half = simplify_line(xy[cut:], tolerance_m)
    kept = first_half + [cut + index for index in second_half[1:]]
    if len(kept) < 4:
        return None  # fewer than three distinct corners: not an area any more
    return [
        [round(ring[i][0], COORDINATE_DECIMALS), round(ring[i][1], COORDINATE_DECIMALS)]
        for i in kept
    ]


def contiguous_states(
    lines: Iterable[str], tolerance_m: float = SIMPLIFY_TOLERANCE_M
) -> dict:
    """A GeoJSON FeatureCollection of the simplified contiguous states in an OSM states layer.

    One MultiPolygon feature per state, with its postal code as the `state` property, in
    alphabetical order so that the file only changes when the data does.
    """
    found: dict[str, list[list[Ring]]] = {}
    for feature in read_features(lines):
        tags = feature["properties"]
        code = tags.get("ISO3166-2", "").removeprefix("US-")
        if tags.get("boundary") != "administrative" or code not in CONTIGUOUS_US:
            continue
        geometry = feature["geometry"]
        polygons = (
            [geometry["coordinates"]]
            if geometry["type"] == "Polygon"
            else geometry["coordinates"]
        )
        simplified = []
        for polygon in polygons:
            outer, *holes = (simplify_ring(ring, tolerance_m) for ring in polygon)
            if outer is not None:
                simplified.append(
                    [outer, *(hole for hole in holes if hole is not None)]
                )
        found[code] = simplified
    missing = sorted(CONTIGUOUS_US - found.keys())
    if missing:
        raise ValueError(f"no boundary in the OSM layer for: {', '.join(missing)}")
    return {
        "type": "FeatureCollection",
        "features": [
            {
                "type": "Feature",
                "properties": {"state": code},
                "geometry": {"type": "MultiPolygon", "coordinates": found[code]},
            }
            for code in sorted(found)
        ],
    }


class Territory:
    """The contiguous US as a set of state areas, read from the committed GeoJSON."""

    def __init__(self, collection: dict) -> None:
        self.states = {
            feature["properties"]["state"]: Region.from_geojson(feature["geometry"])
            for feature in collection["features"]
        }

    def contains(self, lat: float, lon: float) -> bool:
        return any(
            self._in_any_state(point_lat, point_lon)
            for point_lat, point_lon in _point_and_ring(lat, lon, MARGIN_M)
        )

    def _in_any_state(self, lat: float, lon: float) -> bool:
        return any(region.contains(lat, lon) for region in self.states.values())


def _point_and_ring(
    lat: float, lon: float, radius_m: float
) -> Iterator[tuple[float, float]]:
    """The point itself, then eight points `radius_m` around it, every 45 degrees."""
    yield lat, lon
    projection = LocalProjection(lat, lon)
    for step in range(8):
        angle = math.radians(45 * step)
        yield projection.to_latlon(
            radius_m * math.cos(angle), radius_m * math.sin(angle)
        )
