"""The benchmark_routes command, against a fake server: no network (ADR 0013)."""

import io
import urllib.error
from email.message import Message

import pytest
from django.core.cache import cache
from django.core.management import CommandError, call_command

from api.management.commands import benchmark_routes
from places import loading
from routing.providers import route_cache

pytestmark = pytest.mark.django_db


def body(cached: bool, route_ms: float) -> dict:
    return {
        "summary": {"distance_miles": 238.7, "stops": 1},
        "routing": {"provider": "osrm", "cached": cached},
        "timings_ms": {
            "resolve": 0.1,
            "route": route_ms,
            "filter": 1.4,
            "optimize": 0.3,
            "serialize": 0.2,
        },
    }


class FakeServer:
    """Answers the first request of each route as cold, then as cached."""

    def __init__(self, status=200, cold=True):
        self.status, self.cold, self.urls = status, cold, []

    def __call__(self, url):
        first = not self.urls or self.urls[-1] != url
        self.urls.append(url)
        if first and self.cold:
            return self.status, body(False, 900.0), 1.0
        return self.status, body(True, 9.0), 0.012 + 0.001 * (len(self.urls) % 5)


def test_it_writes_a_report_with_cold_and_cached_figures(tmp_path, monkeypatch):
    server = FakeServer()
    monkeypatch.setattr(benchmark_routes, "fetch", server)
    output = tmp_path / "benchmark.md"

    call_command("benchmark_routes", warm=3, output=output, stdout=io.StringIO())

    assert len(server.urls) == len(benchmark_routes.ROUTES) * 4
    assert server.urls[0] == (
        "http://app:8000/api/v1/route?start=New+York%2C+NY&finish=Los+Angeles%2C+CA"
    )
    text = output.read_text()
    assert "- Date: " in text and "- Machine: " in text
    assert "| Dallas, TX to Houston, TX | 238.7 | 1 | 1,000 | 900 | 15 | 16 |" in text
    assert "| Dallas, TX to Houston, TX | 0.1 | 9.0 | 1.4 | 0.3 | 0.2 |" in text


def test_the_cached_route_is_removed_first_so_the_first_request_is_cold(
    monkeypatch, tmp_path
):
    places = loading.gazetteer()
    dallas, houston = places.find("Dallas", "TX"), places.find("Houston", "TX")
    key = route_cache().key((dallas.lat, dallas.lon), (houston.lat, houston.lon))
    cache.set(key, "stale")
    monkeypatch.setattr(benchmark_routes, "ROUTES", [("Dallas, TX", "Houston, TX")])
    monkeypatch.setattr(benchmark_routes, "fetch", FakeServer())

    call_command(
        "benchmark_routes", warm=1, output=tmp_path / "b.md", stdout=io.StringIO()
    )

    assert cache.get(key) is None


def test_an_error_answer_stops_the_benchmark(monkeypatch, tmp_path):
    monkeypatch.setattr(benchmark_routes, "fetch", FakeServer(status=502))

    with pytest.raises(CommandError, match="New York, NY to Los Angeles, CA: HTTP 502"):
        call_command("benchmark_routes", warm=1, output=tmp_path / "b.md")


def test_a_first_request_that_was_cached_stops_the_benchmark(monkeypatch, tmp_path):
    monkeypatch.setattr(benchmark_routes, "fetch", FakeServer(cold=False))

    with pytest.raises(CommandError, match="the first request was not cold"):
        call_command("benchmark_routes", warm=1, output=tmp_path / "b.md")


@pytest.mark.parametrize(
    ("share", "expected"), [(0.5, 10), (0.95, 19), (1.0, 20), (0.0, 1)]
)
def test_percentiles_are_nearest_rank(share, expected):
    assert benchmark_routes.percentile(list(range(20, 0, -1)), share) == expected


def test_the_machine_is_described():
    assert "logical CPUs" in benchmark_routes.machine()


class FakeAnswer:
    def __init__(self, status, payload: bytes):
        self.status, self.payload = status, payload

    def read(self):
        return self.payload

    def __enter__(self):
        return self

    def __exit__(self, *exc_info):
        return False


def test_fetch_reads_the_status_and_the_json_body(monkeypatch):
    monkeypatch.setattr(
        benchmark_routes.urllib.request,
        "urlopen",
        lambda url, timeout: FakeAnswer(200, b'{"ok": true}'),
    )

    status, body, seconds = benchmark_routes.fetch("http://app:8000/api/v1/route")

    assert (status, body) == (200, {"ok": True}) and seconds >= 0


def test_fetch_reads_an_error_answer_too(monkeypatch):
    def refuse(url, timeout):
        raise urllib.error.HTTPError(
            url, 422, "error", Message(), io.BytesIO(b'{"error": 1}')
        )

    monkeypatch.setattr(benchmark_routes.urllib.request, "urlopen", refuse)

    status, body, _ = benchmark_routes.fetch("http://app:8000/api/v1/route")

    assert (status, body) == (422, {"error": 1})


def test_fetch_keeps_the_start_of_a_body_that_is_not_json(monkeypatch):
    monkeypatch.setattr(
        benchmark_routes.urllib.request,
        "urlopen",
        lambda url, timeout: FakeAnswer(
            400, b"\n<!doctype html><h1>Bad Request (400)</h1>"
        ),
    )

    status, body, _ = benchmark_routes.fetch("http://app:8000/api/v1/route")

    assert status == 400 and body == {
        "text": "\n<!doctype html><h1>Bad Request (400)</h1>"
    }


def test_the_machine_without_cpuinfo_is_still_described(monkeypatch):
    monkeypatch.setattr(benchmark_routes.Path, "exists", lambda self: False)

    assert "logical CPUs" in benchmark_routes.machine()
