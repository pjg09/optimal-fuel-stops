"""The OSRM provider, against fake HTTP answers and recorded responses (ADR 0005, ADR 0026)."""

import gzip
import io
import json
import urllib.error
import urllib.request
from email.message import Message

import pytest

from routing.osrm import OsrmProvider, parse_response
from routing.provider import NoRoute, ProviderTimeout, ProviderUnavailable, Route
from tests.routing.test_polyline import encode

START, FINISH = (32.793333, -96.766513), (29.785785, -95.388955)


def headers(**fields) -> Message:
    message = Message()
    for name, value in fields.items():
        message[name.replace("_", "-")] = value
    return message


def ok_body(points=((32.79, -96.77), (29.79, -95.39))) -> bytes:
    route = {"geometry": encode(points), "distance": 383_500.5, "duration": 15_400}
    return json.dumps({"code": "Ok", "routes": [route]}).encode()


class FakeResponse:
    def __init__(self, body: bytes, status=200, **header_fields):
        self.status, self.body, self.headers = status, body, headers(**header_fields)

    def read(self) -> bytes:
        return self.body

    def __enter__(self):
        return self

    def __exit__(self, *exc_info):
        return False


class FakeOpener:
    """Stands in for urllib.request.urlopen: returns `answer`, or raises it."""

    def __init__(self, answer):
        self.answer, self.requests = answer, []

    def __call__(self, request, timeout):
        self.requests.append((request, timeout))
        if isinstance(self.answer, BaseException):
            raise self.answer
        return self.answer


def provider(answer) -> OsrmProvider:
    return OsrmProvider(
        user_agent="test-agent",
        base_url="https://osrm.test/",
        opener=FakeOpener(answer),
    )


def test_the_url_asks_for_the_full_geometry_longitude_first():
    assert provider(None).url(START, FINISH) == (
        "https://osrm.test/route/v1/driving/-96.766513,32.793333;-95.388955,29.785785"
        "?overview=full&geometries=polyline6&steps=false&alternatives=false"
    )


def test_a_route_is_read_from_a_plain_answer():
    osrm = provider(FakeResponse(ok_body()))

    route = osrm.route(START, FINISH)

    assert route == Route(383_500.5, 15_400.0, [(32.79, -96.77), (29.79, -95.39)])
    request, timeout = osrm.opener.requests[0]
    assert request.get_header("User-agent") == "test-agent"
    assert request.get_header("Accept-encoding") == "gzip"
    assert timeout == 10.0


def test_a_compressed_answer_is_decompressed():
    compressed = gzip.compress(ok_body())
    osrm = provider(FakeResponse(compressed, Content_Encoding="gzip"))

    download = osrm.download(START, FINISH)

    assert (download.status, download.body) == (200, ok_body())
    assert (download.wire_bytes, download.content_encoding) == (len(compressed), "gzip")


def test_broken_compressed_data_is_a_provider_failure():
    osrm = provider(FakeResponse(b"not gzip", Content_Encoding="gzip"))

    with pytest.raises(ProviderUnavailable, match="broken compressed data"):
        osrm.route(START, FINISH)


def http_error(status: int, body: bytes) -> urllib.error.HTTPError:
    return urllib.error.HTTPError(
        "https://osrm.test", status, "error", headers(), io.BytesIO(body)
    )


def test_an_error_answer_with_a_json_body_is_read():
    body = json.dumps({"code": "NoRoute", "message": "Impossible route"}).encode()

    with pytest.raises(NoRoute, match="no road route between the two points"):
        provider(http_error(400, body)).route(START, FINISH)


def test_an_error_answer_without_json_names_its_status():
    with pytest.raises(ProviderUnavailable, match=r"not a route \(HTTP 429\)"):
        provider(http_error(429, b"<html>Too Many Requests</html>")).route(
            START, FINISH
        )


@pytest.mark.parametrize(
    "error",
    [TimeoutError("read timed out"), urllib.error.URLError(TimeoutError("timed out"))],
)
def test_a_timeout_while_connecting_or_reading_is_reported_as_such(error):
    with pytest.raises(ProviderTimeout, match="did not answer in time"):
        provider(error).route(START, FINISH)


def test_an_unreachable_server_is_a_provider_failure():
    error = urllib.error.URLError(ConnectionRefusedError("Connection refused"))

    with pytest.raises(
        ProviderUnavailable, match="could not be reached: Connection refused"
    ):
        provider(error).route(START, FINISH)


@pytest.mark.parametrize(
    ("payload", "error", "message"),
    [
        ({"code": "NoSegment"}, NoRoute, r"\(NoSegment\)"),
        (
            {"code": "InvalidQuery", "message": "Query string malformed"},
            ProviderUnavailable,
            "failed: Query string malformed",
        ),
        ({"code": "TooBig"}, ProviderUnavailable, "failed: TooBig"),
        ({"code": "Ok", "routes": []}, ProviderUnavailable, "failed: Ok"),
        (
            {"code": "Ok", "routes": [{"geometry": "_", "distance": 1, "duration": 1}]},
            ProviderUnavailable,
            "broken geometry",
        ),
        (["not", "an", "object"], ProviderUnavailable, "not a route"),
        ({"routes": []}, ProviderUnavailable, "not a route"),
    ],
)
def test_answers_that_are_not_a_route(payload, error, message):
    with pytest.raises(error, match=message):
        parse_response(json.dumps(payload).encode())


def test_a_body_that_is_not_json_is_a_provider_failure():
    with pytest.raises(ProviderUnavailable, match=r"not a route \(HTTP 200\)"):
        parse_response(b"<html></html>")


def test_the_real_opener_is_blocked_by_the_network_guard():
    real = OsrmProvider(user_agent="test", opener=urllib.request.urlopen)

    with pytest.raises(RuntimeError, match="network connection"):
        real.route(START, FINISH)
