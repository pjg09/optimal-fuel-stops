"""Distances and planar geometry used by the geolocation tiers."""

import math

import pytest
from hypothesis import example, given
from hypothesis import strategies as st

from stations.geolocation.geometry import (
    LocalProjection,
    Region,
    cluster,
    crossing_points,
    haversine_m,
    point_segment_distance,
    segment_gap,
)


def test_one_degree_of_latitude_is_about_111_km():
    assert haversine_m(35.0, -97.0, 36.0, -97.0) == pytest.approx(111_195, abs=1)


def test_a_degree_of_longitude_shrinks_with_latitude():
    at_equator = haversine_m(0.0, 0.0, 0.0, 1.0)
    at_60_north = haversine_m(60.0, 0.0, 60.0, 1.0)

    assert at_60_north == pytest.approx(at_equator / 2, rel=1e-3)


def test_the_local_projection_is_in_metres_and_reversible():
    projection = LocalProjection(36.0, -97.0)
    lat, lon = 36.01, -96.99

    x, y = projection.to_xy(lat, lon)

    assert (x, y) == pytest.approx((900.0, 1112.0), abs=1)
    assert projection.to_latlon(x, y) == pytest.approx((lat, lon))
    assert (x**2 + y**2) ** 0.5 == pytest.approx(
        haversine_m(36.0, -97.0, lat, lon), rel=1e-3
    )


@pytest.mark.parametrize(
    ("point", "distance", "closest"),
    [
        ((5.0, 3.0), 3.0, (5.0, 0.0)),  # projects inside the segment
        ((-4.0, 3.0), 5.0, (0.0, 0.0)),  # before its start
        ((13.0, 4.0), 5.0, (10.0, 0.0)),  # after its end
    ],
)
def test_point_segment_distance(point, distance, closest):
    assert point_segment_distance(point, (0.0, 0.0), (10.0, 0.0)) == (distance, closest)


def test_a_segment_of_zero_length_is_its_point():
    assert point_segment_distance((3.0, 4.0), (0.0, 0.0), (0.0, 0.0)) == (
        5.0,
        (0.0, 0.0),
    )


def test_crossing_segments_meet_at_their_crossing():
    assert segment_gap(((0.0, 0.0), (10.0, 10.0)), ((0.0, 10.0), (10.0, 0.0))) == (
        0.0,
        (5.0, 5.0),
    )


def test_parallel_segments_meet_halfway_between_their_closest_points():
    assert segment_gap(((0.0, 0.0), (10.0, 0.0)), ((12.0, 4.0), (20.0, 4.0))) == (
        pytest.approx(20**0.5),
        (11.0, 2.0),
    )


def test_segments_that_would_cross_if_longer_use_their_ends():
    distance, point = segment_gap(((0.0, 0.0), (10.0, 0.0)), ((5.0, 3.0), (5.0, 10.0)))

    assert (distance, point) == (3.0, (5.0, 1.5))


def test_crossing_points_of_two_roads():
    road_a = [((-1000.0, 0.0), (0.0, 0.0)), ((0.0, 0.0), (1000.0, 0.0))]
    road_b = [((300.0, -1000.0), (300.0, 1000.0))]

    assert crossing_points(road_a, road_b, tolerance=100) == [(300.0, 0.0)]


def test_roads_further_apart_than_the_tolerance_do_not_meet():
    road_a = [((0.0, 0.0), (1000.0, 0.0))]
    road_b = [((0.0, 150.0), (1000.0, 150.0))]

    assert crossing_points(road_a, road_b, tolerance=100) == []


def test_a_long_shared_segment_is_compared_once():
    # Both segments span five grid cells: the pair must be measured once, not once per cell.
    road_a = [((0.0, 0.0), (2000.0, 0.0))]
    road_b = [((0.0, 10.0), (2000.0, 10.0))]

    assert crossing_points(road_a, road_b, tolerance=100) == [(0.0, 5.0)]


def test_cluster_groups_points_within_the_radius_of_each_other():
    points = [(0.0, 0.0), (5000.0, 0.0), (900.0, 0.0), (1800.0, 0.0), (5500.0, 0.0)]

    assert cluster(points, radius=1000) == [
        [(0.0, 0.0), (900.0, 0.0), (1800.0, 0.0)],
        [(5000.0, 0.0), (5500.0, 0.0)],
    ]


def test_cluster_of_no_points():
    assert cluster([], radius=1000) == []


def square(x0: float, y0: float, size: float) -> list[tuple[float, float]]:
    return [
        (x0, y0),
        (x0 + size, y0),
        (x0 + size, y0 + size),
        (x0, y0 + size),
        (x0, y0),
    ]


def test_a_polygon_contains_its_inside_but_not_its_hole_or_outside():
    region = Region.from_geojson(
        {"type": "Polygon", "coordinates": [square(-100, 30, 4), square(-99, 31, 1)]}
    )

    assert region.contains(30.5, -99.5)  # (lat, lon) inside the outer ring
    assert not region.contains(31.5, -98.5)  # inside the hole
    assert not region.contains(30.5, -101.0)  # west of it
    assert not region.contains(40.0, -99.0)  # north of it, in a band with no edges


def test_a_multipolygon_contains_each_of_its_parts():
    region = Region.from_geojson(
        {
            "type": "MultiPolygon",
            "coordinates": [[square(-100, 30, 1)], [square(-90, 30, 1)]],
        }
    )

    assert region.contains(30.5, -99.5)
    assert region.contains(30.5, -89.5)
    assert not region.contains(30.5, -95.0)


def test_a_point_just_above_a_vertex_in_the_same_band_is_outside():
    # The two edges that meet at the top vertex (lat 30.51) share a latitude band with the point
    # (lat 30.53), but neither reaches its latitude.
    triangle = [(-100.0, 30.0), (-98.0, 30.0), (-99.0, 30.51), (-100.0, 30.0)]
    region = Region.from_geojson({"type": "Polygon", "coordinates": [triangle]})

    assert region.contains(30.5, -99.0)
    assert not region.contains(30.53, -99.0)


def brute_force_groups(points, radius):
    """Single-linkage groups by the definition: every pair compared, then a graph search."""
    unvisited = set(range(len(points)))
    groups = []
    while unvisited:
        stack = [min(unvisited)]
        unvisited.remove(stack[0])
        group = set(stack)
        while stack:
            i = stack.pop()
            near = {j for j in unvisited if math.dist(points[i], points[j]) <= radius}
            unvisited -= near
            group |= near
            stack.extend(near)
        groups.append(sorted(points[i] for i in group))
    return sorted(groups)


@given(
    st.lists(st.tuples(st.floats(-5000, 5000), st.floats(-5000, 5000)), max_size=40),
    st.sampled_from([100.0, 1000.0, 2000.0]),
)
# Found by Hypothesis: just over the radius apart, at a distance that rounds to the radius.
@example(points=[(0.0, 100.0), (0.0, -1e-60)], radius=100.0)
def test_cluster_matches_comparing_every_pair(points, radius):
    assert sorted(
        sorted(group) for group in cluster(points, radius)
    ) == brute_force_groups(points, radius)
