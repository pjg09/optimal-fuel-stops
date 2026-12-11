"""Locate every station and build the reviewable outputs (ADR 0004, ADR 0023).

The locate_stations command reads the files and calls these functions. Everything here is pure:
the same stations and OSM data always give the same rows.

Review by a person (verification layers 2 and 3 of ADR 0004) is recorded in two hand-written
files that the command reads back, so a re-run never loses it:

- overrides.csv: one row per reviewed station. With coordinates it moves the station, without
  them it keeps the computed point. Either way it states the precision.
- audit.csv: a verdict ("correct" or "wrong") for stations of the random audit sample.
"""

from __future__ import annotations

import math
import random
from collections import Counter, defaultdict
from collections.abc import Iterable
from dataclasses import dataclass, replace
from typing import Any

from stations.geolocation.addresses import ParsedAddress, osm_ref_tokens
from stations.geolocation.decisions import Decision, Precision, decide, evidence_flags
from stations.geolocation.evidence import FuelEvidence, FuelStation, fuel_evidence
from stations.geolocation.geometry import (
    EARTH_RADIUS_M,
    PointIndex,
    Region,
    haversine_m,
)
from stations.geolocation.places import CityLookup, CityPoint
from stations.geolocation.tiers import (
    NOT_ELIGIBLE,
    ROAD_MARGIN_M,
    ROAD_SEARCH_RADIUS_M,
    Junction,
    RoadWay,
    TierResult,
    locate_exit,
    locate_intersection,
)
from stations.normalization import Station

AUDIT_SEED = 20261210
AUDIT_SIZE = 50  # per tier
AUDIT_VERDICTS = ("correct", "wrong")
COORDINATE_DECIMALS = 6  # about 0.1 m


class ReviewError(ValueError):
    """A hand-written review file does not have the expected content."""


@dataclass(frozen=True)
class StationLocation:
    station: Station
    address: ParsedAddress
    city: CityLookup
    exit: TierResult
    intersection: TierResult
    decision: Decision
    evidence: FuelEvidence | None  # None when the station has no point
    flags: tuple[str, ...]
    # Distance from each tier's own point to a fuel station of the brand, to help a reviewer
    # choose between them when they disagree.
    exit_brand_m: float | None = None
    intersection_brand_m: float | None = None
    override: str | None = None  # the reason of a reviewer's override


@dataclass(frozen=True)
class Override:
    opis_id: int
    precision: Precision
    lat: float | None  # None: keep the computed point
    lon: float | None
    reason: str


# Road ways are found through a grid of cells in degrees, about 28 km of latitude each.
GRID_DEGREES = 0.25
ROAD_REACH_M = ROAD_SEARCH_RADIUS_M + ROAD_MARGIN_M


class RoadFilter:
    """Decides which OSM road ways to keep while reading: those an intersection address may need.

    A way is kept when its ref has a number that an intersection-eligible station names, and its
    bounding box reaches a grid cell near that station's city.
    """

    def __init__(self, wanted: Iterable[tuple[str, float, float]]) -> None:
        """`wanted` holds (road number, city lat, city lon) triples."""
        self.numbers_by_cell: dict[tuple[int, int], set[str]] = defaultdict(set)
        for number, lat, lon in wanted:
            for cell in _cells_around(lat, lon, ROAD_REACH_M):
                self.numbers_by_cell[cell].add(number)

    def __call__(self, ref: str, points: list[tuple[float, float]]) -> bool:
        numbers = _ref_numbers(ref)
        return any(
            numbers & self.numbers_by_cell.get(cell, set())
            for cell in _cells_covering(points)
        )


class RoadIndex:
    """Road ways by the numbers of their ref and the grid cells their bounding box covers.

    Finds the ways of a station's roads near its city without looking at the same road number
    in the rest of the country.
    """

    def __init__(self, ways: Iterable[RoadWay]) -> None:
        self.ways: dict[tuple[str, int, int], list[RoadWay]] = defaultdict(list)
        for way in ways:
            for number in _ref_numbers(way.ref):
                for row, column in _cells_covering(way.points):
                    self.ways[number, row, column].append(way)

    def near(self, numbers: Iterable[str], lat: float, lon: float) -> list[RoadWay]:
        """The ways with any of `numbers` that may come within reach of (lat, lon)."""
        found = {
            way.osm_id: way
            for number in numbers
            for row, column in _cells_around(lat, lon, ROAD_REACH_M)
            for way in self.ways.get((number, row, column), ())
        }
        return [found[osm_id] for osm_id in sorted(found)]


