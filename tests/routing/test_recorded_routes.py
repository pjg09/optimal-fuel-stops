"""The recorded OSRM responses: real answers, saved by make record-routes (ADR 0026)."""

import itertools
import json
from pathlib import Path

import pytest

from places import loading
from places.resolution import resolve
from routing.osrm import parse_response
from stations.geolocation.geometry import haversine_m

FIXTURES = Path(__file__).resolve().parent.parent / "fixtures" / "osrm"
METRES_PER_MILE = 1609.344


def recorded(name: str) -> dict:
    return json.loads((FIXTURES / f"{name}.json").read_text())


@pytest.mark.parametrize(
    "name", ["new-york-los-angeles", "chicago-dallas", "dallas-houston"]
)
def test_recorded_routes_run_between_their_places(name):
    record = recorded(name)
    start = resolve(record["start"], loading.gazetteer(), loading.territory())
    finish = resolve(record["finish"], loading.gazetteer(), loading.territory())

    route = parse_response(json.dumps(record["response"]).encode())

    # OSRM starts the route on the road nearest to each point.
    assert haversine_m(start.lat, start.lon, *route.points[0]) < 100
    assert haversine_m(finish.lat, finish.lon, *route.points[-1]) < 100
    # The geometry measures the same length as the road distance OSRM reports.
    length = sum(haversine_m(*a, *b) for a, b in itertools.pairwise(route.points))
    assert length == pytest.approx(route.distance_m, rel=0.005)


def test_the_coast_to_coast_route_is_the_long_one():
    route = parse_response(
        json.dumps(recorded("new-york-los-angeles")["response"]).encode()
    )

    assert route.distance_m / METRES_PER_MILE == pytest.approx(2810.5, abs=0.1)
    assert len(route.points) == 35_368
