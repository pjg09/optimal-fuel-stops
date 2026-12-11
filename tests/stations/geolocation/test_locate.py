"""The whole run on a small synthetic world, and the review files of layers 2 and 3."""

from decimal import Decimal

import pytest

from stations.geolocation.addresses import parse_address
from stations.geolocation.decisions import Precision
from stations.geolocation.evidence import FuelStation
from stations.geolocation.geometry import PointIndex, Region
from stations.geolocation.locate import (
    AUDIT_SIZE,
    Override,
    ReviewError,
    RoadFilter,
    apply_overrides,
    audit_sample,
    evidence_rows,
    locate_all,
    location_rows,
    osm_link,
    read_audit,
    read_overrides,
    review_rows,
    summarize,
    wanted_roads,
    wilson_interval,
)
from stations.geolocation.places import CityLookup, CityPoint, CitySource
from stations.geolocation.tiers import Junction, RoadWay
from stations.normalization import Station

OKLAHOMA = Region(
    [[(-98.0, 35.0), (-96.0, 35.0), (-96.0, 37.0), (-98.0, 37.0), (-98.0, 35.0)]]
)


def station(opis_id: int, address: str, name: str = "PILOT #1") -> Station:
    return Station(opis_id, name, address, f"Town {opis_id}", "OK", Decimal("3.1"))


STATIONS = [
    station(1, "I-44, EXIT 283 & US-69", "PILOT TRAVEL CENTER #1"),
    station(2, "US-411 & SR-20"),
    station(3, "US-281"),
    station(4, "I-44, EXIT 283"),
]
CITIES = {
    1: CityLookup(CityPoint(36.0, -97.0, CitySource.CENSUS), "census"),
    2: CityLookup(CityPoint(35.5, -97.5, CitySource.OSM), "osm"),
    3: CityLookup(CityPoint(36.5, -97.5, CitySource.CENSUS), "census"),
    4: CityLookup(None, "not_found"),
}
JUNCTIONS = [
    Junction(100, 36.0, -96.99, "283", ("I 44",)),
    Junction(101, 36.0, -96.9, "12A;12B", ("I 44",)),  # not an exit number
]
ROAD_WAYS = [
    RoadWay(200, "US 69", ((35.9, -96.99), (36.1, -96.99))),
    RoadWay(201, "I 44", ((36.0, -97.1), (36.0, -96.9))),
    RoadWay(202, "US 411", ((35.5, -97.6), (35.5, -97.4))),
    RoadWay(203, "OK 20", ((35.4, -97.49), (35.6, -97.49))),
]
FUEL = PointIndex(
    [FuelStation("node", 300, 36.001, -96.99, ("pilot",))], lambda s: (s.lat, s.lon)
)


@pytest.fixture
def results():
    addresses = {s.opis_id: parse_address(s.address) for s in STATIONS}
    return locate_all(
        STATIONS, addresses, CITIES, JUNCTIONS, ROAD_WAYS, {"OK": OKLAHOMA}, FUEL
    )


def test_each_station_gets_the_best_tier_it_can(results):
    decisions = [
        (r.decision.precision, r.decision.lat, r.decision.lon) for r in results
    ]

    assert decisions[0][0] == Precision.EXIT
    assert decisions[0][1:] == pytest.approx((36.0, -96.99))
    assert decisions[1][0] == Precision.INTERSECTION
    assert decisions[1][1:] == pytest.approx((35.5, -97.49))
    assert decisions[2] == (Precision.CITY, 36.5, -97.5)
    assert decisions[3] == (None, None, None)


def test_flags_combine_the_decision_and_the_evidence(results):
    assert [r.flags for r in results] == [
        (),
        ("no_fuel_nearby",),
        (),
        ("city_not_found",),
    ]
    assert results[0].evidence.nearest_same_brand_m == pytest.approx(111, abs=1)
    assert results[3].evidence is None


def test_location_rows_list_only_located_stations(results):
    assert location_rows(results) == [
        {
            "opis_id": 1,
            "latitude": 36.0,
            "longitude": -96.99,
            "location_precision": "exit",
        },
        {
            "opis_id": 2,
            "latitude": 35.5,
            "longitude": -97.49,
            "location_precision": "intersection",
        },
        {
            "opis_id": 3,
            "latitude": 36.5,
            "longitude": -97.5,
            "location_precision": "city",
        },
    ]


def test_evidence_rows_describe_every_station(results):
    rows = evidence_rows(results)

    assert rows[0]["exit_status"] == "hit"
    assert rows[0]["intersection_status"] == "hit"
    assert rows[0]["km_from_city"] == pytest.approx(0.9, abs=0.01)
    assert rows[0]["nearest_fuel_m"] == 111
    assert rows[0]["osm_link"] == osm_link(36.0, -96.99)
    assert rows[0]["exit_same_brand_m"] == 111
    assert rows[0]["exit_osm_link"] == osm_link(36.0, -96.99)
    assert rows[1]["exit_same_brand_m"] == ""
    assert rows[1]["intersection_osm_link"] == osm_link(35.5, -97.49)
    assert rows[3]["city_latitude"] == ""
    assert rows[3]["km_from_city"] == ""
    assert rows[3]["nearest_fuel_m"] == ""
    assert rows[3]["osm_link"] == ""
    assert rows[3]["flags"] == "city_not_found"


def test_review_rows_put_reviewed_stations_last(results):
    overrides = {
        2: Override(2, Precision.INTERSECTION, None, None, "checked on the map")
    }
    rows = evidence_rows(apply_overrides(results, overrides))

    assert [row["opis_id"] for row in review_rows(rows)] == [4, 2]


