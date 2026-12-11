"""The record_routes command, with a fake provider: the tests never call OSRM (ADR 0026)."""

import io
import json

import pytest
from django.core.management import CommandError, call_command

from routing.management.commands import record_routes
from routing.osrm import Download, OsrmProvider
from routing.provider import ProviderTimeout


class FakeProvider(OsrmProvider):
    def __init__(self, answers):
        super().__init__(user_agent="test-agent", base_url="https://osrm.test")
        self.answers, self.calls = list(answers), []

    def download(self, start, finish):
        self.calls.append((start, finish))
        answer = self.answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return answer


def ok(name: str) -> Download:
    return Download(200, json.dumps({"code": "Ok", "name": name}).encode(), 12, "gzip")


@pytest.fixture
def pauses(monkeypatch):
    slept = []
    monkeypatch.setattr(record_routes.time, "sleep", slept.append)
    return slept


def use(monkeypatch, fake: FakeProvider) -> FakeProvider:
    monkeypatch.setattr(record_routes, "make_provider", lambda: fake)
    return fake


def test_it_records_every_route_one_second_apart(tmp_path, monkeypatch, pauses, capsys):
    fake = use(monkeypatch, FakeProvider([ok(name) for name in record_routes.ROUTES]))

    call_command("record_routes", out_dir=tmp_path)

    assert pauses == [1.0] * (len(record_routes.ROUTES) - 1)
    assert len(fake.calls) == len(record_routes.ROUTES)
    record = json.loads((tmp_path / "dallas-houston.json").read_text())
    assert record["start"] == "Dallas, TX"
    assert record["finish"] == "Houston, TX"
    assert record["url"] == fake.url(*fake.calls[-1])
    assert record["user_agent"] == "test-agent"
    assert (record["http_status"], record["wire_bytes"]) == (200, 12)
    assert record["content_encoding"] == "gzip"
    assert record["response"] == {"code": "Ok", "name": "dallas-houston"}
    assert "dallas-houston: HTTP 200, 12 bytes (gzip)" in capsys.readouterr().out


def test_it_records_only_the_routes_named(tmp_path, monkeypatch, pauses):
    plain = Download(200, b'{"code": "Ok"}', 14, None)
    use(monkeypatch, FakeProvider([plain]))
    out = io.StringIO()

    call_command("record_routes", "chicago-dallas", out_dir=tmp_path, stdout=out)

    assert [p.name for p in tmp_path.iterdir()] == ["chicago-dallas.json"]
    assert pauses == []
    assert "(not compressed)" in out.getvalue()


def test_an_unknown_route_is_rejected_before_any_call(tmp_path, monkeypatch):
    fake = use(monkeypatch, FakeProvider([]))

    with pytest.raises(CommandError, match="Unknown routes: paris-rome"):
        call_command("record_routes", "paris-rome", out_dir=tmp_path)
    assert fake.calls == []


@pytest.mark.parametrize(
    ("answer", "message"),
    [
        (ProviderTimeout("did not answer in time"), "dallas-houston: did not answer"),
        (
            Download(429, b"Too Many Requests", 17, None),
            "HTTP 429: b'Too Many Requests'",
        ),
    ],
)
def test_a_failed_call_stops_the_recording(
    tmp_path, monkeypatch, pauses, answer, message
):
    use(monkeypatch, FakeProvider([answer]))

    with pytest.raises(CommandError, match=message):
        call_command("record_routes", "dallas-houston", out_dir=tmp_path)
    assert list(tmp_path.iterdir()) == []


def test_a_place_that_does_not_resolve_stops_the_recording(tmp_path, monkeypatch):
    monkeypatch.setitem(record_routes.ROUTES, "nowhere", ("Atlantis, TX", "Dallas, TX"))
    use(monkeypatch, FakeProvider([]))

    with pytest.raises(CommandError, match="'Atlantis, TX' is not a place"):
        call_command("record_routes", "nowhere", out_dir=tmp_path)


def test_the_default_provider_identifies_the_recording():
    assert record_routes.make_provider().user_agent == (
        "optimal-fuel-stops/0.2.0 (route fixture recording)"
    )
