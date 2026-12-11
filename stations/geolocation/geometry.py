"""Distances and planar geometry for the geolocation of stations (ADR 0004).

Distances between two points use the haversine formula on a sphere. Work around one city
(clusters, road crossings) happens on an equirectangular projection in metres centred on the
city, whose error stays well below 1% within the 40 km radius the tiers search.

Ported from the geolocation pilot, plus the point-in-region test of the state check.
"""

from __future__ import annotations

import math
from collections import defaultdict
from collections.abc import Callable, Iterable
from itertools import pairwise, product

EARTH_RADIUS_M = 6_371_008.8  # mean radius

Point = tuple[float, float]  # (x, y) in metres on a LocalProjection
Segment = tuple[Point, Point]


def haversine_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Great-circle distance in metres between two points given in degrees."""
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * EARTH_RADIUS_M * math.asin(math.sqrt(a))


class LocalProjection:
    """Equirectangular projection in metres around an origin. Accurate within ~50 km."""

    def __init__(self, lat0: float, lon0: float) -> None:
        self.lat0, self.lon0 = lat0, lon0
        self.kx = EARTH_RADIUS_M * math.cos(math.radians(lat0)) * math.pi / 180
        self.ky = EARTH_RADIUS_M * math.pi / 180

    def to_xy(self, lat: float, lon: float) -> Point:
        return (lon - self.lon0) * self.kx, (lat - self.lat0) * self.ky

    def to_latlon(self, x: float, y: float) -> tuple[float, float]:
        return self.lat0 + y / self.ky, self.lon0 + x / self.kx


def point_segment_distance(p: Point, a: Point, b: Point) -> tuple[float, Point]:
    """Distance from `p` to segment `ab`, and the closest point of the segment."""
    dx, dy = b[0] - a[0], b[1] - a[1]
    length2 = dx * dx + dy * dy
    if length2 == 0:
        t = 0.0
    else:
        t = max(0.0, min(1.0, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / length2))
    closest = (a[0] + t * dx, a[1] + t * dy)
    return math.hypot(p[0] - closest[0], p[1] - closest[1]), closest


def segment_gap(s1: Segment, s2: Segment) -> tuple[float, Point]:
    """Shortest distance between two segments, and where it occurs.

    Where the segments cross, the distance is 0 and the point is the crossing. Otherwise the
    shortest distance is from an end of one segment to the other segment, and the point is
    halfway along it.
    """
    (p1, p2), (q1, q2) = s1, s2
    r = (p2[0] - p1[0], p2[1] - p1[1])
    s = (q2[0] - q1[0], q2[1] - q1[1])
    denominator = r[0] * s[1] - r[1] * s[0]
    if denominator != 0:  # not parallel
        qp = (q1[0] - p1[0], q1[1] - p1[1])
        t = (qp[0] * s[1] - qp[1] * s[0]) / denominator
        u = (qp[0] * r[1] - qp[1] * r[0]) / denominator
        if 0 <= t <= 1 and 0 <= u <= 1:
            return 0.0, (p1[0] + t * r[0], p1[1] + t * r[1])
    best: tuple[float, Point] = (math.inf, p1)
    for point, (a, b) in ((p1, s2), (p2, s2), (q1, s1), (q2, s1)):
        distance, closest = point_segment_distance(point, a, b)
        if distance < best[0]:
            best = (
                distance,
                ((point[0] + closest[0]) / 2, (point[1] + closest[1]) / 2),
            )
    return best


def crossing_points(
    segments_a: list[Segment],
    segments_b: list[Segment],
    tolerance: float,
    cell: float = 500.0,
) -> list[Point]:
    """Points where road A and road B come within `tolerance` metres of each other.

    A grid of `cell` metres indexes the segments of A, so each segment of B is compared only
    with the segments of A in the cells it touches, not with all of them.
    """
    grid: dict[tuple[int, int], list[int]] = defaultdict(list)
    for index, ((x1, y1), (x2, y2)) in enumerate(segments_a):
        for gx in _cells(min(x1, x2) - tolerance, max(x1, x2) + tolerance, cell):
            for gy in _cells(min(y1, y2) - tolerance, max(y1, y2) + tolerance, cell):
                grid[gx, gy].append(index)

    points: list[Point] = []
    for segment_b in segments_b:
        (x1, y1), (x2, y2) = segment_b
        seen: set[int] = set()
        for gx in _cells(min(x1, x2), max(x1, x2), cell):
            for gy in _cells(min(y1, y2), max(y1, y2), cell):
                for index in grid.get((gx, gy), ()):
                    if index in seen:
                        continue
                    seen.add(index)
                    distance, point = segment_gap(segments_a[index], segment_b)
                    if distance <= tolerance:
                        points.append(point)
    return points


def _cells(low: float, high: float, cell: float) -> range:
    return range(math.floor(low / cell), math.floor(high / cell) + 1)


def cluster(points: list[Point], radius: float) -> list[list[Point]]:
    """Group points so that each one is within `radius` of another in its group.

    Single-linkage clustering with union-find. Points are bucketed in square cells a hair wider
    than `radius`, and each point is compared only with the points of its own cell and the eight
    around it: two points within `radius` of each other are always in neighbouring cells. The
    extra width covers pairs just over `radius` apart whose distance rounds down to `radius`,
    such as (0, 100) and (0, -1e-60) with a radius of 100, which cells exactly as wide as the
    radius would put two rows apart. Roads that share a stretch give thousands of meeting points,
    which comparing every pair could not handle. Groups come out in the order of their first
    point.
    """
    cell = radius * (1 + 1e-9)
    parent = list(range(len(points)))

    def root(i: int) -> int:
        while parent[i] != i:
            parent[i] = parent[parent[i]]  # path halving keeps the trees shallow
            i = parent[i]
        return i

    cells: dict[tuple[int, int], list[int]] = defaultdict(list)
    for i, (x, y) in enumerate(points):
        column, row = math.floor(x / cell), math.floor(y / cell)
        for neighbour in product(
            (column - 1, column, column + 1), (row - 1, row, row + 1)
        ):
            for j in cells.get(neighbour, ()):
                if math.dist(points[i], points[j]) <= radius:
                    parent[root(i)] = root(j)
        cells[column, row].append(i)

    groups: dict[int, list[Point]] = {}
    for i, point in enumerate(points):
        groups.setdefault(root(i), []).append(point)
    return list(groups.values())


class Region:
    """An area made of rings of (lon, lat) points, such as a state, for point-in-region tests.

    Takes the coordinates of a GeoJSON Polygon or MultiPolygon. A point is inside when a ray
    from it crosses the rings an odd number of times, which handles holes and several polygons
    alike. Ring edges are indexed by bands of latitude, so a test only looks at the edges of the
    band of its point instead of every edge of the region.
    """

    BAND_DEGREES = 0.05

    def __init__(self, rings: list[list[tuple[float, float]]]) -> None:
        self.bands: dict[int, list[tuple[float, float, float, float]]] = defaultdict(
            list
        )
        for ring in rings:
            for (x1, y1), (x2, y2) in pairwise(ring):
                if y1 == y2:
                    continue  # a horizontal edge never crosses a horizontal ray
                for band in range(self._band(min(y1, y2)), self._band(max(y1, y2)) + 1):
                    self.bands[band].append((x1, y1, x2, y2))

    @classmethod
    def from_geojson(cls, geometry: dict) -> Region:
        if geometry["type"] == "Polygon":
            return cls(geometry["coordinates"])
        return cls([ring for polygon in geometry["coordinates"] for ring in polygon])

    def contains(self, lat: float, lon: float) -> bool:
        inside = False
        for x1, y1, x2, y2 in self.bands.get(self._band(lat), ()):
            # Half-open rule: an edge counts when the ray's latitude is in [low end, high end).
            if (y1 <= lat) != (y2 <= lat):
                x_at_lat = x1 + (lat - y1) * (x2 - x1) / (y2 - y1)
                if x_at_lat > lon:
                    inside = not inside
        return inside

    def _band(self, lat: float) -> int:
        return math.floor(lat / self.BAND_DEGREES)


class PointIndex[T]:
    """Items with a position, bucketed in cells of latitude and longitude for radius searches."""

    CELL_DEGREES = 0.05  # about 5.5 km of latitude

    def __init__(
        self, items: Iterable[T], position: Callable[[T], tuple[float, float]]
    ) -> None:
        self.position = position
        self.cells: dict[tuple[int, int], list[T]] = defaultdict(list)
        for item in items:
            self.cells[self._cell(*position(item))].append(item)

    def near(self, lat: float, lon: float, radius_m: float) -> list[tuple[float, T]]:
        """(distance in metres, item) for every item within `radius_m`, closest first."""
        lat_span = radius_m / (EARTH_RADIUS_M * math.pi / 180)
        lon_span = lat_span / max(math.cos(math.radians(lat)), 0.01)
        low_row, low_column = self._cell(lat - lat_span, lon - lon_span)
        high_row, high_column = self._cell(lat + lat_span, lon + lon_span)
        found = []
        for row in range(low_row, high_row + 1):
            for column in range(low_column, high_column + 1):
                for item in self.cells.get((row, column), ()):
                    distance = haversine_m(lat, lon, *self.position(item))
                    if distance <= radius_m:
                        found.append((distance, item))
        found.sort(key=lambda pair: pair[0])
        return found

    def _cell(self, lat: float, lon: float) -> tuple[int, int]:
        return math.floor(lat / self.CELL_DEGREES), math.floor(lon / self.CELL_DEGREES)