def test_an_override_with_coordinates_moves_the_station(results):
    overrides = {4: Override(4, Precision.EXIT, 36.2, -97.2, "found on the map")}

    moved = apply_overrides(results, overrides)[3]

    assert (moved.decision.precision, moved.decision.lat, moved.decision.lon) == (
        Precision.EXIT,
        36.2,
        -97.2,
    )
    assert moved.override == "found on the map"


def test_an_override_without_coordinates_needs_a_computed_point(results):
    overrides = {4: Override(4, Precision.CITY, None, None, "looked")}

    with pytest.raises(
        ReviewError, match="OPIS ID 4: the station has no computed point"
    ):
        apply_overrides(results, overrides)


def override_row(**values: str) -> dict[str, str]:
    row = {"opis_id": "1", "latitude": "36.1", "longitude": "-97.1"}
    return row | {"location_precision": "exit", "reason": "seen on the map"} | values


def test_read_overrides():
    rows = [override_row(), override_row(opis_id="2", latitude="", longitude="")]

    assert read_overrides(rows, {1, 2}) == {
        1: Override(1, Precision.EXIT, 36.1, -97.1, "seen on the map"),
        2: Override(2, Precision.EXIT, None, None, "seen on the map"),
    }


@pytest.mark.parametrize(
    ("row", "message"),
    [
        (override_row(opis_id="x"), "line 2: invalid literal"),
        (
            override_row(location_precision="gps"),
            "line 2: 'gps' is not a valid Precision",
        ),
        (override_row(opis_id="9"), "line 2: unknown OPIS ID 9"),
        (override_row(longitude=""), "line 2: give both coordinates or neither"),
        (override_row(reason=" "), "line 2: a reason is required"),
    ],
)
def test_read_overrides_rejects_bad_rows(row, message):
    with pytest.raises(ReviewError, match=message):
        read_overrides([row], {1})


def test_the_audit_sample_takes_up_to_fifty_per_precise_tier():
    rows = [{"opis_id": i, "location_precision": "exit"} for i in range(80)]
    rows += [
        {"opis_id": 100 + i, "location_precision": "intersection"} for i in range(5)
    ]
    rows += [{"opis_id": 200, "location_precision": "city"}]

    sample = audit_sample(rows)

    assert [row["location_precision"] for row in sample].count("exit") == AUDIT_SIZE
    assert {
        row["opis_id"] for row in sample if row["location_precision"] == "intersection"
    } == {
        100,
        101,
        102,
        103,
        104,
    }
    assert audit_sample(rows) == sample  # the seed is fixed


def test_read_audit_keeps_verdicts_of_the_current_sample():
    rows = [
        {"opis_id": "1", "verdict": "correct"},
        {"opis_id": "7", "verdict": "wrong"},
    ]

    assert read_audit(rows, {1, 2}) == {1: "correct"}


@pytest.mark.parametrize(
    ("row", "message"),
    [
        ({"opis_id": "1", "verdict": "maybe"}, "line 2: verdict must be one of"),
        ({"opis_id": "x", "verdict": "wrong"}, "line 2: invalid literal"),
    ],
)
def test_read_audit_rejects_bad_rows(row, message):
    with pytest.raises(ReviewError, match=message):
        read_audit([row], {1})


def test_summary_counts_and_audit_accuracy(results):
    sample = [
        {"opis_id": 1, "location_precision": "exit"},
        {"opis_id": 5, "location_precision": "exit"},
        {"opis_id": 2, "location_precision": "intersection"},
    ]

    summary = summarize(results, sample, {1: "correct", 5: "wrong"})

    assert summary["stations"] == 4
    assert summary["location_precision"] == {
        "city": 1,
        "exit": 1,
        "intersection": 1,
        "none": 1,
    }
    assert summary["city_status"] == {"census": 2, "not_found": 1, "osm": 1}
    assert summary["flags"] == {"city_not_found": 1, "no_fuel_nearby": 1}
    assert summary["flagged_stations"] == 2
    assert summary["audit"]["exit"] == {
        "sampled": 2,
        "audited": 2,
        "correct": 1,
        "rate": 0.5,
        "wilson_95": wilson_interval(1, 2),
    }
    assert summary["audit"]["intersection"]["rate"] is None


def test_wilson_interval_matches_the_pilot_report():
    # docs/geolocation-pilot.md: exit tier 57 of 64, 95% CI 79.1% to 94.6%.
    assert wilson_interval(57, 64) == pytest.approx([0.791, 0.946], abs=0.001)


def test_wanted_roads_come_from_intersection_addresses_with_a_city():
    addresses = {s.opis_id: parse_address(s.address) for s in STATIONS}

    assert sorted(wanted_roads(addresses, CITIES)) == [
        ("20", 35.5, -97.5),
        ("411", 35.5, -97.5),
        ("44", 36.0, -97.0),
        ("69", 36.0, -97.0),
    ]


def test_the_road_filter_keeps_wanted_numbers_near_their_city():
    keep = RoadFilter([("69", 36.0, -97.0)])

    assert keep("US 69", [(35.9, -96.99), (36.1, -96.99)])
    assert keep("US 69", [(36.2, -97.0), (36.25, -97.0)])  # 22 km north: within reach
    assert not keep("US 69", [(37.0, -97.0), (37.1, -97.0)])  # 111 km north
    assert not keep("US 70", [(35.9, -96.99), (36.1, -96.99)])
