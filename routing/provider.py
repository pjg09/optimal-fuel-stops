"""What the planner needs from a routing service, whichever it is (ADR 0005, ADR 0026)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

LatLon = tuple[float, float]


@dataclass(frozen=True)
class Route:
    distance_m: float  # as the provider measured it along the roads
    duration_s: float
    points: list[LatLon]  # the full geometry, from start to finish


class RoutingError(Exception):
    """The provider gave no usable route. The message is meant for the caller."""


class NoRoute(RoutingError):
    """The provider answered, and there is no road between the two points (422)."""


class ProviderUnavailable(RoutingError):
    """The provider failed or answered something unusable (502)."""


class ProviderTimeout(RoutingError):
    """The provider did not answer in time (504)."""


class RoutingProvider(Protocol):
    name: str  # part of the route cache key (ADR 0013)

    def route(self, start: LatLon, finish: LatLon) -> Route: ...
