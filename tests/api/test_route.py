"""GET /api/v1/route and /api/v1/route/map, end to end with recorded routes (ADR 0011, 0012, 0030).

The stations are the committed ones, imported once for this module. The routing provider is a
fake that answers with the routes recorded from OSRM, so no test reaches the network.
"""

import io
import json
from pathlib import Path

import pytest
from django.core.cache import cache
from django.core.management import call_command

from api import planning
from api.serializers import RouteSerializer
from routing.cache import Pace, ProviderBusy, RouteCache
from routing.osrm import parse_response
from routing.provider import NoRoute, ProviderTimeout, ProviderUnavailable, Route
from stations.arrays import station_arrays
from stations.models import Station

FIXTURES = Path(__file__).resolve().parent.parent / "fixtures" / "osrm"
RECORDED = {
    ("New York, NY", "Los Angeles, CA"): "new-york-los-angeles",
    ("Chicago, IL", "Dallas, TX"): "chicago-dallas",
    ("Dallas, TX", "Houston, TX"): "dallas-houston",
}

pytestmark = pytest.mark.django_db


@pytest.fixture(scope="module")
def committed_stations(django_db_setup, django_db_blocker):
    with django_db_blocker.unblock():
        call_command("import_stations", stdout=io.StringIO())
    station_arrays.cache_clear()
    yield
    station_arrays.cache_clear()
    with django_db_blocker.unblock():
        Station.objects.all().delete()


def recorded(name: str) -> Route:
    record = json.loads((FIXTURES / f"{name}.json").read_text())
    return parse_response(json.dumps(record["response"]).encode())


class FakeProvider:
    name = "fake"

    def __init__(self, answer):
        self.answer, self.calls = answer, 0

    def route(self, start, finish):
        self.calls += 1
        if isinstance(self.answer, Exception):
            raise self.answer
        return self.answer


@pytest.fixture
def provider(monkeypatch, committed_stations):
    """Install a fake provider: give it a route, a recorded route name, or an error."""

    def install(answer):
        fake = FakeProvider(recorded(answer) if isinstance(answer, str) else answer)
        routes = RouteCache(fake, cache, Pace(cache, "pace:fake"))
        monkeypatch.setattr(planning, "route_cache", lambda: routes)
        return fake

    return install


def get_route(client, start, finish, **params):
    return client.get("/api/v1/route", {"start": start, "finish": finish, **params})


def test_new_york_to_los_angeles(client, provider):
    fake = provider("new-york-los-angeles")

    response = get_route(client, "New York, NY", "Los Angeles, CA")

    assert response.status_code == 200
    body = response.json()
    assert body["start"] == {
        "query": "New York, NY",
        "name": "New York, NY",
        "lat": 40.66271,
        "lon": -73.93868,
    }
    assert body["finish"]["name"] == "Los Angeles, CA"
    summary = body["summary"]
    assert summary["distance_miles"] == 2806.1
    assert summary["fuel_cost_usd"] == "864.51"
    assert summary["stops"] == len(body["stops"]) == 7
    assert summary["start_fuel_gallons"] == 0.0
    assert summary["stop_cost_usd"] == "18.00"
    assert body["start_allowance"]["mile"] == 9.0
    stop = body["stops"][0]
    assert stop["number"] == 1
    assert list(stop) == [
        "number",
        "mile",
        "gallons",
        "price_per_gallon",
        "cost_usd",
        "station",
    ]
    assert set(stop["station"]) == {
        "opis_id",
        "name",
        "address",
        "city",
        "state",
        "lat",
        "lon",
        "location_precision",
    }
    assert [s["mile"] for s in body["stops"]] == sorted(
        s["mile"] for s in body["stops"]
    )
    assert body["routing"] == {"provider": "fake", "cached": False}
    assert set(body["timings_ms"]) == {
        "resolve",
        "route",
        "filter",
        "optimize",
        "serialize",
    }
    assert fake.calls == 1


