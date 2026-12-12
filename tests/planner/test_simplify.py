"""The simplified copy of the route for the response (ADR 0031)."""

import itertools
import math

import numpy as np
import pytest
from hypothesis import given
from hypothesis import strategies as st

from planner.corridor import METRES_PER_DEGREE
from planner.simplify import simplify


def run(points, tolerance):
    array = np.array(points, dtype=float)
    return list(simplify(array[:, 0], array[:, 1], tolerance))


def test_a_straight_line_keeps_its_ends():
    assert run([(0, 0), (0, 0.1), (0, 0.2), (0, 0.3)], 1) == [0, 3]


def test_a_corner_farther_than_the_tolerance_is_kept():
    # About 1.1 km off the line joining the ends.
    assert run([(0, 0), (0.01, 0.5), (0, 1)], 1000) == [0, 1, 2]
    assert run([(0, 0), (0.01, 0.5), (0, 1)], 2000) == [0, 2]


def test_two_points_stay_two_points():
    assert run([(30, -97), (31, -96)], 50) == [0, 1]


def test_a_loop_back_to_the_start_keeps_its_far_end():
    # The ends coincide, so the line between them has no length.
    assert run([(0, 0), (0, 1), (0, 0)], 50) == [0, 1, 2]


def offset_m(point, a, b):
    """Distance in metres from `point` to segment a-b, on the projection simplify uses."""
    kx = math.cos(math.radians((a[0] + b[0]) / 2)) * METRES_PER_DEGREE
    lx, ly = (b[1] - a[1]) * kx, (b[0] - a[0]) * METRES_PER_DEGREE
    x, y = (point[1] - a[1]) * kx, (point[0] - a[0]) * METRES_PER_DEGREE
    t = min(1.0, max(0.0, (x * lx + y * ly) / ((lx * lx + ly * ly) or 1.0)))
    return math.hypot(x - t * lx, y - t * ly)


@given(
    st.lists(
        st.tuples(st.floats(35, 35.1), st.floats(-100, -99.9)), min_size=2, max_size=40
    ),
    st.sampled_from([10.0, 50.0, 500.0]),
)
def test_every_dropped_point_is_within_the_tolerance_of_the_copy(points, tolerance):
    kept = run(points, tolerance)

    assert kept[0] == 0 and kept[-1] == len(points) - 1
    assert kept == sorted(set(kept))
    for a, b in itertools.pairwise(kept):
        for i in range(a + 1, b):
            assert offset_m(points[i], points[a], points[b]) <= tolerance + 1e-6


@pytest.mark.parametrize("tolerance", [10.0, 50.0])
def test_a_tighter_tolerance_keeps_at_least_as_many_points(tolerance):
    rng = np.random.default_rng(7)
    lat = 35 + np.cumsum(rng.normal(0, 0.001, 500))
    lon = -100 + np.cumsum(rng.normal(0.001, 0.001, 500))

    assert len(simplify(lat, lon, tolerance)) >= len(simplify(lat, lon, 200.0))
