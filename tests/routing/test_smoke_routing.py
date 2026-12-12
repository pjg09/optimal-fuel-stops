"""The smoke_routing command, with a fake provider: the tests never call OSRM (ADR 0014)."""

import io
import json

import pytest
from django.core.management import CommandError, call_command

from routing.management.commands import smoke_routing
from routing.osrm import OsrmProvider, parse_response
from routing.provider import ProviderTimeout, Route

RECORDED = parse_response(
    json.dumps(json.loads(smoke_routing.FIXTURE.read_text())["response"]).encode()
)


class FakeProvider(OsrmProvider):
    def __init__(self, answer):
        super().__init__(user_agent="test-agent", base_url="https://osrm.test")
        self.answer, self.calls = answer, 0

    def route(self, start, finish):
        self.calls += 1
        if isinstance(self.answer, Exception):
            raise self.answer
        return self.answer


def run(monkeypatch, answer) -> tuple[FakeProvider, str]:
    fake = FakeProvider(answer)
    monkeypatch.setattr(smoke_routing, "make_provider", lambda: fake)
    out = io.StringIO()
    call_command("smoke_routing", stdout=out)
    return fake, out.getvalue()


def test_the_recorded_route_passes_with_one_call(monkeypatch):
    fake, output = run(monkeypatch, RECORDED)

    assert fake.calls == 1
    assert (
        "Dallas, TX to Houston, TX, 238.3 miles (+0.00% from the recording)" in output
    )


def test_a_small_change_in_distance_passes(monkeypatch):
    route = Route(RECORDED.distance_m * 1.015, RECORDED.duration_s, RECORDED.points)

    _, output = run(monkeypatch, route)

    assert "(+1.50% from the recording)" in output


def test_a_different_distance_fails(monkeypatch):
    route = Route(RECORDED.distance_m * 1.05, RECORDED.duration_s, RECORDED.points)

    with pytest.raises(CommandError, match=r"distance .* \(\+5\.0%\)"):
        run(monkeypatch, route)


def test_a_route_that_ends_elsewhere_fails(monkeypatch):
    points = [*RECORDED.points[:-1], (29.80, -95.30)]  # about 9 km from Houston's point
    route = Route(RECORDED.distance_m, RECORDED.duration_s, points)

    with pytest.raises(CommandError, match="the route ends .* m from Houston, TX"):
        run(monkeypatch, route)


def test_a_failed_call_fails_with_the_server_named(monkeypatch):
    with pytest.raises(CommandError, match="https://osrm.test: did not answer"):
        run(monkeypatch, ProviderTimeout("did not answer"))


def test_the_default_provider_comes_from_the_settings(settings):
    settings.OSRM_BASE_URL, settings.OSRM_USER_AGENT = "https://osrm.example", "agent"

    provider = smoke_routing.make_provider()

    assert (provider.base_url, provider.user_agent) == ("https://osrm.example", "agent")