def test_the_map_is_geojson_with_the_route_and_every_stop(client, provider):
    provider("new-york-los-angeles")

    body = get_route(client, "New York, NY", "Los Angeles, CA").json()

    features = body["map"]["features"]
    assert body["map"]["type"] == "FeatureCollection"
    kinds = [feature["properties"]["kind"] for feature in features]
    assert kinds == ["route", "start", "finish"] + ["stop"] * 7
    line = features[0]["geometry"]
    assert line["type"] == "LineString"
    assert 1000 < len(line["coordinates"]) < 35_368  # the simplified copy
    assert line["coordinates"][0] == [-73.93872, 40.6631]  # longitude first
    stop = features[3]["properties"]
    assert stop["number"] == 1 and stop["cost_usd"] == body["stops"][0]["cost_usd"]


def test_the_figures_add_up(client, provider):
    provider("chicago-dallas")

    body = get_route(client, "Chicago, IL", "Dallas, TX").json()

    lines = body["stops"] + (
        [body["start_allowance"]] if body["start_allowance"] else []
    )
    total = sum(float(line["cost_usd"]) for line in lines)
    assert f"{total:.2f}" == body["summary"]["fuel_cost_usd"]


def test_a_repeated_request_does_not_call_the_provider(client, provider):
    fake = provider("dallas-houston")

    first = get_route(client, "Dallas, TX", "Houston, TX")
    second = get_route(client, "dallas, tx", "Houston,TX")

    assert fake.calls == 1
    assert first.json()["routing"]["cached"] is False
    assert second.json()["routing"]["cached"] is True
    assert second.json()["stops"] == first.json()["stops"]


def test_each_step_is_timed_in_a_server_timing_header(client, provider):
    provider("dallas-houston")

    response = get_route(client, "Dallas, TX", "Houston, TX")

    metrics = [part.split(";")[0] for part in response["Server-Timing"].split(", ")]
    assert metrics == ["resolve", "route", "filter", "optimize", "serialize"]


def test_fuel_in_the_tank_and_free_stops_change_the_plan(client, provider):
    provider("chicago-dallas")

    default = get_route(client, "Chicago, IL", "Dallas, TX").json()
    full = get_route(client, "Chicago, IL", "Dallas, TX", start_fuel_gallons=50).json()
    free = get_route(client, "Chicago, IL", "Dallas, TX", stop_cost=0).json()

    assert full["start_allowance"] is None
    assert float(full["summary"]["fuel_cost_usd"]) < float(
        default["summary"]["fuel_cost_usd"]
    )
    assert free["summary"]["stops"] > default["summary"]["stops"]
    assert float(free["summary"]["fuel_cost_usd"]) < float(
        default["summary"]["fuel_cost_usd"]
    )


def test_a_point_given_as_coordinates(client, provider):
    provider("dallas-houston")

    body = get_route(client, "32.7933,-96.7665", "Houston, TX").json()

    assert body["start"]["name"] == "32.7933,-96.7665"


def test_the_body_is_what_the_schema_describes(client, provider):
    provider("dallas-houston")

    body = get_route(client, "Dallas, TX", "Houston, TX").json()

    assert RouteSerializer(body).data == body


def error_of(response) -> dict:
    return response.json()["error"]


@pytest.mark.parametrize(
    ("params", "field"),
    [
        ({"start": "Dallas, TX"}, "finish"),
        (
            {"start": "Dallas, TX", "finish": "Houston, TX", "start_fuel_gallons": 60},
            "start_fuel_gallons",
        ),
        (
            {
                "start": "Dallas, TX",
                "finish": "Houston, TX",
                "start_fuel_gallons": "-1",
            },
            "start_fuel_gallons",
        ),
        (
            {"start": "Dallas, TX", "finish": "Houston, TX", "stop_cost": "nan"},
            "stop_cost",
        ),
        (
            {"start": "Dallas, TX", "finish": "Houston, TX", "stop_cost": "lots"},
            "stop_cost",
        ),
    ],
)
def test_invalid_parameters_are_named(client, provider, params, field):
    fake = provider("dallas-houston")

    response = client.get("/api/v1/route", params)

    assert response.status_code == 400
    assert error_of(response)["code"] == "invalid_parameters"
    assert field in error_of(response)["fields"]
    assert fake.calls == 0


