"""Every error of the route endpoints, with its status and one body shape (ADR 0011, ADR 0030).

The body is always {"error": {"code": ..., "message": ..., and details for some codes}}.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from places.errors import (
    InvalidLocation,
    LocationError,
    OutsideContiguousUS,
    UnknownPlace,
)
from places.gazetteer import AmbiguousPlace
from planner.refuelling import NoFeasiblePlan
from routing.cache import ProviderBusy
from routing.provider import NoRoute, ProviderTimeout, ProviderUnavailable, RoutingError


@dataclass(frozen=True)
class ApiError:
    status: int
    code: str
    message: str
    details: dict = field(default_factory=dict)
    headers: dict = field(default_factory=dict)

    def body(self) -> dict:
        return {"error": {"code": self.code, "message": self.message, **self.details}}


LOCATION_CODES = {
    InvalidLocation: "invalid_location",
    OutsideContiguousUS: "outside_contiguous_us",
    UnknownPlace: "unknown_place",
    AmbiguousPlace: "ambiguous_place",
}

ROUTING_ERRORS = {
    NoRoute: (422, "no_route"),
    ProviderUnavailable: (502, "routing_unavailable"),
    ProviderBusy: (503, "routing_busy"),
    ProviderTimeout: (504, "routing_timeout"),
}


def invalid_parameters(errors: dict) -> ApiError:
    return ApiError(
        400,
        "invalid_parameters",
        "Some parameters are missing or not valid.",
        {
            "fields": {
                name: [str(e) for e in messages] for name, messages in errors.items()
            }
        },
    )


def from_exception(error: LocationError | NoFeasiblePlan | RoutingError) -> ApiError:
    """The API error for a failure of the planning."""
    if isinstance(error, AmbiguousPlace):
        candidates = [
            {"name": f"{p.name}, {p.state}", "lat": p.lat, "lon": p.lon}
            for p in error.candidates
        ]
        return ApiError(400, "ambiguous_place", str(error), {"candidates": candidates})
    if isinstance(error, LocationError):
        return ApiError(400, LOCATION_CODES[type(error)], str(error))
    if isinstance(error, NoFeasiblePlan):
        gap = {
            "from_mile": round(error.gap_start, 1),
            "to_mile": round(error.gap_end, 1),
        }
        return ApiError(422, "no_feasible_plan", str(error), {"gap": gap})
    status, code = ROUTING_ERRORS[type(error)]
    headers = {"Retry-After": "1"} if status == 503 else {}
    return ApiError(status, code, str(error), headers=headers)
