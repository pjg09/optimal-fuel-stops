"""The area of the contiguous US and its simplification (ADR 0025)."""

import json

import pytest

from places.territory import (
    Territory,
    contiguous_states,
    simplify_line,
    simplify_ring,
)
from stations.normalization import CONTIGUOUS_US

# About 111 m per 0.001 degree of latitude, and 0.001 degree of longitude near the equator.
DEGREE_M = 111_195


def test_a_straight_line_keeps_only_its_ends():
    points = [(0.0, 0.0), (1.0, 0.0), (2.0, 0.0), (3.0, 0.0)]

    assert simplify_line(points, tolerance=0.5) == [0, 3]


def test_a_point_farther_than_the_tolerance_is_kept():
    points = [(0.0, 0.0), (1.0, 0.4), (2.0, 2.0), (3.0, 0.3), (4.0, 0.0)]

    assert simplify_line(points, tolerance=0.5) == [0, 2, 4]


def square(lon, lat, side) -> list[list[float]]:
    return [
        [lon, lat],
        [lon + side, lat],
        [lon + side, lat + side],
        [lon, lat + side],
        [lon, lat],
    ]


def test_a_ring_loses_the_points_within_the_tolerance():
    ring = [[0, 0], [0.5, 0.00001], [1, 0], [1, 1], [0, 1], [0, 0]]

    assert simplify_ring(ring, tolerance_m=100) == square(0, 0, 1)


def test_a_ring_smaller_than_the_tolerance_disappears():
    assert simplify_ring(square(0, 0, 0.0001), tolerance_m=100) is None


def test_a_ring_of_one_repeated_point_disappears():
    assert simplify_ring([[1, 1], [1, 1], [1, 1], [1, 1]], tolerance_m=100) is None


def layer_line(code, geometry, boundary="administrative") -> str:
    tags = {"boundary": boundary, "ISO3166-2": f"US-{code}"}
    return "\x1e" + json.dumps(
        {"type": "Feature", "geometry": geometry, "properties": tags}
    )


def layer(**overrides) -> list[str]:
    """A square for every contiguous state, one degree apart, plus the given geometries."""
    lines = [
        layer_line(code, {"type": "Polygon", "coordinates": [square(i * 2, 30, 1)]})
        for i, code in enumerate(sorted(CONTIGUOUS_US))
        if code not in overrides
    ]
    return lines + [layer_line(code, g) for code, g in overrides.items()]


def test_it_writes_one_simplified_multipolygon_per_contiguous_state():
    texas = {
        "type": "MultiPolygon",
        "coordinates": [
            [square(-100, 30, 2), square(-99.5, 30.5, 0.5)],  # an area with a hole
            [square(-90, 25, 0.00001)],  # an island too small to keep
            [
                square(-90, 20, 1),
                square(-89.5, 20.5, 0.00001),
            ],  # a hole too small to keep
        ],
    }
    ignored = [
        layer_line("HI", texas),
        layer_line(
            "TX", {"type": "Polygon", "coordinates": [square(0, 0, 5)]}, "maritime"
        ),
    ]
    lines = [*layer(TX=texas), *ignored]

    collection = contiguous_states(lines, tolerance_m=100)

    features = collection["features"]
    assert [f["properties"]["state"] for f in features] == sorted(CONTIGUOUS_US)
    texas_feature = next(f for f in features if f["properties"]["state"] == "TX")
    assert texas_feature["geometry"] == {
        "type": "MultiPolygon",
        "coordinates": [
            [square(-100, 30, 2), square(-99.5, 30.5, 0.5)],
            [square(-90, 20, 1)],
        ],
    }


def test_a_missing_state_is_an_error():
    lines = [line for line in layer() if "US-WY" not in line]

    with pytest.raises(ValueError, match="no boundary in the OSM layer for: WY"):
        contiguous_states(lines)


@pytest.fixture
def two_states_with_a_sliver():
    """Two states 0.002 degrees (about 200 m) apart, like a border after simplification."""
    return Territory(
        {
            "features": [
                {
                    "properties": {"state": "AA"},
                    "geometry": {"type": "Polygon", "coordinates": [square(0, 0, 1)]},
                },
                {
                    "properties": {"state": "BB"},
                    "geometry": {
                        "type": "Polygon",
                        "coordinates": [square(1.002, 0, 1)],
                    },
                },
            ]
        }
    )


@pytest.mark.parametrize(
    ("lat", "lon", "inside"),
    [
        (0.5, 0.5, True),  # inside the first state
        (0.5, 1.5, True),  # inside the second
        (0.5, 1.001, True),  # in the sliver between them
        (0.5, -0.002, True),  # about 220 m outside the edge
        (0.5, -0.003, False),  # about 330 m outside the edge
        (5.0, 5.0, False),
    ],
)
def test_a_point_counts_inside_or_within_the_margin(
    two_states_with_a_sliver, lat, lon, inside
):
    assert two_states_with_a_sliver.contains(lat, lon) is inside
