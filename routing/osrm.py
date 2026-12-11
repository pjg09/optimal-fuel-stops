"""The OSRM routing provider, the default of ADR 0005 (details in ADR 0026).

One HTTP GET per route, with the standard library: `overview=full` because the corridor needs the
whole geometry, `polyline6` because it is about five times smaller than GeoJSON. Every failure
becomes one of the RoutingError types of routing.provider.
"""

from __future__ import annotations

import gzip
import json
import urllib.error
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass
from email.message import Message

from routing import polyline
from routing.provider import (
    LatLon,
    NoRoute,
    ProviderTimeout,
    ProviderUnavailable,
    Route,
)

PUBLIC_SERVER = "https://router.project-osrm.org"
TIMEOUT_S = 10.0
NO_ROUTE_CODES = {
    "NoRoute",
    "NoSegment",
}  # a point too far from any road gives NoSegment


@dataclass(frozen=True)
class Download:
    status: int
    body: bytes  # decompressed
    wire_bytes: int  # as received
    content_encoding: str | None


class OsrmProvider:
    name = "osrm"

    def __init__(
        self,
        user_agent: str,
        base_url: str = PUBLIC_SERVER,
        timeout_s: float = TIMEOUT_S,
        opener: Callable = urllib.request.urlopen,
    ) -> None:
        self.user_agent = user_agent
        self.base_url = base_url.rstrip("/")
        self.timeout_s = timeout_s
        self.opener = opener

    def url(self, start: LatLon, finish: LatLon) -> str:
        """OSRM takes longitude first. Six decimals are about 0.1 m."""
        points = ";".join(f"{lon:.6f},{lat:.6f}" for lat, lon in (start, finish))
        return (
            f"{self.base_url}/route/v1/driving/{points}"
            "?overview=full&geometries=polyline6&steps=false&alternatives=false"
        )

    def route(self, start: LatLon, finish: LatLon) -> Route:
        download = self.download(start, finish)
        return parse_response(download.body, download.status)

    def download(self, start: LatLon, finish: LatLon) -> Download:
        request = urllib.request.Request(
            self.url(start, finish),
            headers={"User-Agent": self.user_agent, "Accept-Encoding": "gzip"},
        )
        try:
            with self.opener(request, timeout=self.timeout_s) as response:
                return _download(response.status, response.read(), response.headers)
        except urllib.error.HTTPError as error:
            # OSRM answers errors such as NoRoute with a 400 and a JSON body.
            return _download(error.code, error.read(), error.headers)
        except TimeoutError as error:
            raise ProviderTimeout(
                "The routing service did not answer in time."
            ) from error
        except urllib.error.URLError as error:
            if isinstance(error.reason, TimeoutError):
                raise ProviderTimeout(
                    "The routing service did not answer in time."
                ) from error
            raise ProviderUnavailable(
                f"The routing service could not be reached: {error.reason}."
            ) from error


def _download(status: int, raw: bytes, headers: Message) -> Download:
    encoding = headers.get("Content-Encoding")
    try:
        body = gzip.decompress(raw) if encoding == "gzip" else raw
    except (OSError, EOFError) as error:
        raise ProviderUnavailable(
            "The routing service answered broken compressed data."
        ) from error
    return Download(status, body, len(raw), encoding)


def parse_response(body: bytes, status: int = 200) -> Route:
    try:
        payload = json.loads(body)
        code = payload["code"]
    except (ValueError, TypeError, KeyError) as error:
        raise ProviderUnavailable(
            f"The routing service answered something that is not a route (HTTP {status})."
        ) from error
    if code in NO_ROUTE_CODES:
        raise NoRoute(f"There is no road route between the two points ({code}).")
    if code != "Ok" or not payload.get("routes"):
        message = payload.get("message", code)
        raise ProviderUnavailable(f"The routing service failed: {message}")
    route = payload["routes"][0]
    try:
        points = polyline.decode(route["geometry"])
    except ValueError as error:
        raise ProviderUnavailable(
            "The routing service answered a broken geometry."
        ) from error
    return Route(float(route["distance"]), float(route["duration"]), points)
