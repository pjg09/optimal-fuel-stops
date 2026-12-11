"""Parse the free-text addresses of the price list (ADR 0004).

In the grammar of these addresses, "&" joins two roads that cross, "/" joins two names of the
same road, and "EXIT n" gives the exit number: "I-44, EXIT 283 & US-69" is exit 283 of I-44,
where it crosses US-69.

Ported from the geolocation pilot (scripts/geolocation_pilot.py), with one change: a dash
followed by spaces ("I- 90") is accepted between a road prefix and its number.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from enum import StrEnum


class AddressClass(StrEnum):
    EXIT = "exit"  # a highway and an exit number
    INTERSECTION = "intersection"  # roads joined by "&", no exit
    SINGLE_ROAD = "single_road"  # one road, or several names of one road
    MILE_MARKER = "mile_marker"
    OTHER = "other"  # no road the parser understands


class RoadKind(StrEnum):
    INTERSTATE = "I"
    US = "US"
    STATE = "STATE"
    ANY = "ANY"  # "HWY 20": any road numbered 20 except an Interstate
    COUNTY = "COUNTY"
    FARM_TO_MARKET = "FM"  # Texas
    LOOP = "LOOP"  # Texas


# Prefixes written in the price list and the kind of road they name.
ROAD_PREFIXES = {
    "I": RoadKind.INTERSTATE,
    "US": RoadKind.US,
    "US HWY": RoadKind.US,
    "SR": RoadKind.STATE,
    "ST": RoadKind.STATE,
    "SH": RoadKind.STATE,
    "STATE HWY": RoadKind.STATE,
    "STATE ROUTE": RoadKind.STATE,
    "RT": RoadKind.STATE,
    "RTE": RoadKind.STATE,
    "ROUTE": RoadKind.STATE,
    "HWY": RoadKind.ANY,
    "CR": RoadKind.COUNTY,
    "FM": RoadKind.FARM_TO_MARKET,
    "LOOP": RoadKind.LOOP,
}

# Longest prefixes first, so that "US HWY 9" is read as US 9 and not as "US" plus noise. A prefix
# must not follow a letter ("BUS 71" is not US 71), and the number must not run into more letters
# or digits ("I-77EXIT" is rejected rather than guessed).
ROAD_RE = re.compile(
    r"(?<![A-Z])("
    + "|".join(
        re.escape(prefix) for prefix in sorted(ROAD_PREFIXES, key=len, reverse=True)
    )
    + r")\s*-?\s*(\d+)([A-Z]?)(?![A-Z0-9])"
)
EXIT_RE = re.compile(r"\bEXIT\s*#?\s*(\d+)\s*-?\s*([A-Z]?)(?![A-Z0-9])")
MILE_MARKER_RE = re.compile(r"\b(MM|MP|MILE\s*MARKER|MILE\s*POST|MILE)\b")


@dataclass(frozen=True)
class Road:
    kind: RoadKind
    number: str
    suffix: str  # "A" in "US-23A", usually empty
    label: str  # as written in the address

    def matches_osm_ref(self, ref: str) -> bool:
        """Whether an OSM `ref` tag ("I 44", "US 69;OK 66") names this road."""
        for prefix, number, suffix in osm_ref_tokens(ref):
            if (number, suffix) != (self.number, self.suffix):
                continue
            if self.kind in _SAME_PREFIX and prefix == _SAME_PREFIX[self.kind]:
                return True
            if self.kind == RoadKind.STATE and prefix not in NON_STATE_PREFIXES:
                return True
            if self.kind == RoadKind.ANY and prefix != "I":
                return True
            if self.kind == RoadKind.COUNTY and prefix in COUNTY_PREFIXES:
                return True
        return False


@dataclass(frozen=True)
class ParsedAddress:
    address_class: AddressClass
    exit_number: str | None  # "283" in "EXIT 283"
    exit_suffix: str  # "A" in "EXIT 39A", usually empty
    exit_highways: tuple[Road, ...]  # roads written before "EXIT"
    side_a: tuple[Road, ...]  # roads before the first "&"
    side_b: tuple[Road, ...]  # roads after the first "&"


def parse_address(address: str) -> ParsedAddress:
    text = " ".join(address.upper().split())
    exit_match = EXIT_RE.search(text)
    all_roads = _roads_in(text)

    if "&" in text:
        before, after = text.split("&", 1)
        side_a, side_b = _roads_in(before), _roads_in(after)
    else:
        side_a, side_b = all_roads, ()

    # "I-20 & SR-137, EXIT 138" names the highway before the exit. "EXIT 5, I-10" does not: the
    # exit then belongs to every road in the address.
    exit_highways = _roads_in(text[: exit_match.start()]) if exit_match else ()
    if exit_match and not exit_highways:
        exit_highways = all_roads

    if exit_match and exit_highways:
        address_class = AddressClass.EXIT
    elif side_a and side_b:
        address_class = AddressClass.INTERSECTION
    elif all_roads and MILE_MARKER_RE.search(text):
        address_class = AddressClass.MILE_MARKER
    elif all_roads:
        address_class = AddressClass.SINGLE_ROAD
    else:
        address_class = AddressClass.OTHER

    return ParsedAddress(
        address_class=address_class,
        exit_number=exit_match.group(1) if exit_match else None,
        exit_suffix=exit_match.group(2) if exit_match else "",
        exit_highways=exit_highways,
        side_a=side_a,
        side_b=side_b,
    )


def _roads_in(text: str) -> tuple[Road, ...]:
    """The roads named in `text`, in order, each one once."""
    roads: dict[tuple[RoadKind, str, str], Road] = {}
    for match in ROAD_RE.finditer(text):
        road = Road(
            ROAD_PREFIXES[match.group(1)],
            match.group(2),
            match.group(3),
            match.group(0),
        )
        roads.setdefault((road.kind, road.number, road.suffix), road)
    return tuple(roads.values())


# OSM "ref" values look like "I 44", "US 69;OK 66", "GA 20" or "FM 1960": a prefix, a number
# and an optional letter. A token with extra words ("US 69 Business") is an alternate route and
# never matches.
OSM_REF_TOKEN_RE = re.compile(r"^([A-Za-z][A-Za-z .]*?)[ -]*(\d+)\s*([A-Za-z]?)$")
_SAME_PREFIX = {
    RoadKind.INTERSTATE: "I",
    RoadKind.US: "US",
    RoadKind.FARM_TO_MARKET: "FM",
    RoadKind.LOOP: "LOOP",
}
COUNTY_PREFIXES = frozenset({"CR", "CO", "COUNTY ROAD"})
# Prefixes that never name a state route. Any other prefix ("GA", "SR", "M") does.
NON_STATE_PREFIXES = COUNTY_PREFIXES | {
    "I",
    "US",
    "FM",
    "RM",
    "LOOP",
    "SPUR",
    "BUS",
    "PR",
}


def osm_ref_tokens(ref: str) -> list[tuple[str, str, str]]:
    """Split an OSM `ref` into (prefix, number, suffix) tokens, skipping unreadable ones."""
    tokens = []
    for part in ref.split(";"):
        match = OSM_REF_TOKEN_RE.match(part.strip())
        if match:
            prefix = match.group(1).upper().replace(".", "").strip()
            tokens.append((prefix, match.group(2), match.group(3).upper()))
    return tokens
