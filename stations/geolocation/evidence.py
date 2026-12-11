"""Independent evidence for a located station: OSM fuel stations around its point (ADR 0004).

Evidence never moves a station. It tells the reviewer how much to trust a point: an exit with a
fuel station of the same brand a few hundred metres away is very likely right, an exit with no
fuel station at all deserves a look.

Brand matching is ported from the geolocation pilot. It is deliberately loose (OSM tags brands
inconsistently), so a match is evidence for a point and a missing match is not evidence against.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from stations.geolocation.geometry import PointIndex

EVIDENCE_RADIUS_M = 3_000

# First words too common to identify a brand on their own ("FLYING J", "CIRCLE K").
GENERIC_FIRST_WORDS = frozenset(
    {
        "AUTO", "CIRCLE", "COUNTRY", "DANDY", "DUCK", "EXPRESS", "FAST", "FLYING", "FOOD",
        "FUEL", "GAS", "GENERAL", "GOLDEN", "HOLIDAY", "KENT", "KWIK", "MART", "MINI",
        "PUMP", "QUICK", "ROAD", "ROYAL", "SAPP", "STOP", "STORE", "SUPER", "TRAVEL", "TRUCK",
    }
)  # fmt: skip


@dataclass(frozen=True)
class FuelStation:
    """An OSM amenity=fuel node or area."""

    osm_type: str  # node, way or relation
    osm_id: int
    lat: float
    lon: float
    labels: tuple[str, ...]  # its brand, name, operator and official_name, compacted


@dataclass(frozen=True)
class FuelEvidence:
    nearest_m: float | None  # any fuel station within EVIDENCE_RADIUS_M
    nearest_same_brand_m: float | None


def compact(text: str) -> str:
    """Lowercase letters and digits only: "Love's Travel Stop" becomes "lovestravelstop"."""
    return re.sub(r"[^a-z0-9]", "", text.lower())


def brand_keys(name: str) -> tuple[str, ...]:
    """Short strings that identify the brand of a price list name."""
    words = [
        w
        for w in re.findall(r"[A-Z0-9]+", name.upper().replace("'", ""))
        if not w.isdigit()
    ]
    keys = []
    if len(words) >= 2:
        keys.append((words[0] + words[1]).lower())  # "FLYING J" gives "flyingj"
    if words and len(words[0]) >= 4 and words[0] not in GENERIC_FIRST_WORDS:
        keys.append(words[0].lower())  # "PILOT TRAVEL CENTER #31" gives "pilot"
    if words and words[0] == "TA":
        keys += ["travelcenters", "ta"]  # TA Travel Centers
    return tuple(keys)


def is_same_brand(keys: tuple[str, ...], station: FuelStation) -> bool:
    return any(
        label == key or (len(key) >= 4 and key in label)
        for key in keys
        for label in station.labels
        if label
    )


def fuel_evidence(
    name: str, lat: float, lon: float, fuel_stations: PointIndex[FuelStation]
) -> FuelEvidence:
    nearby = fuel_stations.near(lat, lon, EVIDENCE_RADIUS_M)
    keys = brand_keys(name)
    same_brand = [
        distance for distance, station in nearby if is_same_brand(keys, station)
    ]
    return FuelEvidence(
        nearest_m=nearby[0][0] if nearby else None,
        nearest_same_brand_m=same_brand[0] if same_brand else None,
    )