def _ref_numbers(ref: str) -> set[str]:
    return {number for _, number, _ in osm_ref_tokens(ref)}


def _cell(lat: float, lon: float) -> tuple[int, int]:
    return math.floor(lat / GRID_DEGREES), math.floor(lon / GRID_DEGREES)


def _cells_between(
    low: tuple[int, int], high: tuple[int, int]
) -> list[tuple[int, int]]:
    return [
        (row, column)
        for row in range(low[0], high[0] + 1)
        for column in range(low[1], high[1] + 1)
    ]


def _cells_around(lat: float, lon: float, reach_m: float) -> list[tuple[int, int]]:
    """The grid cells that a circle of `reach_m` around (lat, lon) touches."""
    lat_span = reach_m / (EARTH_RADIUS_M * math.pi / 180)
    lon_span = lat_span / math.cos(math.radians(lat))
    return _cells_between(
        _cell(lat - lat_span, lon - lon_span), _cell(lat + lat_span, lon + lon_span)
    )


def _cells_covering(points: Iterable[tuple[float, float]]) -> list[tuple[int, int]]:
    """The grid cells of the bounding box of `points`, given as (lat, lon)."""
    lats, lons = zip(*points, strict=True)
    return _cells_between(_cell(min(lats), min(lons)), _cell(max(lats), max(lons)))


def wanted_roads(
    addresses: dict[int, ParsedAddress], cities: dict[int, CityLookup]
) -> list[tuple[str, float, float]]:
    """(road number, city lat, city lon) for every road of every intersection-eligible address."""
    wanted = []
    for opis_id, address in addresses.items():
        point = cities[opis_id].point
        if point is None or not (address.side_a and address.side_b):
            continue
        for road in address.side_a + address.side_b:
            wanted.append((road.number, point.lat, point.lon))
    return wanted


def locate_all(
    stations: list[Station],
    addresses: dict[int, ParsedAddress],
    cities: dict[int, CityLookup],
    junctions: list[Junction],
    road_ways: list[RoadWay],
    states: dict[str, Region],
    fuel_stations: PointIndex[FuelStation],
) -> list[StationLocation]:
    junctions_by_number: dict[str, list[Junction]] = defaultdict(list)
    for junction in junctions:
        if junction.exit_number is not None:
            junctions_by_number[junction.exit_number].append(junction)
    roads = RoadIndex(road_ways)

    results = []
    for station in stations:
        address, city = addresses[station.opis_id], cities[station.opis_id]
        exit_result = intersection_result = NOT_ELIGIBLE
        if city.point is not None:
            lat, lon = city.point.lat, city.point.lon
            exit_result = locate_exit(
                address,
                lat,
                lon,
                junctions_by_number.get(address.exit_number or "", []),
            )
            numbers = {road.number for road in address.side_a + address.side_b}
            intersection_result = locate_intersection(
                address, lat, lon, roads.near(numbers, lat, lon)
            )
        in_state = states[station.state].contains
        decision = decide(
            exit_result, intersection_result, city.point, city.status, in_state
        )
        evidence = None
        flags = decision.flags
        if decision.lat is not None and decision.lon is not None:
            evidence = fuel_evidence(
                station.name, decision.lat, decision.lon, fuel_stations
            )
            flags += evidence_flags(decision, evidence)
        results.append(
            StationLocation(
                station,
                address,
                city,
                exit_result,
                intersection_result,
                decision,
                evidence,
                flags,
                _brand_m(station.name, exit_result, fuel_stations),
                _brand_m(station.name, intersection_result, fuel_stations),
            )
        )
    return results


def _brand_m(
    name: str, result: TierResult, fuel_stations: PointIndex[FuelStation]
) -> float | None:
    if result.lat is None or result.lon is None:
        return None
    return fuel_evidence(
        name, result.lat, result.lon, fuel_stations
    ).nearest_same_brand_m


