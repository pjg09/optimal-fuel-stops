"""Stations along a route: corridor filter and linear referencing (ADR 0009, ADR 0010, ADR 0027)."""

import itertools
import json
import math
from pathlib import Path

import numpy as np
import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from planner import corridor
from planner.corridor import (
    METRES_PER_DEGREE,
    WIDTH_M,
    cumulative_length_m,
    stations_along,
)
from routing.osrm import parse_response
from stations.geolocation.geometry import haversine_m
from stations.locations import read_locations

DEGREE = METRES_PER_DEGREE  # one degree of latitude, or of longitude on the equator
REPO = Path(__file__).resolve().parent.parent.parent


def along(route, stations, width):
    """stations_along with (lat, lon) stations and one width for all of them."""
    lat = np.array([s[0] for s in stations], dtype=float)
    lon = np.array([s[1] for s in stations], dtype=float)
    return stations_along(route, lat, lon, np.full(len(stations), float(width)))


def test_widths_follow_the_location_precision():
    assert WIDTH_M == {"exit": 1609.344, "intersection": 3218.688, "city": 16093.44}


def test_cumulative_length_along_the_equator():
    lengths = cumulative_length_m(np.array([0.0, 0.0, 0.0]), np.array([0.0, 1.0, 3.0]))

    assert lengths == pytest.approx([0.0, DEGREE, 3 * DEGREE])


@given(
    st.lists(
        st.tuples(st.floats(25, 49), st.floats(-124, -67)), min_size=2, max_size=20
    )
)
def test_cumulative_length_is_the_sum_of_haversine_steps(points):
    lat, lon = (np.array(column) for column in zip(*points, strict=True))
    expected = sum(haversine_m(*a, *b) for a, b in itertools.pairwise(points))

    assert cumulative_length_m(lat, lon)[-1] == pytest.approx(expected, abs=1e-6)


def test_a_station_beside_a_straight_route():
    route = [(0.0, 0.0), (0.0, 1.0)]

    result = along(route, [(0.001, 0.5)], width=200)

    assert list(result.index) == [0]
    assert result.position_m[0] == pytest.approx(DEGREE / 2)
    assert result.offset_m[0] == pytest.approx(0.001 * DEGREE)
    assert result.route_length_m == pytest.approx(DEGREE)


def test_stations_come_out_in_route_order_and_outsiders_are_left_out():
    route = [(0.0, 0.0), (0.0, 1.0), (1.0, 1.0)]  # east, then north
    stations = [
        (0.5, 1.001),  # beside the second segment
        (0.001, 0.2),  # beside the first
        (0.1, 0.5),  # 11 km away
        (-0.001, -0.001),  # just before the start
        (1.001, 1.0),  # just after the end
    ]

    result = along(route, stations, width=200)

    assert list(result.index) == [3, 1, 0, 4]
    assert result.position_m == pytest.approx(
        [0.0, 0.2 * DEGREE, 1.5 * DEGREE, 2 * DEGREE], rel=1e-3
    )
    assert result.offset_m[0] == pytest.approx(
        math.hypot(0.001, 0.001) * DEGREE, rel=1e-3
    )


def test_each_station_has_its_own_width():
    route = [(0.0, 0.0), (0.0, 1.0)]
    lat, lon = np.array([0.01, 0.01]), np.array([0.3, 0.6])  # both 1.1 km away

    result = stations_along(route, lat, lon, np.array([1609.0, 1000.0]))

    assert list(result.index) == [0]


def test_a_repeated_point_does_not_break_the_projection():
    route = [(0.0, 0.0), (0.0, 0.0), (0.0, 1.0)]

    result = along(route, [(0.0, 0.0), (0.001, 0.5)], width=200)

    assert result.position_m == pytest.approx([0.0, DEGREE / 2])


