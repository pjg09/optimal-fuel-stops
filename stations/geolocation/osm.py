"""Read the OpenStreetMap layers that scripts/osm-extract.sh exports (ADR 0023).

Each layer is a GeoJSON text sequence: one feature per line, with the OSM tags as properties,
plus "@type" and "@id". Coordinates are (lon, lat), as GeoJSON requires. Everything returned
here uses (lat, lon), like the rest of the geolocation code.
"""

from __future__ import annotations

import json
from collections import defaultdict
from collections.abc import Callable, Iterable, Iterator

from stations.geolocation.evidence import FuelStation, compact
from stations.geolocation.geometry import Region
from stations.geolocation.places import OSM_PLACE_RANKS, Place
from stations.geolocation.tiers import Junction, RoadWay

FUEL_LABEL_TAGS = ("brand", "name", "operator", "official_name")


def read_features(lines: Iterable[str]) -> Iterator[dict]:
    for line in lines:
        # osmium can start each record with an ASCII record separator (RFC 8142).
        line = line.strip().lstrip("\x1e")
        if line:
            yield json.loads(line)


def read_junctions(
    junction_lines: Iterable[str], motorway_lines: Iterable[str]
) -> list[Junction]:
    """Motorway junctions with an exit number, and the refs of the ways that pass through them.

    A junction node is a vertex of its motorway, so its coordinates appear exactly in the way's
    geometry: both come from the same OSM node.
    """
    found: dict[tuple[float, float], tuple[int, str]] = {}
    for feature in read_features(junction_lines):
        tags = feature["properties"]
        if tags.get("highway") == "motorway_junction" and tags.get("ref"):
            lon, lat = feature["geometry"]["coordinates"]
            found[lat, lon] = (feature["properties"]["@id"], tags["ref"])

    highway_refs: dict[tuple[float, float], set[str]] = defaultdict(set)
    for feature in read_features(motorway_lines):
        ref = feature["properties"].get("ref")
        if not ref:
            continue
        for lon, lat in feature["geometry"]["coordinates"]:
            if (lat, lon) in found:
                highway_refs[lat, lon].add(ref)

    return [
        Junction(osm_id, lat, lon, ref, tuple(sorted(highway_refs[lat, lon])))
        for (lat, lon), (osm_id, ref) in found.items()
    ]


def read_road_ways(
    lines: Iterable[str], wanted: Callable[[str, list[tuple[float, float]]], bool]
) -> list[RoadWay]:
    """The highway ways for which `wanted(ref, points)` is true."""
    ways = []
    for feature in read_features(lines):
        ref = feature["properties"].get("ref")
        if not ref:
            continue
        points = [(lat, lon) for lon, lat in feature["geometry"]["coordinates"]]
        if wanted(ref, points):
            ways.append(RoadWay(feature["properties"]["@id"], ref, tuple(points)))
    return ways


def read_states(lines: Iterable[str]) -> dict[str, Region]:
    """US state boundaries by postal code ("TX"), from their ISO 3166-2 tag ("US-TX")."""
    states = {}
    for feature in read_features(lines):
        tags = feature["properties"]
        code = tags.get("ISO3166-2", "")
        if tags.get("boundary") == "administrative" and code.startswith("US-"):
            states[code.removeprefix("US-")] = Region.from_geojson(feature["geometry"])
    return states


def read_places(lines: Iterable[str]) -> list[tuple[str, Place]]:
    """Named OSM place nodes of the kinds in OSM_PLACE_RANKS."""
    places = []
    for feature in read_features(lines):
        tags = feature["properties"]
        rank = OSM_PLACE_RANKS.get(tags.get("place", ""))
        if rank is not None and tags.get("name"):
            lon, lat = feature["geometry"]["coordinates"]
            places.append((tags["name"], Place(lat, lon, rank)))
    return places


def read_fuel_stations(lines: Iterable[str]) -> list[FuelStation]:
    """OSM fuel stations. An area is placed at the mean of its outer ring's vertices."""
    stations = []
    for feature in read_features(lines):
        tags = feature["properties"]
        if tags.get("amenity") != "fuel":
            continue  # a tagged node that belongs to a fuel station area, such as an entrance
        geometry = feature["geometry"]
        if geometry["type"] == "Point":
            lon, lat = geometry["coordinates"]
        else:
            outer = (
                geometry["coordinates"][0]
                if geometry["type"] == "Polygon"
                else geometry["coordinates"][0][0]
            )
            vertices = outer[:-1]  # the last vertex of a ring repeats the first
            lon = sum(vertex[0] for vertex in vertices) / len(vertices)
            lat = sum(vertex[1] for vertex in vertices) / len(vertices)
        labels = tuple(compact(tags[tag]) for tag in FUEL_LABEL_TAGS if tags.get(tag))
        stations.append(FuelStation(tags["@type"], tags["@id"], lat, lon, labels))
    return stations