def read_overrides(
    rows: Iterable[dict[str, str]], known_ids: set[int]
) -> dict[int, Override]:
    """Overrides from the rows of overrides.csv, checked against the known OPIS IDs."""
    overrides = {}
    for line, row in enumerate(rows, start=2):
        try:
            opis_id = int(row["opis_id"])
            precision = Precision(row["location_precision"])
            lat = float(row["latitude"]) if row["latitude"].strip() else None
            lon = float(row["longitude"]) if row["longitude"].strip() else None
        except (KeyError, ValueError) as error:
            raise ReviewError(f"overrides line {line}: {error}") from None
        if opis_id not in known_ids:
            raise ReviewError(f"overrides line {line}: unknown OPIS ID {opis_id}")
        if (lat is None) != (lon is None):
            raise ReviewError(
                f"overrides line {line}: give both coordinates or neither"
            )
        if not row.get("reason", "").strip():
            raise ReviewError(f"overrides line {line}: a reason is required")
        overrides[opis_id] = Override(
            opis_id, precision, lat, lon, row["reason"].strip()
        )
    return overrides


def apply_overrides(
    results: list[StationLocation], overrides: dict[int, Override]
) -> list[StationLocation]:
    applied = []
    for result in results:
        override = overrides.get(result.station.opis_id)
        if override is None:
            applied.append(result)
            continue
        lat = override.lat if override.lat is not None else result.decision.lat
        lon = override.lon if override.lon is not None else result.decision.lon
        if lat is None or lon is None:
            raise ReviewError(
                f"override of OPIS ID {override.opis_id}: the station has no computed point, "
                "so the override needs coordinates"
            )
        decision = replace(
            result.decision, precision=override.precision, lat=lat, lon=lon
        )
        applied.append(replace(result, decision=decision, override=override.reason))
    return applied


def location_rows(results: list[StationLocation]) -> list[dict[str, Any]]:
    """The rows of data/station_locations.csv: one per station with a point."""
    return [
        {
            "opis_id": r.station.opis_id,
            "latitude": _round(r.decision.lat),
            "longitude": _round(r.decision.lon),
            "location_precision": r.decision.precision.value,
        }
        for r in results
        if r.decision.precision is not None
    ]


def evidence_rows(results: list[StationLocation]) -> list[dict[str, Any]]:
    """Everything known about how each station was located, for review and statistics."""
    rows = []
    for r in results:
        city = r.city.point
        lat, lon = r.decision.lat, r.decision.lon
        rows.append(
            {
                "opis_id": r.station.opis_id,
                "name": r.station.name,
                "address": r.station.address,
                "city": r.station.city,
                "state": r.station.state,
                "address_class": r.address.address_class.value,
                "city_status": r.city.status,
                "city_latitude": _round(city.lat if city else None),
                "city_longitude": _round(city.lon if city else None),
                "exit_status": r.exit.status,
                "exit_latitude": _round(r.exit.lat),
                "exit_longitude": _round(r.exit.lon),
                "exit_notes": ";".join(r.exit.notes),
                "exit_same_brand_m": _metres(r.exit_brand_m),
                "exit_osm_link": osm_link(r.exit.lat, r.exit.lon),
                "intersection_status": r.intersection.status,
                "intersection_latitude": _round(r.intersection.lat),
                "intersection_longitude": _round(r.intersection.lon),
                "intersection_notes": ";".join(r.intersection.notes),
                "intersection_same_brand_m": _metres(r.intersection_brand_m),
                "intersection_osm_link": osm_link(
                    r.intersection.lat, r.intersection.lon
                ),
                "location_precision": r.decision.precision.value
                if r.decision.precision
                else "",
                "latitude": _round(lat),
                "longitude": _round(lon),
                "km_from_city": _km(city, lat, lon),
                "nearest_fuel_m": _metres(r.evidence.nearest_m if r.evidence else None),
                "nearest_same_brand_m": _metres(
                    r.evidence.nearest_same_brand_m if r.evidence else None
                ),
                "flags": ";".join(r.flags),
                "override": r.override or "",
                "osm_link": osm_link(lat, lon),
            }
        )
    return rows


