"""Which tier's point a station gets, and the checks of verification layer 1."""

import pytest

from stations.geolocation.decisions import Decision, Precision, decide, evidence_flags
from stations.geolocation.evidence import FuelEvidence
from stations.geolocation.places import CityPoint, CitySource
from stations.geolocation.tiers import NOT_ELIGIBLE, TierResult

CITY = CityPoint(36.0, -97.0, CitySource.CENSUS)
EXIT = TierResult("hit", 36.0, -96.99)
NEAR_EXIT = TierResult("hit", 36.001, -96.99)  # 111 m from EXIT
FAR_CROSSING = TierResult("hit", 36.05, -96.99)  # 5.6 km from EXIT


def everywhere(lat: float, lon: float) -> bool:
    return True


def nowhere(lat: float, lon: float) -> bool:
    return False


def test_a_station_without_a_city_point_is_not_located():
    assert decide(EXIT, NOT_ELIGIBLE, None, "ambiguous", everywhere) == Decision(
        None, None, None, ("city_ambiguous",)
    )


def test_the_exit_wins_and_its_notes_become_flags():
    exit_result = TierResult(
        "hit", 36.0, -96.99, ("exit_suffix_differs:39B", "other_exits_with_number:1")
    )

    decision = decide(exit_result, NEAR_EXIT, CITY, "census", everywhere)

    assert decision == Decision(
        Precision.EXIT, 36.0, -96.99, ("exit_suffix_differs", "other_exits_with_number")
    )


def test_the_intersection_is_used_when_there_is_no_exit():
    decision = decide(
        TierResult("no_junction_with_number"), NEAR_EXIT, CITY, "census", everywhere
    )

    assert decision == Decision(Precision.INTERSECTION, 36.001, -96.99, ())


def test_tiers_that_disagree_leave_the_station_at_its_city():
    decision = decide(EXIT, FAR_CROSSING, CITY, "census", everywhere)

    assert decision == Decision(Precision.CITY, 36.0, -97.0, ("tiers_disagree",))


def test_a_shared_stretch_drops_the_intersection():
    shared = TierResult("hit", 36.001, -96.99, ("shared_stretch",))

    decision = decide(NOT_ELIGIBLE, shared, CITY, "census", everywhere)

    assert decision == Decision(Precision.CITY, 36.0, -97.0, ("shared_stretch",))


def test_a_shared_stretch_does_not_hide_a_good_exit():
    shared = TierResult("hit", 36.3, -96.99, ("shared_stretch",))

    decision = decide(EXIT, shared, CITY, "census", everywhere)

    assert decision == Decision(Precision.EXIT, 36.0, -96.99, ())


def test_an_intersection_outside_the_state_is_not_flagged_when_the_exit_is_used():
    outside_the_crossing = lambda lat, lon: (lat, lon) != (36.001, -96.99)

    decision = decide(EXIT, NEAR_EXIT, CITY, "census", outside_the_crossing)

    assert decision == Decision(Precision.EXIT, 36.0, -96.99, ())


def test_points_outside_the_state_are_dropped():
    outside_the_exit = lambda lat, lon: (lat, lon) != (36.0, -96.99)

    decision = decide(EXIT, NEAR_EXIT, CITY, "census", outside_the_exit)

    assert decision == Decision(
        Precision.INTERSECTION, 36.001, -96.99, ("exit_outside_state",)
    )


def test_a_city_point_outside_the_state_is_kept_and_flagged():
    decision = decide(NOT_ELIGIBLE, NEAR_EXIT, CITY, "osm", nowhere)

    assert decision == Decision(
        Precision.CITY,
        36.0,
        -97.0,
        ("intersection_outside_state", "city_outside_state"),
    )


def test_a_point_far_from_its_city_is_flagged():
    decision = decide(
        TierResult("hit", 36.3, -97.0), NOT_ELIGIBLE, CITY, "census", everywhere
    )

    assert decision.flags == ("far_from_city",)


@pytest.mark.parametrize(
    ("precision", "nearest_m", "flags"),
    [
        (Precision.EXIT, 300.0, ()),
        (Precision.EXIT, 2_000.0, ("no_fuel_nearby",)),
        (Precision.INTERSECTION, None, ("no_fuel_nearby",)),
        (Precision.CITY, None, ()),
    ],
)
def test_evidence_flags(precision, nearest_m, flags):
    decision = Decision(precision, 36.0, -97.0, ())

    assert evidence_flags(decision, FuelEvidence(nearest_m, None)) == flags


def test_a_shared_stretch_is_kept_when_a_fuel_station_of_the_brand_confirms_it():
    shared = TierResult("hit", 36.001, -96.99, ("shared_stretch",))

    decision = decide(NOT_ELIGIBLE, shared, CITY, "census", everywhere, None, 400.0)

    assert decision == Decision(
        Precision.INTERSECTION,
        36.001,
        -96.99,
        ("shared_stretch", "brand_confirms_intersection"),
    )


def test_a_shared_stretch_with_the_brand_too_far_is_still_dropped():
    shared = TierResult("hit", 36.001, -96.99, ("shared_stretch",))

    decision = decide(NOT_ELIGIBLE, shared, CITY, "census", everywhere, None, 1_600.0)

    assert decision == Decision(Precision.CITY, 36.0, -97.0, ("shared_stretch",))


@pytest.mark.parametrize(
    ("exit_brand_m", "intersection_brand_m", "expected"),
    [
        (
            300.0,
            None,
            (Precision.EXIT, 36.0, -96.99, ("tiers_disagree", "brand_confirms_exit")),
        ),
        (
            None,
            300.0,
            (
                Precision.INTERSECTION,
                36.05,
                -96.99,
                ("tiers_disagree", "brand_confirms_intersection"),
            ),
        ),
        (300.0, 300.0, (Precision.CITY, 36.0, -97.0, ("tiers_disagree",))),
        (2_000.0, None, (Precision.CITY, 36.0, -97.0, ("tiers_disagree",))),
    ],
)
def test_a_fuel_station_of_the_brand_near_only_one_point_settles_a_disagreement(
    exit_brand_m, intersection_brand_m, expected
):
    decision = decide(
        EXIT,
        FAR_CROSSING,
        CITY,
        "census",
        everywhere,
        exit_brand_m,
        intersection_brand_m,
    )

    assert (decision.precision, decision.lat, decision.lon, decision.flags) == expected
