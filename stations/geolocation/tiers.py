"""The exit and intersection tiers of ADR 0004, as pure functions over OSM data.

Each tier gets the parsed address, the city point to search around and the OSM objects near it,
and returns a TierResult: a point when it found one, or the reason why it did not. Deciding which
tier's point a station gets is the job of decisions.py.

Ported from the geolocation pilot, where these rules located 57 of 64 exits and 30 of 40
intersections (docs/geolocation-pilot.md).
"""

from __future__ import annotations

import math
import re
import statistics
from collections.abc import Iterable
from dataclasses import dataclass
from itertools import pairwise

from stations.geolocation.addresses import ParsedAddress
from stations.geolocation.geometry import (
    LocalProjection,
    Point,
    Segment,
    cluster,
    crossing_points,
    haversine_m,
)

EXIT_SEARCH_RADIUS_M = 40_000  # the exits of small towns can be far from the town
EXIT_CLUSTER_M = (
    2_000  # the junction nodes of both carriageways of one exit fall within this
)
ROAD_SEARCH_RADIUS_M = 20_000
ROAD_MARGIN_M = (
    2_000  # a way counts if one of its points is this close to the search circle
)
CROSSING_TOLERANCE_M = 100  # two road geometries closer than this meet
CROSSING_CLUSTER_M = 1_000
SHARED_STRETCH_EXTENT_M = (
    1_000  # crossing points spread over more than this: a shared stretch
)

# An OSM junction ref usable as an exit number: "283", "39A", "39 B".
JUNCTION_REF_RE = re.compile(r"^(\d+)\s*([A-Za-z]?)$")


@dataclass(frozen=True)
class Junction:
    """An OSM motorway_junction node: one exit."""

    osm_id: int
    lat: float
    lon: float
    ref: str  # the exit number as tagged
    highway_refs: tuple[
        str, ...
    ]  # the ref tags of the motorway and trunk ways through it

    @property
    def exit_number(self) -> str | None:
        """The digits of the exit number, or None when the ref is not an exit number."""
        match = JUNCTION_REF_RE.match(self.ref.strip())
        return match.group(1) if match else None

    @property
    def exit_label(self) -> str:
        """The ref without spaces, in capitals: "39 b" becomes "39B"."""
        return "".join(self.ref.split()).upper()


@dataclass(frozen=True)
class RoadWay:
    """An OSM highway way with a ref."""

    osm_id: int
    ref: str
    points: tuple[tuple[float, float], ...]  # (lat, lon)


@dataclass(frozen=True)
class TierResult:
    status: str  # "hit", "not_eligible", or why the tier failed
    lat: float | None = None
    lon: float | None = None
    notes: tuple[str, ...] = ()

    @property
    def hit(self) -> bool:
        return self.status == "hit"


NOT_ELIGIBLE = TierResult("not_eligible")


def locate_exit(
    parsed: ParsedAddress, lat: float, lon: float, junctions: Iterable[Junction]
) -> TierResult:
    """The exit tier: the junctions with the exit number, on the named highway, near the city.

    Both carriageways of an exit have their own junction node, so nearby matching nodes are
    clustered and the station goes to the mean of the cluster closest to the city.
    """
    if parsed.exit_number is None or not parsed.exit_highways:
        return NOT_ELIGIBLE
    nearby = [
        junction
        for junction in junctions
        if junction.exit_number == parsed.exit_number
        and haversine_m(lat, lon, junction.lat, junction.lon) <= EXIT_SEARCH_RADIUS_M
    ]
    if not nearby:
        return TierResult("no_junction_with_number")
    on_highway = [
        junction
        for junction in nearby
        if any(
            road.matches_osm_ref(ref)
            for road in parsed.exit_highways
            for ref in junction.highway_refs
        )
    ]
    if not on_highway:
        return TierResult("number_found_on_other_highway")

    projection = LocalProjection(lat, lon)
    labels = {projection.to_xy(j.lat, j.lon): j.exit_label for j in on_highway}
    groups = cluster(list(labels), EXIT_CLUSTER_M)
    best = min(groups, key=_distance_to_origin)
    x = statistics.fmean(point[0] for point in best)
    y = statistics.fmean(point[1] for point in best)

    notes = []
    found_labels = sorted({labels[point] for point in best})
    if parsed.exit_number + parsed.exit_suffix not in found_labels:
        notes.append(f"exit_suffix_differs:{'/'.join(found_labels)}")
    if len(groups) > 1:
        notes.append(f"other_exits_with_number:{len(groups) - 1}")
    return TierResult("hit", *projection.to_latlon(x, y), notes=tuple(notes))


def locate_intersection(
    parsed: ParsedAddress, lat: float, lon: float, ways: Iterable[RoadWay]
) -> TierResult:
    """The intersection tier: where the roads on both sides of "&" meet, near the city.

    When one OSM way carries both roads, or the meeting points spread along more than 1 km, the
    roads share a stretch and the point is unreliable: the result says so in its notes.
    """
    if not (parsed.side_a and parsed.side_b):
        return NOT_ELIGIBLE
    projection = LocalProjection(lat, lon)
    segments_a: list[Segment] = []
    segments_b: list[Segment] = []
    one_way_carries_both = False
    for way in ways:
        on_a = any(road.matches_osm_ref(way.ref) for road in parsed.side_a)
        on_b = any(road.matches_osm_ref(way.ref) for road in parsed.side_b)
        if not (on_a or on_b):
            continue
        points = [projection.to_xy(*point) for point in way.points]
        if (
            min(map(_distance_to_origin_of_point, points))
            > ROAD_SEARCH_RADIUS_M + ROAD_MARGIN_M
        ):
            continue
        segments = list(pairwise(points))
        if on_a:
            segments_a += segments
        if on_b:
            segments_b += segments
        one_way_carries_both = one_way_carries_both or (on_a and on_b)

    if not segments_a:
        return TierResult("road_a_not_found")
    if not segments_b:
        return TierResult("road_b_not_found")
    meeting = [
        point
        for point in crossing_points(segments_a, segments_b, CROSSING_TOLERANCE_M)
        if _distance_to_origin_of_point(point) <= ROAD_SEARCH_RADIUS_M
    ]
    if not meeting:
        return TierResult("roads_do_not_meet")

    best = min(cluster(meeting, CROSSING_CLUSTER_M), key=_distance_to_origin)
    representative = min(best, key=_distance_to_origin_of_point)
    extent = max(math.dist(point, representative) for point in best)
    shared = one_way_carries_both or extent > SHARED_STRETCH_EXTENT_M
    notes = ("shared_stretch",) if shared else ()
    return TierResult("hit", *projection.to_latlon(*representative), notes=notes)


def _distance_to_origin_of_point(point: Point) -> float:
    return math.hypot(*point)


def _distance_to_origin(group: list[Point]) -> float:
    """How close a group of points comes to the city, which is the origin of the projection."""
    return min(map(_distance_to_origin_of_point, group))