@pytest.mark.parametrize(
    ("start", "code", "message"),
    [
        ("Atlantis, TX", "unknown_place", "'Atlantis, TX' is not a place"),
        (
            "Toronto, ON",
            "outside_contiguous_us",
            "outside the contiguous United States",
        ),
        (
            "43.65,-79.38",
            "outside_contiguous_us",
            "outside the contiguous United States",
        ),
        ("somewhere", "invalid_location", "is not a location"),
    ],
)
def test_places_that_cannot_be_used_are_explained(
    client, provider, start, code, message
):
    fake = provider("dallas-houston")

    response = get_route(client, start, "Houston, TX")

    assert response.status_code == 400
    assert error_of(response)["code"] == code
    assert message in error_of(response)["message"]
    assert fake.calls == 0


def test_an_ambiguous_place_lists_its_candidates(client, provider):
    provider("dallas-houston")

    response = get_route(client, "Mount Olive, AL", "Houston, TX")

    assert response.status_code == 400
    error = error_of(response)
    assert error["code"] == "ambiguous_place"
    assert [c["name"] for c in error["candidates"]] == [
        "Mount Olive, AL",
        "Mount Olive, AL",
    ]
    assert {"lat", "lon"} <= set(error["candidates"][0])


def test_a_stretch_without_stations_is_unprocessable(client, provider):
    # 600 miles across the Gulf of Mexico: no station along it.
    provider(Route(965_000.0, 36_000.0, [(26.0, -95.0), (26.0, -85.3)]))

    response = get_route(client, "Dallas, TX", "Houston, TX")

    assert response.status_code == 422
    error = error_of(response)
    assert error["code"] == "no_feasible_plan"
    assert error["gap"]["from_mile"] == 0.0


@pytest.mark.parametrize(
    ("failure", "status", "code"),
    [
        (NoRoute("no road"), 422, "no_route"),
        (ProviderUnavailable("down"), 502, "routing_unavailable"),
        (ProviderBusy("busy"), 503, "routing_busy"),
        (ProviderTimeout("slow"), 504, "routing_timeout"),
    ],
)
def test_routing_failures_have_their_status(client, provider, failure, status, code):
    provider(failure)

    response = get_route(client, "Dallas, TX", "Houston, TX")

    assert response.status_code == status
    assert error_of(response) == {"code": code, "message": str(failure)}
    assert response.has_header("Retry-After") is (status == 503)


def test_the_map_page_draws_the_route(client, provider):
    provider("dallas-houston")

    response = client.get(
        "/api/v1/route/map", {"start": "Dallas, TX", "finish": "Houston, TX"}
    )

    assert response.status_code == 200
    assert response["Content-Type"].startswith("text/html")
    page = response.content.decode()
    assert "<title>Dallas, TX to Houston, TX" in page
    assert 'integrity="sha256-20nQCchB9co0qIjJZRGuk2/Z9VM+kNiyxNV1lvTlZBo="' in page
    assert '<script id="route-map" type="application/json">' in page
    assert "OpenStreetMap</a> contributors" in page
    assert response.has_header("Server-Timing")
    assert response["Referrer-Policy"] == "strict-origin-when-cross-origin"


def test_the_map_page_explains_an_error_with_its_status(client, provider):
    provider("dallas-houston")

    response = client.get(
        "/api/v1/route/map", {"start": "Atlantis, TX", "finish": "Houston, TX"}
    )

    assert response.status_code == 400
    page = response.content.decode()
    assert "Route not available" in page
    assert "<code>unknown_place</code>" in page