@pytest.mark.parametrize("chunk", [1, 256])
def test_a_route_passing_twice_projects_onto_the_earlier_pass_on_a_tie(
    monkeypatch, chunk
):
    monkeypatch.setattr(corridor, "CHUNK_SEGMENTS", chunk)
    route = [
        (0.0, 0.0),
        (0.0, 10.0),
        (2.0, 10.0),
        (2.0, 0.0),
    ]  # out along 0, back along 2

    result = along(route, [(1.0, 5.0)], width=2 * DEGREE)

    assert result.position_m[0] == pytest.approx(5 * DEGREE)


def test_no_stations_means_no_candidates():
    result = along([(0.0, 0.0), (0.0, 1.0)], [], width=100)

    assert result.index.size == 0
    assert result.route_length_m == pytest.approx(DEGREE)


def test_a_route_needs_two_points():
    with pytest.raises(ValueError, match="at least two points"):
        along([(0.0, 0.0)], [(0.0, 0.0)], width=100)


def naive(route, station, width):
    """(offset, position) of the closest segment, one segment at a time, or None if outside."""
    cumulative = [0.0]
    for a, b in itertools.pairwise(route):
        cumulative.append(cumulative[-1] + haversine_m(*a, *b))
    best = None
    for i, (a, b) in enumerate(itertools.pairwise(route)):
        kx = math.cos(math.radians((a[0] + b[0]) / 2)) * DEGREE
        sx, sy = (b[1] - a[1]) * kx, (b[0] - a[0]) * DEGREE
        px, py = (station[1] - a[1]) * kx, (station[0] - a[0]) * DEGREE
        length2 = sx * sx + sy * sy
        t = min(1.0, max(0.0, (px * sx + py * sy) / length2)) if length2 else 0.0
        offset = math.hypot(px - t * sx, py - t * sy)
        if best is None or offset < best[0]:
            best = (offset, cumulative[i] + t * (cumulative[i + 1] - cumulative[i]))
    return best


coordinates = st.tuples(st.floats(35, 35.5), st.floats(-100, -99.5))


@settings(max_examples=200)
@given(
    route=st.lists(coordinates, min_size=2, max_size=12),
    stations=st.lists(coordinates, max_size=12),
    width=st.floats(0, 30_000),
    chunk=st.sampled_from([1, 2, 3, 256]),
)
def test_chunks_and_vectors_agree_with_one_segment_at_a_time(
    route, stations, width, chunk
):
    corridor.CHUNK_SEGMENTS, saved = chunk, corridor.CHUNK_SEGMENTS
    try:
        result = along(route, stations, width)
    finally:
        corridor.CHUNK_SEGMENTS = saved

    found = dict(zip(result.index.tolist(), result.position_m.tolist(), strict=True))
    for index, station in enumerate(stations):
        offset, position = naive(route, station, width)
        if abs(offset - width) < 1e-6:
            continue  # on the edge, rounding may go either way
        assert (index in found) == (offset <= width)
        if index in found:
            assert found[index] == pytest.approx(position, abs=1e-6)
    assert list(result.position_m) == sorted(result.position_m)


def test_the_coast_to_coast_route_with_the_committed_stations():
    record = json.loads(
        (REPO / "tests/fixtures/osrm/new-york-los-angeles.json").read_text()
    )
    route = parse_response(json.dumps(record["response"]).encode())
    located = read_locations(REPO / "data/station_locations.csv")
    lat = np.array([loc.lat for loc in located.values()])
    lon = np.array([loc.lon for loc in located.values()])
    width = np.array([WIDTH_M[loc.precision.value] for loc in located.values()])

    result = stations_along(route.points, lat, lon, width)

    assert result.route_length_m == pytest.approx(route.distance_m, rel=0.002)
    assert np.all(result.offset_m <= width[result.index])
    assert np.all(np.diff(result.position_m) >= 0)
    assert 0 <= result.position_m[0] and result.position_m[-1] <= result.route_length_m
    # No stretch of the route is longer than a tank (500 miles) without a station.
    stops = np.concatenate(([0.0], result.position_m, [result.route_length_m]))
    assert np.diff(stops).max() < 500 * 1609.344
