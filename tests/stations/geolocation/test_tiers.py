"""The exit and intersection tiers (ADR 0004), on small synthetic OSM data around a city.

The city is at (36.0, -97.0). There, 0.01 degrees of latitude are 1.11 km and 0.01 degrees of
longitude are 0.90 km.
"""

import pytest

from stations.geolocation.addresses import parse_address
from stations.geolocation.tiers import (
    NOT_ELIGIBLE,
    Junction,
    RoadWay,
    TierResult,
    locate_exit,
    locate_intersection,
)

CITY = (36.0, -97.0)


def junction(
    ref: str, lat: float, lon: float, *highway_refs: str, osm_id: int = 1
) -> Junction:
    return Junction(osm_id, lat, lon, ref, highway_refs or ("I 44",))


def test_junction_exit_numbers():
    assert junction("283", 0, 0).exit_number == "283"
    assert junction(" 39 b", 0, 0).exit_number == "39"
    assert junction(" 39 b", 0, 0).exit_label == "39B"
    assert junction("12A;12B", 0, 0).exit_number is None


def test_an_address_without_an_exit_is_not_eligible_for_the_exit_tier():
    assert locate_exit(parse_address("US-411 & SR-20"), *CITY, []) == NOT_ELIGIBLE


def test_the_exit_is_the_mean_of_both_carriageway_junctions():
    junctions = [junction("283", 36.0, -96.99), junction("283", 36.001, -96.985)]

    result = locate_exit(parse_address("I-44, EXIT 283 & US-69"), *CITY, junctions)

    assert result.hit
    assert (result.lat, result.lon) == pytest.approx((36.0005, -96.9875), abs=1e-6)
    assert result.notes == ()


def test_junctions_with_another_number_or_too_far_are_not_the_exit():
    junctions = [
        junction("284", 36.0, -96.99),
        junction("283", 36.5, -97.0),
    ]  # 55 km north

    result = locate_exit(parse_address("I-44, EXIT 283"), *CITY, junctions)

    assert result == TierResult("no_junction_with_number")


def test_a_junction_with_the_number_on_another_highway_is_not_the_exit():
    junctions = [junction("283", 36.0, -96.99, "I 40", "US 66")]

    result = locate_exit(parse_address("I-44, EXIT 283"), *CITY, junctions)

    assert result == TierResult("number_found_on_other_highway")


def test_an_exit_letter_that_differs_is_noted():
    junctions = [junction("39B", 36.0, -96.99), junction("39", 36.0, -96.989)]

    result = locate_exit(parse_address("I-44, EXIT 39A"), *CITY, junctions)

    assert result.hit
    assert result.notes == ("exit_suffix_differs:39/39B",)


def test_the_cluster_closest_to_the_city_wins_and_the_others_are_noted():
    junctions = [
        junction("283", 36.2, -97.0),
        junction("283", 36.0, -96.99),
    ]  # 22 km and 0.9 km

    result = locate_exit(parse_address("I-44, EXIT 283"), *CITY, junctions)

    assert (result.lat, result.lon) == pytest.approx((36.0, -96.99))
    assert result.notes == ("other_exits_with_number:1",)


EAST_WEST_US_411 = RoadWay(10, "US 411", ((36.0, -97.1), (36.0, -96.9)))
NORTH_SOUTH_GA_20 = RoadWay(20, "GA 20", ((35.9, -96.99), (36.1, -96.99)))


def test_an_address_without_two_sides_is_not_eligible_for_the_intersection_tier():
    assert locate_intersection(parse_address("US-281"), *CITY, []) == NOT_ELIGIBLE


def test_the_intersection_is_where_both_roads_cross():
    ways = [
        EAST_WEST_US_411,
        NORTH_SOUTH_GA_20,
        RoadWay(30, "I 35", ((35.9, -97.0), (36.1, -97.0))),
    ]

    result = locate_intersection(parse_address("US-411 & SR-20"), *CITY, ways)

    assert result.hit
    assert (result.lat, result.lon) == pytest.approx((36.0, -96.99))
    assert result.notes == ()


def test_a_missing_road_on_either_side_is_reported():
    address = parse_address("US-411 & SR-20")

    assert (
        locate_intersection(address, *CITY, [NORTH_SOUTH_GA_20]).status
        == "road_a_not_found"
    )
    assert (
        locate_intersection(address, *CITY, [EAST_WEST_US_411]).status
        == "road_b_not_found"
    )


def test_ways_far_from_the_city_are_ignored():
    far_us_411 = RoadWay(11, "US 411", ((36.3, -97.1), (36.3, -96.9)))  # 33 km north

    result = locate_intersection(
        parse_address("US-411 & SR-20"), *CITY, [far_us_411, NORTH_SOUTH_GA_20]
    )

    assert result.status == "road_a_not_found"


def test_roads_that_never_meet():
    parallel_ga_20 = RoadWay(21, "GA 20", ((36.01, -97.1), (36.01, -96.9)))

    result = locate_intersection(
        parse_address("US-411 & SR-20"), *CITY, [EAST_WEST_US_411, parallel_ga_20]
    )

    assert result.status == "roads_do_not_meet"


def test_roads_that_meet_only_beyond_the_search_radius():
    # GA 20 runs 21 km east of the city: close enough to be read, too far for its crossing.
    east_ga_20 = RoadWay(
        22, "GA 20", ((35.9, -96.767), (36.0, -96.767), (36.1, -96.767))
    )
    long_us_411 = RoadWay(12, "US 411", ((36.0, -97.1), (36.0, -96.5)))

    result = locate_intersection(
        parse_address("US-411 & SR-20"), *CITY, [long_us_411, east_ga_20]
    )

    assert result.status == "roads_do_not_meet"


def test_one_way_carrying_both_roads_is_a_shared_stretch():
    both = RoadWay(40, "US 411;GA 20", ((36.0, -97.02), (36.0, -96.98)))

    result = locate_intersection(parse_address("US-411 & SR-20"), *CITY, [both])

    assert result.hit
    assert result.notes == ("shared_stretch",)


def test_roads_running_side_by_side_for_more_than_a_kilometre_are_a_shared_stretch():
    # GA 20 runs 33 m north of US 411 for 2.7 km, in segments of 450 m.
    alongside = RoadWay(
        23, "GA 20", tuple((36.0003, -97.0 + 0.005 * i) for i in range(7))
    )

    result = locate_intersection(
        parse_address("US-411 & SR-20"), *CITY, [EAST_WEST_US_411, alongside]
    )

    assert result.hit
    assert result.notes == ("shared_stretch",)
