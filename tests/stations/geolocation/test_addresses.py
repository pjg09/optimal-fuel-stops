"""The address parser (ADR 0004), on addresses taken from the price list."""

from collections import Counter
from pathlib import Path

import pytest

from stations.geolocation.addresses import (
    AddressClass,
    Road,
    RoadKind,
    osm_ref_tokens,
    parse_address,
)
from stations.normalization import read_price_list

PRICE_LIST = (
    Path(__file__).resolve().parents[3] / "data" / "fuel-prices-for-be-assessment.csv"
)


def roads(*roads: Road) -> list[tuple[str, str, str]]:
    return [(road.kind.value, road.number, road.suffix) for road in roads]


def test_an_exit_address_with_a_crossing_road():
    parsed = parse_address("I-44, EXIT 283 & US-69")

    assert parsed.address_class == AddressClass.EXIT
    assert (parsed.exit_number, parsed.exit_suffix) == ("283", "")
    assert roads(*parsed.exit_highways) == [("I", "44", "")]
    assert roads(*parsed.side_a) == [("I", "44", "")]
    assert roads(*parsed.side_b) == [("US", "69", "")]


def test_an_exit_number_keeps_its_letter():
    parsed = parse_address("I-10, Exit 263A")

    assert (parsed.exit_number, parsed.exit_suffix) == ("263", "A")


def test_every_road_before_the_exit_is_an_exit_highway():
    parsed = parse_address("I-20 & SR-137, EXIT 138")

    assert roads(*parsed.exit_highways) == [("I", "20", ""), ("STATE", "137", "")]


def test_an_exit_written_before_its_road_belongs_to_every_road():
    parsed = parse_address("EXIT 72, SR-19 & I-35")

    assert parsed.address_class == AddressClass.EXIT
    assert roads(*parsed.exit_highways) == [("STATE", "19", ""), ("I", "35", "")]


def test_an_exit_without_any_road_is_not_understood():
    assert (
        parse_address("34 MILE WEST OF EXIT 11/146").address_class == AddressClass.OTHER
    )


def test_roads_joined_by_an_ampersand_are_an_intersection():
    parsed = parse_address("US-190 & SR-195 & SR-3470")

    assert parsed.address_class == AddressClass.INTERSECTION
    assert parsed.exit_number is None
    assert roads(*parsed.side_a) == [("US", "190", "")]
    assert roads(*parsed.side_b) == [("STATE", "195", ""), ("STATE", "3470", "")]


def test_names_joined_by_a_slash_are_one_single_road():
    parsed = parse_address("US-9/SR-9")

    assert parsed.address_class == AddressClass.SINGLE_ROAD
    assert roads(*parsed.side_a) == [("US", "9", ""), ("STATE", "9", "")]
    assert parsed.side_b == ()


def test_a_road_written_twice_is_kept_once():
    assert roads(*parse_address("SR-14 / SR 14").side_a) == [("STATE", "14", "")]


def test_a_mile_marker_address():
    assert parse_address("I-70, MM 209").address_class == AddressClass.MILE_MARKER


@pytest.mark.parametrize(
    "address", ["1323 E MAIN ST", ",", "NJTP, EXIT 11", "I-77Exit 2"]
)
def test_addresses_without_a_known_road_are_other(address):
    assert parse_address(address).address_class == AddressClass.OTHER


@pytest.mark.parametrize(
    ("address", "expected"),
    [
        ("US HWY 14", ("US", "14", "", "US HWY 14")),
        ("STATE HWY 5", ("STATE", "5", "", "STATE HWY 5")),
        ("STATE ROUTE 5", ("STATE", "5", "", "STATE ROUTE 5")),
        ("RTE 9", ("STATE", "9", "", "RTE 9")),
        ("SH-6", ("STATE", "6", "", "SH-6")),
        ("HWY 20", ("ANY", "20", "", "HWY 20")),
        ("CR-5000", ("COUNTY", "5000", "", "CR-5000")),
        ("FM-989", ("FM", "989", "", "FM-989")),
        ("LOOP 286", ("LOOP", "286", "", "LOOP 286")),
        ("US-23A", ("US", "23", "A", "US-23A")),
        ("I- 90", ("I", "90", "", "I- 90")),
        ("i-95  north", ("I", "95", "", "I-95")),
    ],
)
def test_road_prefixes(address, expected):
    (road,) = parse_address(address).side_a

    assert (road.kind.value, road.number, road.suffix, road.label) == expected


@pytest.mark.parametrize("address", ["BUS-71", "US-54BUS", "SR-17MAHWA"])
def test_a_prefix_inside_a_word_or_a_number_running_into_letters_is_not_a_road(address):
    assert parse_address(address).side_a == ()


@pytest.mark.parametrize(
    ("road", "ref", "matches"),
    [
        (Road(RoadKind.INTERSTATE, "44", "", "I-44"), "I 44", True),
        (Road(RoadKind.INTERSTATE, "44", "", "I-44"), "US 69;I 44", True),
        (Road(RoadKind.INTERSTATE, "44", "", "I-44"), "US 44", False),
        (Road(RoadKind.INTERSTATE, "44", "", "I-44"), "I 45", False),
        (Road(RoadKind.INTERSTATE, "44", "", "I-44"), "I 44 Business", False),
        (Road(RoadKind.US, "23", "A", "US-23A"), "US 23A", True),
        (Road(RoadKind.US, "23", "A", "US-23A"), "US 23", False),
        (Road(RoadKind.STATE, "20", "", "SR-20"), "GA 20", True),
        (Road(RoadKind.STATE, "20", "", "SR-20"), "S.R. 20", True),
        (Road(RoadKind.STATE, "20", "", "SR-20"), "US 20", False),
        (Road(RoadKind.STATE, "20", "", "SR-20"), "CR 20", False),
        (Road(RoadKind.ANY, "20", "", "HWY 20"), "US 20", True),
        (Road(RoadKind.ANY, "20", "", "HWY 20"), "TX 20", True),
        (Road(RoadKind.ANY, "20", "", "HWY 20"), "I 20", False),
        (Road(RoadKind.COUNTY, "5", "", "CR-5"), "CR 5", True),
        (Road(RoadKind.COUNTY, "5", "", "CR-5"), "County Road 5", True),
        (Road(RoadKind.COUNTY, "5", "", "CR-5"), "MN 5", False),
        (Road(RoadKind.FARM_TO_MARKET, "989", "", "FM-989"), "FM 989", True),
        (Road(RoadKind.FARM_TO_MARKET, "989", "", "FM-989"), "RM 989", False),
        (Road(RoadKind.LOOP, "286", "", "LOOP 286"), "Loop 286", True),
        (Road(RoadKind.LOOP, "286", "", "LOOP 286"), "", False),
    ],
)
def test_a_road_matches_the_osm_refs_that_name_it(road, ref, matches):
    assert road.matches_osm_ref(ref) is matches


def test_osm_ref_tokens_skip_unreadable_parts():
    assert osm_ref_tokens("US 69;OK 66;;Will Rogers Turnpike") == [
        ("US", "69", ""),
        ("OK", "66", ""),
    ]


def test_address_classes_of_the_price_list():
    # Counted on 2026-12-10 and recorded in docs/dataset.md.
    parsed = [parse_address(station.address) for station in read_price_list(PRICE_LIST)]

    assert Counter(p.address_class.value for p in parsed) == {
        "exit": 3706,
        "single_road": 1684,
        "intersection": 1176,
        "mile_marker": 16,
        "other": 44,
    }
    assert sum(1 for p in parsed if p.side_a and p.side_b) == 2637
