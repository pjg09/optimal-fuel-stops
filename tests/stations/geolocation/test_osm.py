"""Reading the OSM layers exported by scripts/osm-extract.sh."""

import json

import pytest

from stations.geolocation.evidence import FuelStation
from stations.geolocation.osm import (
    read_features,
    read_fuel_stations,
    read_junctions,
    read_places,
    read_road_ways,
    read_states,
)
from stations.geolocation.places import Place
from stations.geolocation.tiers import Junction, RoadWay


def line(
    geometry_type: str, coordinates, osm_type: str = "node", osm_id: int = 1, **tags
) -> str:
    properties = {"@type": osm_type, "@id": osm_id, **tags}
    geometry = {"type": geometry_type, "coordinates": coordinates}
    return json.dumps(
        {"type": "Feature", "geometry": geometry, "properties": properties}
    )


def test_features_may_start_with_a_record_separator_and_blank_lines_are_skipped():
    lines = ["\x1e" + line("Point", [-97.0, 36.0]) + "\n", "\n"]

    assert [feature["geometry"]["coordinates"] for feature in read_features(lines)] == [
        [-97.0, 36.0]
    ]


def test_junctions_get_the_refs_of_the_ways_through_them():
    junctions = [
        line("Point", [-97.0, 36.0], osm_id=7, highway="motorway_junction", ref="283"),
        line("Point", [-96.0, 35.0], osm_id=8, highway="motorway_junction", ref="12"),
        line(
            "Point", [-95.0, 35.0], osm_id=9, highway="motorway_junction"
        ),  # no number
    ]
    motorways = [
        line(
            "LineString",
            [[-97.1, 36.0], [-97.0, 36.0]],
            "way",
            70,
            highway="motorway",
            ref="I 44",
        ),
        line(
            "LineString",
            [[-97.0, 36.0], [-96.9, 36.0]],
            "way",
            71,
            highway="motorway",
            ref="I 44;US 69",
        ),
        line(
            "LineString",
            [[-97.0, 36.0], [-97.0, 36.1]],
            "way",
            72,
            highway="motorway_link",
        ),
    ]

    assert read_junctions(junctions, motorways) == [
        Junction(7, 36.0, -97.0, "283", ("I 44", "I 44;US 69")),
        Junction(8, 35.0, -96.0, "12", ()),
    ]


def test_road_ways_are_kept_when_wanted():
    lines = [
        line(
            "LineString",
            [[-97.0, 36.0], [-96.9, 36.0]],
            "way",
            1,
            highway="primary",
            ref="US 411",
        ),
        line(
            "LineString",
            [[-97.0, 36.0], [-96.9, 36.0]],
            "way",
            2,
            highway="primary",
            ref="US 412",
        ),
        line("LineString", [[-97.0, 36.0], [-96.9, 36.0]], "way", 3, highway="primary"),
    ]

    ways = read_road_ways(lines, lambda ref, points: ref == "US 411")

    assert ways == [RoadWay(1, "US 411", ((36.0, -97.0), (36.0, -96.9)))]


def square(x0: float, y0: float) -> list[list[float]]:
    return [[x0, y0], [x0 + 1, y0], [x0 + 1, y0 + 1], [x0, y0 + 1], [x0, y0]]


def test_states_are_keyed_by_postal_code():
    lines = [
        line(
            "Polygon",
            [square(-100, 30)],
            "relation",
            1,
            boundary="administrative",
            **{"ISO3166-2": "US-TX"},
        ),
        line(
            "Polygon",
            [square(-110, 50)],
            "relation",
            2,
            boundary="administrative",
            **{"ISO3166-2": "CA-AB"},
        ),
        line(
            "Polygon",
            [square(-90, 30)],
            "relation",
            3,
            boundary="historic",
            **{"ISO3166-2": "US-XX"},
        ),
    ]

    states = read_states(lines)

    assert list(states) == ["TX"]
    assert states["TX"].contains(30.5, -99.5)


def test_places_keep_named_nodes_of_known_kinds_with_their_rank():
    lines = [
        line("Point", [-78.2, 40.0], place="hamlet", name="Breezewood"),
        line("Point", [-97.0, 36.0], place="town"),  # no name
        line("Point", [-97.0, 36.0], place="island", name="Some Island"),
    ]

    assert read_places(lines) == [("Breezewood", Place(40.0, -78.2, 4))]


def test_fuel_stations_from_nodes_and_areas():
    lines = [
        line(
            "Point",
            [-97.0, 36.0],
            "node",
            1,
            amenity="fuel",
            brand="Pilot",
            name="Pilot #31",
        ),
        line("Polygon", [square(-100, 30)], "way", 2, amenity="fuel"),
        line(
            "MultiPolygon",
            [[square(-90, 40)]],
            "relation",
            3,
            amenity="fuel",
            operator="Love's",
        ),
        line("Point", [-97.0, 36.0], "node", 4, entrance="yes"),
    ]

    stations = read_fuel_stations(lines)

    assert stations == [
        FuelStation("node", 1, 36.0, -97.0, ("pilot", "pilot31")),
        FuelStation("way", 2, 30.5, -99.5, ()),
        FuelStation("relation", 3, 40.5, -89.5, ("loves",)),
    ]
    assert stations[1].lat == pytest.approx(30.5)
