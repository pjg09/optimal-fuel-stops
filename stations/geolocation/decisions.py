"""Which point each station gets, and the checks of verification layer 1 (ADR 0004, ADR 0023,
ADR 0024).

The exit tier wins, then the intersection tier, then the city point. A tier's point is dropped,
and the station flagged, when:

- it falls outside the station's state,
- it is an intersection of two roads that share a stretch (the pilot found those off by up to
  33 km), unless an OSM fuel station of the station's brand lies within 1.5 km of it,
- both tiers found a point and they are more than 1.5 km apart (the pilot found them within
  155 m whenever the roads do not share a stretch). When a fuel station of the brand lies within
  1.5 km of exactly one of the two points, that point is kept. Otherwise both are dropped.

Problems of the intersection are not flagged when the station gets its exit point: they do not
change its point. Other checks only flag the station for review and keep its point: a point far
from its city, no fuel station near an exit or intersection point, an exit letter that differs,
or another exit with the same number on the same highway near the city.

Two checks listed in ADR 0004 hold by construction and are not repeated here: the exit tier only
accepts junctions on the named highway, and both tiers search within a fixed radius of the city.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from enum import StrEnum

from stations.geolocation.evidence import FuelEvidence
from stations.geolocation.geometry import haversine_m
from stations.geolocation.places import CityPoint
from stations.geolocation.tiers import TierResult

AGREEMENT_M = 1_500
# The stations the pilot confirmed by brand were a median 4.4 km from their city, at most 32.9.
FAR_FROM_CITY_M = 25_000
FUEL_NEARBY_M = 1_500
BRAND_CONFIRMS_M = (
    1_500  # a fuel station of the brand this close confirms a tier's point
)


class Precision(StrEnum):
    EXIT = "exit"
    INTERSECTION = "intersection"
    CITY = "city"


@dataclass(frozen=True)
class Decision:
    precision: Precision | None  # None: the station could not be located at all
    lat: float | None
    lon: float | None
    flags: tuple[str, ...]


def decide(
    exit_result: TierResult,
    intersection_result: TierResult,
    city: CityPoint | None,
    city_status: str,
    in_state: Callable[[float, float], bool],
    exit_brand_m: float | None = None,
    intersection_brand_m: float | None = None,
) -> Decision:
    """Choose the point of one station.

    `in_state(lat, lon)` tests the station's own state. `exit_brand_m` and `intersection_brand_m`
    are the distances from each tier's point to the nearest OSM fuel station of the brand.
    """
    if city is None:
        return Decision(None, None, None, (f"city_{city_status}",))

    flags: list[str] = []
    exit_point = _usable(exit_result, "exit", in_state, flags)
    # Problems of the intersection only matter, and are only flagged, without an exit point.
    intersection_flags: list[str] = []
    intersection_point = _usable(
        intersection_result, "intersection", in_state, intersection_flags
    )
    if "shared_stretch" in intersection_result.notes:
        intersection_flags.append("shared_stretch")
        if _confirmed(intersection_brand_m):
            intersection_flags.append("brand_confirms_intersection")
        else:
            intersection_point = None
    both_found = exit_point is not None and intersection_point is not None
    if both_found and haversine_m(*exit_point, *intersection_point) > AGREEMENT_M:
        flags.append("tiers_disagree")
        exit_confirmed = _confirmed(exit_brand_m)
        intersection_confirmed = _confirmed(intersection_brand_m)
        if exit_confirmed and not intersection_confirmed:
            flags.append("brand_confirms_exit")
            intersection_point = None
        elif intersection_confirmed and not exit_confirmed:
            flags.append("brand_confirms_intersection")
            exit_point = None
        else:
            exit_point = intersection_point = None

    if exit_point:
        flags += [note.split(":")[0] for note in exit_result.notes]
        precision, (lat, lon) = Precision.EXIT, exit_point
    elif intersection_point:
        flags += intersection_flags
        precision, (lat, lon) = Precision.INTERSECTION, intersection_point
    else:
        flags += intersection_flags
        if not in_state(city.lat, city.lon):
            flags.append("city_outside_state")
        return Decision(Precision.CITY, city.lat, city.lon, tuple(flags))

    if haversine_m(lat, lon, city.lat, city.lon) > FAR_FROM_CITY_M:
        flags.append("far_from_city")
    return Decision(precision, lat, lon, tuple(flags))


def evidence_flags(decision: Decision, evidence: FuelEvidence) -> tuple[str, ...]:
    """Flags from the fuel stations around an exit or intersection point."""
    if decision.precision not in (Precision.EXIT, Precision.INTERSECTION):
        return ()
    if evidence.nearest_m is None or evidence.nearest_m > FUEL_NEARBY_M:
        return ("no_fuel_nearby",)
    return ()


def _confirmed(distance_m: float | None) -> bool:
    return distance_m is not None and distance_m <= BRAND_CONFIRMS_M


def _usable(
    result: TierResult,
    tier: str,
    in_state: Callable[[float, float], bool],
    flags: list[str],
) -> tuple[float, float] | None:
    if not result.hit or result.lat is None or result.lon is None:
        return None
    if not in_state(result.lat, result.lon):
        flags.append(f"{tier}_outside_state")
        return None
    return result.lat, result.lon
