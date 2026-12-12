"""A trip: corridor, plan and response figures together (ADR 0012, ADR 0030)."""

import json
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

import numpy as np
import pytest

from planner.corridor import METRES_PER_DEGREE, METRES_PER_MILE, WIDTH_M
from planner.refuelling import NoFeasiblePlan
from planner.trip import plan_trip
from routing.osrm import parse_response
from stations.locations import read_locations
from stations.normalization import read_price_list

REPO = Path(__file__).resolve().parent.parent.parent
DEGREE_MILES = METRES_PER_DEGREE / METRES_PER_MILE  # about 69.1 miles along the equator


def arrays(*stations):
    """(lat, lon, width, price) arrays for stations given as (lat, lon, price)."""
    lat = np.array([s[0] for s in stations], dtype=float)
    lon = np.array([s[1] for s in stations], dtype=float)
    width = np.full(len(stations), WIDTH_M["exit"])
    return lat, lon, width, [Decimal(s[2]) for s in stations]


def test_a_trip_along_the_equator():
    # 10 degrees east, about 691 miles: one station at the start, one 6 degrees on.
    route = np.array([(0.0, 0.0), (0.0, 10.0)])
    stations = arrays((0.0, 0.0, "3.00"), (0.0, 6.0, "2.50"), (0.5, 5.0, "1.00"))

    trip = plan_trip(route, *stations, start_fuel_gallons=0, stop_cost=18)

    assert trip.distance_miles == pytest.approx(10 * DEGREE_MILES)
    assert [line.station for line in trip.stops] == [0, 1]
    first, second = trip.stops
    assert first.mile == 0.0 and second.mile == pytest.approx(6 * DEGREE_MILES)
    assert first.gallons == pytest.approx(
        Decimal(6 * DEGREE_MILES / 10), rel=Decimal("1e-9")
    )
    assert first.price == Decimal("3.00")
    assert first.cost == (first.gallons * Decimal("3.00")).quantize(
        Decimal("0.01"), rounding=ROUND_HALF_UP
    )
    assert trip.gallons == first.gallons + second.gallons
    assert trip.fuel_cost == first.cost + second.cost
    assert trip.start_allowance is None
    assert set(trip.timings_ms) == {"filter", "optimize"}


def test_the_start_allowance_is_a_line_of_its_own():
    route = np.array([(0.0, 0.0), (0.0, 5.0)])
    stations = arrays((0.0, 0.3, "3.00"))  # about 20.7 miles from the start

    trip = plan_trip(route, *stations, start_fuel_gallons=0, stop_cost=18)

    allowance = trip.start_allowance
    assert (allowance.station, allowance.price) == (0, Decimal("3.00"))
    assert allowance.mile == pytest.approx(0.3 * DEGREE_MILES)
    assert float(allowance.gallons) == pytest.approx(0.3 * DEGREE_MILES / 10)
    assert trip.gallons == trip.start_allowance.gallons + trip.stops[0].gallons
    assert trip.fuel_cost == trip.start_allowance.cost + trip.stops[0].cost


def test_start_fuel_is_given_in_gallons():
    route = np.array([(0.0, 0.0), (0.0, 5.0)])  # about 345 miles

    trip = plan_trip(
        route, *arrays((0.0, 0.0, "3.00")), start_fuel_gallons=50, stop_cost=18
    )

    assert trip.stops == () and trip.fuel_cost == Decimal("0.00")


def test_a_route_without_stations_has_no_plan():
    route = np.array([(0.0, 0.0), (0.0, 10.0)])

    with pytest.raises(NoFeasiblePlan):
        plan_trip(
            route, *arrays((40.0, -100.0, "3.00")), start_fuel_gallons=0, stop_cost=18
        )


def test_new_york_to_los_angeles_with_the_committed_stations():
    record = json.loads(
        (REPO / "tests/fixtures/osrm/new-york-los-angeles.json").read_text()
    )
    route = parse_response(json.dumps(record["response"]).encode())
    located = read_locations(REPO / "data/station_locations.csv")
    prices = {
        s.opis_id: s.price
        for s in read_price_list(REPO / "data/fuel-prices-for-be-assessment.csv")
    }
    ids = sorted(located)

    trip = plan_trip(
        np.array(route.points),
        np.array([located[i].lat for i in ids]),
        np.array([located[i].lon for i in ids]),
        np.array([WIDTH_M[located[i].precision.value] for i in ids]),
        [prices[i] for i in ids],
        start_fuel_gallons=0,
        stop_cost=18,
    )

    # Measured on 2026-12-11 and recorded in ADR 0029.
    assert trip.fuel_cost == Decimal("864.51")
    assert len(trip.stops) == 7
    assert min(line.gallons for line in trip.stops) > 2
