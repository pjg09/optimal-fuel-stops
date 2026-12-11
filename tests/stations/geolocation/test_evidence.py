"""Fuel stations around a located point, and the brand matching of the pilot."""

import pytest

from stations.geolocation.evidence import (
    FuelEvidence,
    FuelStation,
    brand_keys,
    compact,
    fuel_evidence,
    is_same_brand,
)
from stations.geolocation.geometry import PointIndex


@pytest.mark.parametrize(
    ("name", "keys"),
    [
        ("PILOT TRAVEL CENTER #31", ("pilottravel", "pilot")),
        ("LOVE'S TRAVEL STOP #323", ("lovestravel", "loves")),
        ("FLYING J TRAVEL PLAZA #1372", ("flyingj",)),
        ("TA TRAVEL CENTER", ("tatravel", "travelcenters", "ta")),
        ("BP", ()),
        ("#12", ()),
    ],
)
def test_brand_keys(name, keys):
    assert brand_keys(name) == keys


def station(*labels: str, lat: float = 36.0, lon: float = -97.0) -> FuelStation:
    return FuelStation("node", 1, lat, lon, tuple(compact(label) for label in labels))


def test_compact_keeps_lowercase_letters_and_digits():
    assert compact("Love's Travel Stop #323") == "lovestravelstop323"


def test_a_key_of_four_letters_or_more_matches_inside_a_label():
    assert is_same_brand(("loves",), station("Love's Travel Stop"))


def test_a_short_key_must_match_a_whole_label():
    assert is_same_brand(("ta",), station("", "TA"))
    assert not is_same_brand(("ta",), station("Texaco"))


def test_fuel_evidence_reports_the_nearest_station_and_the_nearest_of_the_brand():
    index = PointIndex(
        [
            station("Shell", lat=36.0045, lon=-97.0),  # 500 m north
            station("Pilot", lat=36.0108, lon=-97.0),  # 1.2 km north
            station("Pilot", lat=36.05, lon=-97.0),  # 5.6 km north: out of range
        ],
        lambda s: (s.lat, s.lon),
    )

    evidence = fuel_evidence("PILOT TRAVEL CENTER #31", 36.0, -97.0, index)

    assert evidence.nearest_m == pytest.approx(500, abs=1)
    assert evidence.nearest_same_brand_m == pytest.approx(1201, abs=1)


def test_no_fuel_station_nearby():
    index = PointIndex([], lambda s: (s.lat, s.lon))

    assert fuel_evidence("PILOT", 36.0, -97.0, index) == FuelEvidence(None, None)


def test_the_point_index_finds_items_across_cells_closest_first():
    points = [(36.049, -97.0), (36.051, -97.0), (36.2, -97.0), (36.05, -96.951)]
    index = PointIndex(points, lambda point: point)

    found = index.near(36.05, -97.0, 5_000)

    assert [point for _, point in found] == [
        (36.049, -97.0),
        (36.051, -97.0),
        (36.05, -96.951),
    ]
