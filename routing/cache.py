"""Routes cached across requests and workers, and a polite pace for the provider (ADR 0013, ADR 0031).

A route is cached by provider and by start and finish rounded to four decimals (about 11 m), and
the provider is asked for exactly those rounded points, so a cached route is the route of the
request. The cache keeps the full geometry, for the corridor, and the indices of its simplified
copy, for the response, so a cached request does no geometry work beyond the corridor.

The pace is at most one call per second to the provider, for every worker of the server together:
each call first claims a one-second slot in the shared cache (PostgreSQL, ADR 0015). A call that
finds no free slot within a short wait gives up with ProviderBusy (503).
"""

from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import dataclass

import numpy as np

from planner.simplify import simplify
from routing.provider import LatLon, Route, RoutingError, RoutingProvider

DECIMALS = 4  # about 11 m: below the corridor's precision
TTL_S = 7 * 24 * 3600
SLOT_S = 1.0  # the public OSRM server asks for one request per second at most
WAIT_S = 3.0  # a slot frees 1 to 2 s after its claim: expiry is kept in whole seconds
POLL_S = 0.05


class ProviderBusy(RoutingError):
    """Another request is using the provider's slot (503)."""


@dataclass(frozen=True)
class CachedRoute:
    distance_m: float
    duration_s: float
    points: np.ndarray  # (n, 2) latitude and longitude of the full geometry
    display: np.ndarray  # indices of the simplified copy


class Pace:
    """At most one call per SLOT_S across processes, through a cache with an atomic `add`."""

    def __init__(
        self,
        cache,
        key: str,
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self.cache, self.key, self.clock, self.sleep = cache, key, clock, sleep

    def claim(self) -> None:
        deadline = self.clock() + WAIT_S
        while not self.cache.add(self.key, True, timeout=SLOT_S):
            if self.clock() >= deadline:
                raise ProviderBusy(
                    "The routing service is busy with other requests. Try again in a moment."
                )
            self.sleep(POLL_S)


class RouteCache:
    def __init__(self, provider: RoutingProvider, cache, pace: Pace) -> None:
        self.provider, self.cache, self.pace = provider, cache, pace

    def key(self, start: LatLon, finish: LatLon) -> str:
        (a, b), (c, d) = rounded(start), rounded(finish)
        return f"route:{self.provider.name}:{a},{b};{c},{d}"

    def get(self, start: LatLon, finish: LatLon) -> tuple[CachedRoute, bool]:
        """The route between the two points, and whether it came from the cache."""
        key = self.key(start, finish)
        cached = self.cache.get(key)
        if cached is not None:
            return cached, True
        self.pace.claim()
        route = self.provider.route(rounded(start), rounded(finish))
        entry = prepare(route)
        self.cache.set(key, entry, timeout=TTL_S)
        return entry, False


def rounded(point: LatLon) -> LatLon:
    return round(point[0], DECIMALS), round(point[1], DECIMALS)


def prepare(route: Route) -> CachedRoute:
    points = np.asarray(route.points, dtype=float)
    return CachedRoute(
        route.distance_m,
        route.duration_s,
        points,
        simplify(points[:, 0], points[:, 1]),
    )
