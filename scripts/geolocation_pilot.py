"""Geolocation pilot for ADR 0004 (tiered station geolocation).

Draws a random sample of US stations from the price list and tries to locate
each one with three tiers, in order:

1. exit:         the OSM motorway junction with the exit number of the address,
                 on the highway named in the address, near the city centroid.
2. intersection: the point where the two roads joined by "&" in the address
                 meet, near the city centroid.
3. city:         the city centroid from Nominatim.

Independent evidence is collected for every located point:

- state check: the state Nominatim reverse geocoding gives for the point.
- brand check: an OSM fuel station of the same brand close to the point.
- agreement:   for "I-44, EXIT 283 & US-69" style addresses, the exit tier and
               the intersection tier should land on the same place.

External calls. Nominatim: one search per city (and a free-text retry when the
structured search finds nothing), one reverse lookup per located point, at most
one request per second. Overpass: batched queries for the whole sample (one for
junctions, one for roads, fuel stations in batches of 20 points), because on
2026-12-10 the main instance queued each query for one to two minutes, so
per-station queries would have taken hours. Every response is cached under data/raw/pilot/, so a re-run with
the same sample makes no network calls.

Standard library only. Run it inside the pinned Python image:

    docker run --rm --user "$(id -u):$(id -g)" -v "$PWD":/work -w /work \
        python:3.15.3-slim python -I scripts/geolocation_pilot.py
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import itertools
import json
import math
import random
import re
import statistics
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path

USER_AGENT = "optimal-fuel-stops-geolocation-pilot/0.1"
NOMINATIM_SEARCH_URL = "https://nominatim.openstreetmap.org/search"
NOMINATIM_REVERSE_URL = "https://nominatim.openstreetmap.org/reverse"
OVERPASS_URL = "https://overpass-api.de/api/interpreter"

# Minimum seconds between two live requests to the same service.
MIN_INTERVAL_S = {"nominatim": 1.1, "overpass": 5.0}

EXIT_SEARCH_RADIUS_M = 40_000  # exits of small towns can be far from the centroid
ROAD_SEARCH_RADIUS_M = 20_000
CROSSING_TOLERANCE_M = 100  # two road geometries closer than this "meet"
EXIT_CLUSTER_M = 2_000  # both carriageway nodes of one exit fall within this
CROSSING_CLUSTER_M = 1_000
OVERLAP_EXTENT_M = 1_000  # a crossing cluster longer than this is a shared stretch
POI_RADIUS_LOCATED_M = 3_000
POI_RADIUS_CITY_M = 8_000
BRAND_CONFIRM_M = 1_500
AGREEMENT_M = 1_500

CANADA = {"AB", "BC", "MB", "NB", "NL", "NS", "NT", "NU", "ON", "PE", "QC", "SK", "YT"}

STATE_NAMES = {
    "AL": "Alabama",
    "AR": "Arkansas",
    "AZ": "Arizona",
    "CA": "California",
    "CO": "Colorado",
    "CT": "Connecticut",
    "DC": "District of Columbia",
    "DE": "Delaware",
    "FL": "Florida",
    "GA": "Georgia",
    "IA": "Iowa",
    "ID": "Idaho",
    "IL": "Illinois",
    "IN": "Indiana",
    "KS": "Kansas",
    "KY": "Kentucky",
    "LA": "Louisiana",
    "MA": "Massachusetts",
    "MD": "Maryland",
    "ME": "Maine",
    "MI": "Michigan",
    "MN": "Minnesota",
    "MO": "Missouri",
    "MS": "Mississippi",
    "MT": "Montana",
    "NC": "North Carolina",
    "ND": "North Dakota",
    "NE": "Nebraska",
    "NH": "New Hampshire",
    "NJ": "New Jersey",
    "NM": "New Mexico",
    "NV": "Nevada",
    "NY": "New York",
    "OH": "Ohio",
    "OK": "Oklahoma",
    "OR": "Oregon",
    "PA": "Pennsylvania",
    "RI": "Rhode Island",
    "SC": "South Carolina",
    "SD": "South Dakota",
    "TN": "Tennessee",
    "TX": "Texas",
    "UT": "Utah",
    "VA": "Virginia",
    "VT": "Vermont",
    "WA": "Washington",
    "WI": "Wisconsin",
    "WV": "West Virginia",
    "WY": "Wyoming",
}


# ---------------------------------------------------------------------------
# Polite, cached HTTP
# ---------------------------------------------------------------------------


class ApiClient:
    """Fetches JSON with a per-service rate limit and a file cache."""

    def __init__(self, cache_dir: Path) -> None:
        self.cache_dir = cache_dir
        self.last_call: dict[str, float] = {}
        self.live_calls: dict[str, int] = {"nominatim": 0, "overpass": 0}

    def get(
        self,
        service: str,
        url: str,
        *,
        params: dict | None = None,
        body: str | None = None,
    ) -> dict | list:
        # The key uses the endpoint path, not the host, so the same Overpass
        # query is cached once whichever instance answered it.
        cache_key = (
            urllib.parse.urlsplit(url).path
            + "?"
            + urllib.parse.urlencode(sorted((params or {}).items()))
        )
        if body is not None:
            cache_key += "\n" + body
        path = (
            self.cache_dir
            / service
            / (hashlib.sha256(cache_key.encode()).hexdigest()[:24] + ".json")
        )
        if path.exists():
            return json.loads(path.read_text())

        full_url = url + ("?" + urllib.parse.urlencode(params) if params else "")
        data = (
            urllib.parse.urlencode({"data": body}).encode()
            if body is not None
            else None
        )
        last_error: Exception | None = None
        for attempt in range(4):
            wait = MIN_INTERVAL_S[service] - (
                time.monotonic() - self.last_call.get(service, 0.0)
            )
            if wait > 0:
                time.sleep(wait)
            request = urllib.request.Request(
                full_url, data=data, headers={"User-Agent": USER_AGENT}
            )
            try:
                self.live_calls[service] += 1
                with urllib.request.urlopen(request, timeout=900) as response:
                    raw = response.read()
                payload = json.loads(raw)
            except (
                urllib.error.HTTPError,
                urllib.error.URLError,
                TimeoutError,
                json.JSONDecodeError,
            ) as error:
                # A JSONDecodeError means an HTML error page served with HTTP 200.
                last_error = error
                self.last_call[service] = time.monotonic()
                status = getattr(error, "code", None)
                if status is not None and status not in (429, 502, 503, 504):
                    raise
                print(
                    f"  {service} attempt {attempt + 1} failed: {error!r}",
                    file=sys.stderr,
                )
                time.sleep(30 * (attempt + 1))
                continue
            self.last_call[service] = time.monotonic()
            remark = payload.get("remark", "") if isinstance(payload, dict) else ""
            if "error" in remark.lower():
                # Overpass reports timeouts and memory errors with HTTP 200.
                last_error = RuntimeError(remark)
                print(
                    f"  {service} attempt {attempt + 1} failed: {remark}",
                    file=sys.stderr,
                )
                time.sleep(30 * (attempt + 1))
                continue
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(payload))
            return payload
        raise RuntimeError(f"{service} failed after retries: {last_error!r}")

    def overpass(self, query: str) -> list[dict]:
        payload = self.get("overpass", OVERPASS_URL, body=query)
        assert isinstance(payload, dict)
        return payload["elements"]


# ---------------------------------------------------------------------------
# Stations (normalization rules of ADR 0003)
# ---------------------------------------------------------------------------


@dataclass
class Station:
    opis_id: str
    name: str
    address: str
    city: str
    state: str
    price: float


def load_stations(csv_path: Path) -> list[Station]:
    """One station per OPIS ID, lowest price, name of the lowest-price row."""
    best: dict[str, Station] = {}
    with csv_path.open(newline="", encoding="utf-8-sig") as handle:
        for row in csv.DictReader(handle):
            row = {key: (value or "").strip() for key, value in row.items()}
            if row["State"] in CANADA:
                continue
            price = float(row["Retail Price"])
            current = best.get(row["OPIS Truckstop ID"])
            if current is None or price < current.price:  # strict: first row wins ties
                best[row["OPIS Truckstop ID"]] = Station(
                    opis_id=row["OPIS Truckstop ID"],
                    name=row["Truckstop Name"],
                    address=row["Address"],
                    city=row["City"],
                    state=row["State"],
                    price=price,
                )
    return sorted(best.values(), key=lambda station: int(station.opis_id))


# ---------------------------------------------------------------------------
# Address parsing
# ---------------------------------------------------------------------------

ROAD_KINDS = {
    "I": "I",
    "US": "US",
    "US HWY": "US",
    "SR": "STATE",
    "ST": "STATE",
    "SH": "STATE",
    "STATE HWY": "STATE",
    "STATE ROUTE": "STATE",
    "RT": "STATE",
    "RTE": "STATE",
    "ROUTE": "STATE",
    "HWY": "ANY",
    "CR": "COUNTY",
    "FM": "FM",
    "LOOP": "LOOP",
}
# Longest prefixes first so that "US HWY 9" is not read as "US 9" plus noise.
_PREFIXES = sorted(ROAD_KINDS, key=len, reverse=True)
ROAD_RE = re.compile(
    r"(?<![A-Z])("
    + "|".join(re.escape(p) for p in _PREFIXES)
    + r")[- ]?(\d+)([A-Z]?)(?![A-Z0-9])"
)
EXIT_RE = re.compile(r"\bEXIT\s*#?\s*(\d+)\s*-?\s*([A-Z]?)(?![A-Z0-9])")
MILE_MARKER_RE = re.compile(r"\b(MM|MP|MILE\s*MARKER|MILE\s*POST|MILE)\b")


@dataclass(frozen=True)
class Road:
    kind: str  # I, US, STATE, ANY, COUNTY, FM, LOOP
    number: str
    suffix: str
    label: str


@dataclass
class ParsedAddress:
    address_class: str  # exit, intersection, single_road, mile_marker, other
    exit_number: str | None
    exit_suffix: str
    exit_highways: list[Road]  # roads written before "EXIT"
    side_a: list[Road]  # roads before the first "&"
    side_b: list[Road]  # roads after the first "&"


def _roads_in(text: str) -> list[Road]:
    roads: list[Road] = []
    for match in ROAD_RE.finditer(text):
        road = Road(
            ROAD_KINDS[match.group(1)], match.group(2), match.group(3), match.group(0)
        )
        if all(
            (r.kind, r.number, r.suffix) != (road.kind, road.number, road.suffix)
            for r in roads
        ):
            roads.append(road)
    return roads


def parse_address(address: str) -> ParsedAddress:
    text = " ".join(address.upper().split())
    exit_match = EXIT_RE.search(text)
    all_roads = _roads_in(text)

    if "&" in text:
        before, after = text.split("&", 1)
        side_a, side_b = _roads_in(before), _roads_in(after)
    else:
        side_a, side_b = all_roads, []

    exit_highways = _roads_in(text[: exit_match.start()]) if exit_match else []
    if exit_match and not exit_highways:
        exit_highways = all_roads

    if exit_match and exit_highways:
        address_class = "exit"
    elif side_a and side_b:
        address_class = "intersection"
    elif all_roads and MILE_MARKER_RE.search(text):
        address_class = "mile_marker"
    elif all_roads:
        address_class = "single_road"
    else:
        address_class = "other"

    return ParsedAddress(
        address_class=address_class,
        exit_number=exit_match.group(1) if exit_match else None,
        exit_suffix=exit_match.group(2) if exit_match else "",
        exit_highways=exit_highways,
        side_a=side_a,
        side_b=side_b,
    )


# OSM "ref" values look like "I 44", "US 69;OK 66", "GA 20", "FM 1960".
# Tokens with extra words ("US 69 Business") are alternate routes and do not match.
OSM_REF_TOKEN_RE = re.compile(r"^([A-Za-z][A-Za-z .]*?)[ -]*(\d+)\s*([A-Za-z]?)$")
NON_STATE_PREFIXES = {
    "I",
    "US",
    "CR",
    "CO",
    "COUNTY ROAD",
    "FM",
    "RM",
    "LOOP",
    "SPUR",
    "BUS",
    "PR",
}


def osm_ref_tokens(ref: str) -> list[tuple[str, str, str]]:
    tokens = []
    for part in ref.split(";"):
        match = OSM_REF_TOKEN_RE.match(part.strip())
        if match:
            prefix = match.group(1).upper().replace(".", "").strip()
            tokens.append((prefix, match.group(2), match.group(3).upper()))
    return tokens


def road_matches_ref(road: Road, ref: str) -> bool:
    for prefix, number, suffix in osm_ref_tokens(ref):
        if (number, suffix) != (road.number, road.suffix):
            continue
        if road.kind in ("I", "US", "FM", "LOOP") and prefix == road.kind:
            return True
        if road.kind == "STATE" and prefix not in NON_STATE_PREFIXES:
            return True
        if road.kind == "ANY" and prefix != "I":
            return True
        if road.kind == "COUNTY" and prefix in ("CR", "CO", "COUNTY ROAD"):
            return True
    return False


# ---------------------------------------------------------------------------
# Geometry
# ---------------------------------------------------------------------------

EARTH_RADIUS_M = 6_371_008.8


def haversine_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * EARTH_RADIUS_M * math.asin(math.sqrt(a))


class LocalProjection:
    """Equirectangular projection in metres around an origin. Fine within ~50 km."""

    def __init__(self, lat0: float, lon0: float) -> None:
        self.lat0, self.lon0 = lat0, lon0
        self.kx = EARTH_RADIUS_M * math.cos(math.radians(lat0)) * math.pi / 180
        self.ky = EARTH_RADIUS_M * math.pi / 180

    def to_xy(self, lat: float, lon: float) -> tuple[float, float]:
        return (lon - self.lon0) * self.kx, (lat - self.lat0) * self.ky

    def to_latlon(self, x: float, y: float) -> tuple[float, float]:
        return self.lat0 + y / self.ky, self.lon0 + x / self.kx


Point = tuple[float, float]
Segment = tuple[Point, Point]


def _point_segment(p: Point, a: Point, b: Point) -> tuple[float, Point]:
    ax, ay = a
    dx, dy = b[0] - ax, b[1] - ay
    length2 = dx * dx + dy * dy
    t = (
        0.0
        if length2 == 0
        else max(0.0, min(1.0, ((p[0] - ax) * dx + (p[1] - ay) * dy) / length2))
    )
    closest = (ax + t * dx, ay + t * dy)
    return math.hypot(p[0] - closest[0], p[1] - closest[1]), closest


def segment_gap(s1: Segment, s2: Segment) -> tuple[float, Point]:
    """Shortest distance between two segments and the point where it occurs."""
    (p1, p2), (q1, q2) = s1, s2
    r = (p2[0] - p1[0], p2[1] - p1[1])
    s = (q2[0] - q1[0], q2[1] - q1[1])
    denominator = r[0] * s[1] - r[1] * s[0]
    if denominator != 0:
        qp = (q1[0] - p1[0], q1[1] - p1[1])
        t = (qp[0] * s[1] - qp[1] * s[0]) / denominator
        u = (qp[0] * r[1] - qp[1] * r[0]) / denominator
        if 0 <= t <= 1 and 0 <= u <= 1:
            return 0.0, (p1[0] + t * r[0], p1[1] + t * r[1])
    best = (math.inf, p1)
    for point, (a, b) in ((p1, s2), (p2, s2), (q1, s1), (q2, s1)):
        distance, closest = _point_segment(point, a, b)
        if distance < best[0]:
            best = (
                distance,
                ((point[0] + closest[0]) / 2, (point[1] + closest[1]) / 2),
            )
    return best


def crossing_points(
    segments_a: list[Segment],
    segments_b: list[Segment],
    tolerance: float,
    cell: float = 500.0,
) -> list[Point]:
    """Points where road A and road B come within `tolerance` metres, via a grid index."""
    grid: dict[tuple[int, int], list[int]] = {}
    for index, ((x1, y1), (x2, y2)) in enumerate(segments_a):
        for gx in range(
            int((min(x1, x2) - tolerance) // cell),
            int((max(x1, x2) + tolerance) // cell) + 1,
        ):
            for gy in range(
                int((min(y1, y2) - tolerance) // cell),
                int((max(y1, y2) + tolerance) // cell) + 1,
            ):
                grid.setdefault((gx, gy), []).append(index)
    points: list[Point] = []
    for seg_b in segments_b:
        (x1, y1), (x2, y2) = seg_b
        seen: set[int] = set()
        for gx in range(int(min(x1, x2) // cell), int(max(x1, x2) // cell) + 1):
            for gy in range(int(min(y1, y2) // cell), int(max(y1, y2) // cell) + 1):
                for index in grid.get((gx, gy), ()):
                    if index in seen:
                        continue
                    seen.add(index)
                    distance, point = segment_gap(segments_a[index], seg_b)
                    if distance <= tolerance:
                        points.append(point)
    return points


def cluster(points: list[Point], radius: float) -> list[list[Point]]:
    """Single-linkage clustering (union-find)."""
    parent = list(range(len(points)))

    def find(i: int) -> int:
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    for i in range(len(points)):
        for j in range(i + 1, len(points)):
            if (
                math.hypot(points[i][0] - points[j][0], points[i][1] - points[j][1])
                <= radius
            ):
                parent[find(i)] = find(j)
    groups: dict[int, list[Point]] = {}
    for i, point in enumerate(points):
        groups.setdefault(find(i), []).append(point)
    return list(groups.values())


# ---------------------------------------------------------------------------
# Tiers (pure functions over OSM elements, no network)
# ---------------------------------------------------------------------------


@dataclass
class TierResult:
    status: str  # hit, not_eligible, or a failure cause
    lat: float | None = None
    lon: float | None = None
    clusters: int = 0
    notes: list[str] = field(default_factory=list)

    def point(self) -> tuple[float, float] | None:
        if self.status == "hit" and self.lat is not None and self.lon is not None:
            return self.lat, self.lon
        return None


def locate_exit(
    parsed: ParsedAddress,
    lat: float,
    lon: float,
    junctions: list[dict],
    way_refs_by_node: dict[int, list[str]],
) -> TierResult:
    """Exit tier. `junctions` are motorway_junction nodes; only those near (lat, lon) count."""
    if parsed.address_class != "exit" or parsed.exit_number is None:
        return TierResult("not_eligible")
    number_re = re.compile(rf"^{parsed.exit_number}[A-Za-z]?$")
    nearby = [
        n
        for n in junctions
        if number_re.match(n.get("tags", {}).get("ref", "").strip())
        and haversine_m(lat, lon, n["lat"], n["lon"]) <= EXIT_SEARCH_RADIUS_M
    ]
    if not nearby:
        return TierResult("no_junction_with_number")

    projection = LocalProjection(lat, lon)
    matching: list[tuple[Point, str]] = []
    for node in nearby:
        refs = way_refs_by_node.get(node["id"], [])
        if any(
            road_matches_ref(road, ref) for road in parsed.exit_highways for ref in refs
        ):
            matching.append(
                (
                    projection.to_xy(node["lat"], node["lon"]),
                    node["tags"]["ref"].strip(),
                )
            )
    if not matching:
        return TierResult("number_found_on_other_highway")

    groups = cluster([point for point, _ in matching], EXIT_CLUSTER_M)
    best = min(groups, key=lambda g: min(math.hypot(*p) for p in g))
    x = statistics.fmean(p[0] for p in best)
    y = statistics.fmean(p[1] for p in best)
    wanted = parsed.exit_number + parsed.exit_suffix
    refs_in_best = {ref.upper() for point, ref in matching if point in best}
    notes = (
        []
        if wanted in refs_in_best
        else [f"suffix_mismatch:{'/'.join(sorted(refs_in_best))}"]
    )
    result_lat, result_lon = projection.to_latlon(x, y)
    return TierResult("hit", result_lat, result_lon, clusters=len(groups), notes=notes)


def locate_intersection(
    parsed: ParsedAddress, lat: float, lon: float, road_ways: list[dict]
) -> TierResult:
    """Intersection tier. `road_ways` are OSM ways with geometry; only those near (lat, lon) count."""
    if not (parsed.side_a and parsed.side_b):
        return TierResult("not_eligible")
    projection = LocalProjection(lat, lon)
    segments_a: list[Segment] = []
    segments_b: list[Segment] = []
    shared_stretch = False  # one OSM way carries both roads ("US 50;OH 7")
    for way in road_ways:
        ref = way.get("tags", {}).get("ref", "")
        on_a = any(road_matches_ref(road, ref) for road in parsed.side_a)
        on_b = any(road_matches_ref(road, ref) for road in parsed.side_b)
        if not (on_a or on_b):
            continue
        coords = [projection.to_xy(g["lat"], g["lon"]) for g in way["geometry"]]
        if min(math.hypot(*c) for c in coords) > ROAD_SEARCH_RADIUS_M + 2_000:
            continue  # fetched for another station
        segments = list(itertools.pairwise(coords))
        if on_a:
            segments_a += segments
        if on_b:
            segments_b += segments
        shared_stretch = shared_stretch or (on_a and on_b)

    if not segments_a:
        return TierResult("road_a_not_found")
    if not segments_b:
        return TierResult("road_b_not_found")

    points = [
        p
        for p in crossing_points(segments_a, segments_b, CROSSING_TOLERANCE_M)
        if math.hypot(*p) <= ROAD_SEARCH_RADIUS_M
    ]
    if not points:
        return TierResult("roads_do_not_meet")
    groups = cluster(points, CROSSING_CLUSTER_M)
    best = min(groups, key=lambda g: min(math.hypot(*p) for p in g))
    representative = min(best, key=lambda p: math.hypot(*p))
    extent = max(
        math.hypot(p[0] - representative[0], p[1] - representative[1]) for p in best
    )
    notes = ["shared_stretch"] if shared_stretch or extent > OVERLAP_EXTENT_M else []
    result_lat, result_lon = projection.to_latlon(*representative)
    return TierResult("hit", result_lat, result_lon, clusters=len(groups), notes=notes)


# ---------------------------------------------------------------------------
# Brand matching (independent evidence)
# ---------------------------------------------------------------------------

GENERIC_FIRST_WORDS = {
    "CIRCLE",
    "FLYING",
    "KWIK",
    "ROAD",
    "QUICK",
    "FAST",
    "GAS",
    "PUMP",
    "GOLDEN",
    "DUCK",
    "ROYAL",
    "HOLIDAY",
    "TRAVEL",
    "TRUCK",
    "STOP",
    "FOOD",
    "MART",
    "MINI",
    "COUNTRY",
    "GENERAL",
    "STORE",
    "FUEL",
    "AUTO",
    "SUPER",
    "EXPRESS",
    "SAPP",
    "DANDY",
    "KENT",
}


def _normalize(text: str) -> str:
    return re.sub(r"[^a-z0-9]", "", text.lower())


def brand_keys(name: str) -> list[str]:
    words = [
        w
        for w in re.findall(r"[A-Z0-9]+", name.upper().replace("'", ""))
        if not w.isdigit()
    ]
    keys: list[str] = []
    if len(words) >= 2:
        keys.append((words[0] + words[1]).lower())
    if words and len(words[0]) >= 4 and words[0] not in GENERIC_FIRST_WORDS:
        keys.append(words[0].lower())
    if words and words[0] == "TA":
        keys += ["travelcenters", "ta"]
    return keys


def is_same_brand(keys: list[str], tags: dict) -> bool:
    values = [
        _normalize(tags.get(k, ""))
        for k in ("brand", "name", "operator", "official_name")
    ]
    for key in keys:
        for value in values:
            if value and (value == key or (len(key) >= 4 and key in value)):
                return True
    return False


def nearest_brand_poi(
    keys: list[str], lat: float, lon: float, radius: float, pois: list[dict]
) -> tuple[int, tuple[float, float, float] | None]:
    """Count same-brand fuel stations within `radius` and return the nearest one."""
    found: list[tuple[float, float, float]] = []
    for element in pois:
        position = element.get("center") or element
        poi_lat, poi_lon = position.get("lat"), position.get("lon")
        if poi_lat is None or poi_lon is None:
            continue
        distance = haversine_m(lat, lon, poi_lat, poi_lon)
        if distance <= radius and is_same_brand(keys, element.get("tags", {})):
            found.append((distance, poi_lat, poi_lon))
    found.sort()
    return len(found), (found[0] if found else None)


# ---------------------------------------------------------------------------
# Data fetching
# ---------------------------------------------------------------------------


def city_centroid(client: ApiClient, city: str, state: str) -> dict | None:
    params = {
        "city": city.title(),
        "state": STATE_NAMES.get(state, state),
        "country": "us",
        "format": "jsonv2",
        "addressdetails": "1",
        "limit": "1",
    }
    results = client.get("nominatim", NOMINATIM_SEARCH_URL, params=params)
    query = "structured"
    if not results:
        params = {
            "q": f"{city.title()}, {STATE_NAMES.get(state, state)}",
            "countrycodes": "us",
            "format": "jsonv2",
            "addressdetails": "1",
            "limit": "1",
        }
        results = client.get("nominatim", NOMINATIM_SEARCH_URL, params=params)
        query = "free_text"
    if not results:
        return None
    hit = results[0]
    return {
        "lat": float(hit["lat"]),
        "lon": float(hit["lon"]),
        "query": query,
        "state_ok": hit.get("address", {}).get("ISO3166-2-lvl4") == f"US-{state}",
        "osm_type": f"{hit.get('category')}/{hit.get('type')}",
    }


def reverse_state(client: ApiClient, lat: float, lon: float) -> str:
    params = {
        "lat": f"{lat:.6f}",
        "lon": f"{lon:.6f}",
        "zoom": "5",
        "format": "jsonv2",
        "addressdetails": "1",
    }
    result = client.get("nominatim", NOMINATIM_REVERSE_URL, params=params)
    assert isinstance(result, dict)
    return result.get("address", {}).get("ISO3166-2-lvl4", "")


def _batched_query(clauses: list[str], output: str) -> str:
    body = "\n".join(f"  {clause}" for clause in sorted(set(clauses)))
    return f"[out:json][timeout:600];\n(\n{body}\n){output}"


def fetch_junctions(
    client: ApiClient, jobs: list[tuple[float, float, str]]
) -> tuple[list[dict], dict[int, list[str]]]:
    """Junction nodes with the wanted exit numbers near each centroid, plus the refs of their ways."""
    if not jobs:
        return [], {}
    clauses = [
        f"node(around:{EXIT_SEARCH_RADIUS_M},{lat:.5f},{lon:.5f})"
        f'[highway=motorway_junction][ref~"^{number}[A-Za-z]?$"];'
        for lat, lon, number in jobs
    ]
    query = _batched_query(
        clauses,
        '->.j;\n.j out body;\nway(bn.j)[highway~"^(motorway|trunk)$"];\nout body;',
    )
    elements = client.overpass(query)
    junctions = [e for e in elements if e["type"] == "node"]
    refs_by_node: dict[int, list[str]] = {}
    for way in (e for e in elements if e["type"] == "way"):
        for node_id in way.get("nodes", []):
            refs_by_node.setdefault(node_id, []).append(
                way.get("tags", {}).get("ref", "")
            )
    return junctions, refs_by_node


def fetch_roads(
    client: ApiClient, jobs: list[tuple[float, float, list[str]]]
) -> list[dict]:
    """Ways whose ref contains one of the wanted road numbers, near each centroid, with geometry."""
    if not jobs:
        return []
    clauses = [
        f"way(around:{ROAD_SEARCH_RADIUS_M},{lat:.5f},{lon:.5f})"
        f'[highway][ref~"(^|[^0-9])({"|".join(sorted(numbers))})([^0-9]|$)"];'
        for lat, lon, numbers in jobs
    ]
    elements = client.overpass(_batched_query(clauses, ";\nout geom;"))
    return [e for e in elements if e["type"] == "way" and "geometry" in e]


POI_BATCH_SIZE = 20  # one query for all 100 points made the main instance answer 502


def fetch_fuel_pois(
    client: ApiClient, jobs: list[tuple[float, float, int]]
) -> tuple[list[dict], set[int]]:
    """Fuel stations near each job point. Also returns the indices of jobs whose batch failed.

    A failed batch does not stop the pilot: brand evidence is optional, and a later
    run fills it in from the cache of the batches that did succeed.
    """
    elements: list[dict] = []
    failed: set[int] = set()
    for start in range(0, len(jobs), POI_BATCH_SIZE):
        batch = jobs[start : start + POI_BATCH_SIZE]
        clauses = [
            f"nwr(around:{radius},{lat:.5f},{lon:.5f})[amenity=fuel];"
            for lat, lon, radius in batch
        ]
        try:
            elements += client.overpass(_batched_query(clauses, ";\nout center tags;"))
        except RuntimeError as error:
            log(f"  batch {start // POI_BATCH_SIZE + 1} skipped: {error}")
            failed.update(range(start, start + len(batch)))
    return elements, failed


# ---------------------------------------------------------------------------
# Pilot
# ---------------------------------------------------------------------------


def log(message: str) -> None:
    print(message, file=sys.stderr, flush=True)


def osm_link(lat: float | None, lon: float | None) -> str:
    if lat is None or lon is None:
        return ""
    return f"https://www.openstreetmap.org/?mlat={lat:.6f}&mlon={lon:.6f}#map=16/{lat:.6f}/{lon:.6f}"


def run(args: argparse.Namespace) -> None:
    stations = load_stations(args.csv)
    sample = random.Random(args.seed).sample(stations, args.size)
    client = ApiClient(args.cache_dir)
    parsed = {s.opis_id: parse_address(s.address) for s in sample}

    log(
        f"1/5 city centroids for {len(sample)} stations (Nominatim, 1 request per second)"
    )
    centroids = {s.opis_id: city_centroid(client, s.city, s.state) for s in sample}
    located = [s for s in sample if centroids[s.opis_id] is not None]

    def centre(station: Station) -> tuple[float, float]:
        found = centroids[station.opis_id]
        assert found is not None
        return found["lat"], found["lon"]

    log("2/5 motorway junctions (one batched Overpass query)")
    junctions, refs_by_node = fetch_junctions(
        client,
        [
            (*centre(s), parsed[s.opis_id].exit_number or "")
            for s in located
            if parsed[s.opis_id].address_class == "exit"
            and parsed[s.opis_id].exit_number
        ],
    )

    log("3/5 roads named in intersection addresses (one batched Overpass query)")
    road_ways = fetch_roads(
        client,
        [
            (
                *centre(s),
                [r.number for r in parsed[s.opis_id].side_a + parsed[s.opis_id].side_b],
            )
            for s in located
            if parsed[s.opis_id].side_a and parsed[s.opis_id].side_b
        ],
    )

    rows: list[dict] = []
    for station in sample:
        p = parsed[station.opis_id]
        row: dict = {
            "opis_id": station.opis_id,
            "name": station.name,
            "address": station.address,
            "city": station.city,
            "state": station.state,
            "address_class": p.address_class,
            "exit_number": (p.exit_number or "") + p.exit_suffix,
            "exit_highways": " ".join(r.label for r in p.exit_highways),
            "side_a": " ".join(r.label for r in p.side_a),
            "side_b": " ".join(r.label for r in p.side_b),
        }
        found = centroids[station.opis_id]
        if found is None:
            row.update(centroid_status="not_found", tier="none")
            rows.append(row)
            continue
        lat0, lon0 = found["lat"], found["lon"]
        row.update(
            centroid_status="ok",
            centroid_query=found["query"],
            centroid_state_ok=found["state_ok"],
            centroid_osm_type=found["osm_type"],
            centroid_lat=lat0,
            centroid_lon=lon0,
        )

        exit_result = locate_exit(p, lat0, lon0, junctions, refs_by_node)
        cross_result = locate_intersection(p, lat0, lon0, road_ways)
        row.update(
            exit_status=exit_result.status,
            exit_clusters=exit_result.clusters,
            exit_notes=";".join(exit_result.notes),
            exit_lat=exit_result.lat,
            exit_lon=exit_result.lon,
            intersection_status=cross_result.status,
            intersection_clusters=cross_result.clusters,
            intersection_notes=";".join(cross_result.notes),
            intersection_lat=cross_result.lat,
            intersection_lon=cross_result.lon,
        )

        exit_point, cross_point = exit_result.point(), cross_result.point()
        if exit_point:
            tier, (lat, lon) = "exit", exit_point
        elif cross_point:
            tier, (lat, lon) = "intersection", cross_point
        else:
            tier, (lat, lon) = "city", (lat0, lon0)
        row.update(
            tier=tier,
            lat=lat,
            lon=lon,
            km_from_centroid=round(haversine_m(lat, lon, lat0, lon0) / 1000, 2),
            osm_link=osm_link(lat, lon),
        )
        if exit_point and cross_point:
            row["exit_vs_intersection_m"] = round(
                haversine_m(*exit_point, *cross_point)
            )
        rows.append(row)

    with_point = [r for r in rows if r.get("tier") in ("exit", "intersection", "city")]
    log(
        f"4/5 state of {sum(r['tier'] != 'city' for r in with_point)} located points (Nominatim reverse)"
    )
    for row in with_point:
        if row["tier"] == "city":
            row["state_ok"] = row["centroid_state_ok"]
        else:
            row["state_found"] = reverse_state(client, row["lat"], row["lon"])
            row["state_ok"] = row["state_found"] == f"US-{row['state']}"

    log(
        f"5/5 fuel stations near every point (Overpass, batches of {POI_BATCH_SIZE} points)"
    )
    radius_of = {True: POI_RADIUS_CITY_M, False: POI_RADIUS_LOCATED_M}
    pois, failed = fetch_fuel_pois(
        client,
        [(r["lat"], r["lon"], radius_of[r["tier"] == "city"]) for r in with_point],
    )
    for index, row in enumerate(with_point):
        if index in failed:
            row["brand_evidence"] = "unavailable"
            continue
        row["brand_evidence"] = "fetched"
        keys = brand_keys(row["name"])
        count, nearest = nearest_brand_poi(
            keys, row["lat"], row["lon"], radius_of[row["tier"] == "city"], pois
        )
        row.update(
            brand_keys=" ".join(keys),
            brand_pois=count,
            brand_poi_m=round(nearest[0]) if nearest else None,
            brand_poi_km_from_centroid=round(
                haversine_m(
                    nearest[1], nearest[2], row["centroid_lat"], row["centroid_lon"]
                )
                / 1000,
                2,
            )
            if nearest
            else None,
            brand_confirmed=bool(
                nearest and row["tier"] != "city" and nearest[0] <= BRAND_CONFIRM_M
            ),
        )

    write_rows(args.out, rows)
    summary = summarize(rows)
    summary["sample"] = {
        "seed": args.seed,
        "size": args.size,
        "population": len(stations),
    }
    summary["live_calls"] = client.live_calls
    args.summary.parent.mkdir(parents=True, exist_ok=True)
    args.summary.write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps(summary, indent=2))


def write_rows(path: Path, rows: list[dict]) -> None:
    columns: list[str] = []
    for row in rows:
        columns += [key for key in row if key not in columns]
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=columns)
        writer.writeheader()
        writer.writerows(rows)


# ---------------------------------------------------------------------------
# Summary
# ---------------------------------------------------------------------------


def wilson_interval(successes: int, total: int, z: float = 1.96) -> tuple[float, float]:
    if total == 0:
        return math.nan, math.nan
    p = successes / total
    denominator = 1 + z * z / total
    centre = (p + z * z / (2 * total)) / denominator
    half = (
        z * math.sqrt(p * (1 - p) / total + z * z / (4 * total * total)) / denominator
    )
    return centre - half, centre + half


def _rate(successes: int, total: int) -> dict:
    low, high = wilson_interval(successes, total)
    return {
        "hits": successes,
        "eligible": total,
        "rate": round(successes / total, 3) if total else None,
        "ci95": [round(low, 3), round(high, 3)] if total else None,
    }


def _distribution(values: list[float]) -> dict | None:
    if not values:
        return None
    ordered = sorted(values)
    p90 = statistics.quantiles(ordered, n=10)[8] if len(ordered) >= 2 else ordered[0]
    return {
        "n": len(ordered),
        "median": round(statistics.median(ordered), 2),
        "p90": round(p90, 2),
        "max": round(ordered[-1], 2),
    }


def _count(values: list[str]) -> dict[str, int]:
    result: dict[str, int] = {}
    for value in values:
        result[value] = result.get(value, 0) + 1
    return dict(sorted(result.items(), key=lambda item: -item[1]))


def summarize(rows: list[dict]) -> dict:
    located = [r for r in rows if r.get("tier") in ("exit", "intersection")]
    exit_eligible = [
        r for r in rows if r.get("exit_status") not in (None, "not_eligible")
    ]
    cross_eligible = [
        r for r in rows if r.get("intersection_status") not in (None, "not_eligible")
    ]
    both = [r for r in rows if r.get("exit_vs_intersection_m") is not None]
    return {
        "address_class": _count([r["address_class"] for r in rows]),
        "centroid": _count([r["centroid_status"] for r in rows]),
        "centroid_state_mismatch": sum(
            1 for r in rows if r.get("centroid_state_ok") is False
        ),
        "exit_tier": _rate(
            sum(r["exit_status"] == "hit" for r in exit_eligible), len(exit_eligible)
        ),
        "exit_failures": _count(
            [r["exit_status"] for r in exit_eligible if r["exit_status"] != "hit"]
        ),
        "intersection_tier": _rate(
            sum(r["intersection_status"] == "hit" for r in cross_eligible),
            len(cross_eligible),
        ),
        "intersection_failures": _count(
            [
                r["intersection_status"]
                for r in cross_eligible
                if r["intersection_status"] != "hit"
            ]
        ),
        "final_tier": _count([r.get("tier", "none") for r in rows]),
        "located_km_from_centroid": _distribution(
            [r["km_from_centroid"] for r in located]
        ),
        "located_state_mismatch": sum(1 for r in located if r.get("state_ok") is False),
        "brand_confirmation": {
            tier: {
                "located": sum(r["tier"] == tier for r in located),
                "evidence_unavailable": sum(
                    r["tier"] == tier and r.get("brand_evidence") != "fetched"
                    for r in located
                ),
                "confirmed_within_m": BRAND_CONFIRM_M,
                "confirmed": sum(
                    r["tier"] == tier and bool(r.get("brand_confirmed"))
                    for r in located
                ),
                "same_brand_within_3km": sum(
                    r["tier"] == tier and (r.get("brand_pois") or 0) > 0
                    for r in located
                ),
            }
            for tier in ("exit", "intersection")
        },
        "true_station_km_from_centroid": _distribution(
            [
                r["brand_poi_km_from_centroid"]
                for r in located
                if r.get("brand_confirmed")
            ]
        ),
        "exit_vs_intersection": {
            "both_hit": len(both),
            "agree_within_m": AGREEMENT_M,
            "agree": sum(r["exit_vs_intersection_m"] <= AGREEMENT_M for r in both),
            "median_m": round(
                statistics.median(r["exit_vs_intersection_m"] for r in both)
            )
            if both
            else None,
        },
        "flags": {
            "exit_multiple_clusters": sum(
                1 for r in rows if (r.get("exit_clusters") or 0) > 1
            ),
            "exit_suffix_mismatch": sum(1 for r in rows if r.get("exit_notes")),
            "intersection_multiple_clusters": sum(
                1
                for r in rows
                if r.get("tier") == "intersection"
                and (r.get("intersection_clusters") or 0) > 1
            ),
            "intersection_shared_stretch": sum(
                1
                for r in rows
                if "shared_stretch" in (r.get("intersection_notes") or "")
            ),
        },
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument(
        "--csv", type=Path, default=Path("data/fuel-prices-for-be-assessment.csv")
    )
    parser.add_argument("--size", type=int, default=100)
    parser.add_argument("--seed", type=int, default=20261210)
    parser.add_argument("--cache-dir", type=Path, default=Path("data/raw/pilot"))
    parser.add_argument(
        "--out", type=Path, default=Path("data/pilot/geolocation_pilot.csv")
    )
    parser.add_argument(
        "--summary",
        type=Path,
        default=Path("data/pilot/geolocation_pilot_summary.json"),
    )
    run(parser.parse_args())


if __name__ == "__main__":
    main()