def review_rows(evidence: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Layer 2: the evidence rows of every flagged station, reviewed ones last."""
    flagged = [row for row in evidence if row["flags"]]
    return sorted(flagged, key=lambda row: (bool(row["override"]), row["opis_id"]))


def audit_sample(evidence: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Layer 3: AUDIT_SIZE random stations of each precise tier, with a fixed seed."""
    generator = random.Random(AUDIT_SEED)
    sample = []
    for precision in (Precision.EXIT, Precision.INTERSECTION):
        rows = [row for row in evidence if row["location_precision"] == precision.value]
        sample += generator.sample(rows, min(AUDIT_SIZE, len(rows)))
    return sample


def read_audit(rows: Iterable[dict[str, str]], sample_ids: set[int]) -> dict[int, str]:
    """Verdicts from the rows of audit.csv, only for stations in the current sample."""
    verdicts = {}
    for line, row in enumerate(rows, start=2):
        verdict = row.get("verdict", "").strip()
        if verdict not in AUDIT_VERDICTS:
            raise ReviewError(
                f"audit line {line}: verdict must be one of {AUDIT_VERDICTS}"
            )
        try:
            opis_id = int(row["opis_id"])
        except (KeyError, ValueError) as error:
            raise ReviewError(f"audit line {line}: {error}") from None
        if opis_id in sample_ids:
            verdicts[opis_id] = verdict
    return verdicts


def summarize(
    results: list[StationLocation],
    sample: list[dict[str, Any]],
    verdicts: dict[int, str],
) -> dict[str, Any]:
    """Counts per tier, city source and flag, and the audited accuracy of each tier."""
    accuracy = {}
    for precision in (Precision.EXIT, Precision.INTERSECTION):
        ids = [
            row["opis_id"]
            for row in sample
            if row["location_precision"] == precision.value
        ]
        judged = [verdicts[i] for i in ids if i in verdicts]
        correct = judged.count("correct")
        accuracy[precision.value] = {
            "sampled": len(ids),
            "audited": len(judged),
            "correct": correct,
            "rate": round(correct / len(judged), 4) if judged else None,
            "wilson_95": wilson_interval(correct, len(judged)) if judged else None,
        }
    precisions = Counter(
        r.decision.precision.value if r.decision.precision else "none" for r in results
    )
    return {
        "stations": len(results),
        "location_precision": dict(sorted(precisions.items())),
        "city_status": dict(sorted(Counter(r.city.status for r in results).items())),
        "exit_status": dict(sorted(Counter(r.exit.status for r in results).items())),
        "intersection_status": dict(
            sorted(Counter(r.intersection.status for r in results).items())
        ),
        "flags": dict(
            sorted(Counter(flag for r in results for flag in r.flags).items())
        ),
        "flagged_stations": sum(1 for r in results if r.flags),
        "overrides": sum(1 for r in results if r.override),
        "audit": accuracy,
    }


def wilson_interval(successes: int, total: int, z: float = 1.96) -> list[float]:
    """95% Wilson score interval of a proportion, rounded to 4 decimals."""
    p = successes / total
    centre = (p + z * z / (2 * total)) / (1 + z * z / total)
    half = (
        z
        * math.sqrt(p * (1 - p) / total + z * z / (4 * total * total))
        / (1 + z * z / total)
    )
    return [round(centre - half, 4), round(centre + half, 4)]


def osm_link(lat: float | None, lon: float | None) -> str:
    if lat is None or lon is None:
        return ""
    return f"https://www.openstreetmap.org/?mlat={lat:.6f}&mlon={lon:.6f}#map=17/{lat:.6f}/{lon:.6f}"


def _round(value: float | None) -> float | str:
    return "" if value is None else round(value, COORDINATE_DECIMALS)


def _km(city: CityPoint | None, lat: float | None, lon: float | None) -> float | str:
    if city is None or lat is None or lon is None:
        return ""
    return round(haversine_m(city.lat, city.lon, lat, lon) / 1000, 2)


def _metres(value: float | None) -> int | str:
    return "" if value is None else round(value)
