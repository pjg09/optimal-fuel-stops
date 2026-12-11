"""The locate_stations command on a tiny world written to disk (ADR 0023)."""

import csv
import io
import json
import zipfile

import pytest
from django.core.management import CommandError, call_command

HEADER = "OPIS Truckstop ID,Truckstop Name,Address,City,State,Rack ID,Retail Price"
GAZETTEER_HEADER = (
    "USPS|GEOID|GEOIDFQ|ANSICODE|NAME|LSAD|FUNCSTAT|ALAND|AWATER|ALAND_SQMI|AWATER_SQMI|"
    "INTPTLAT|INTPTLONG"
)
SUBDIVISIONS_HEADER = (
    "USPS|GEOID|GEOIDFQ|ANSICODE|NAME|FUNCSTAT|ALAND|AWATER|ALAND_SQMI|AWATER_SQMI|"
    "INTPTLAT|INTPTLONG"
)
OKLAHOMA = [[-98.0, 35.0], [-96.0, 35.0], [-96.0, 37.0], [-98.0, 37.0], [-98.0, 35.0]]


def feature(geometry_type, coordinates, osm_type="node", osm_id=1, **tags) -> str:
    return json.dumps(
        {
            "type": "Feature",
            "geometry": {"type": geometry_type, "coordinates": coordinates},
            "properties": {"@type": osm_type, "@id": osm_id, **tags},
        }
    )


LAYERS = {
    "states": [
        feature(
            "Polygon",
            [OKLAHOMA],
            "relation",
            1,
            boundary="administrative",
            **{"ISO3166-2": "US-OK"},
        )
    ],
    "places": [feature("Point", [-97.5, 36.5], place="hamlet", name="Shady Point")],
    "junctions": [
        feature(
            "Point", [-96.99, 36.0], "node", 10, highway="motorway_junction", ref="283"
        )
    ],
    "motorways": [
        feature(
            "LineString",
            [[-97.1, 36.0], [-96.99, 36.0], [-96.9, 36.0]],
            "way",
            20,
            highway="motorway",
            ref="I 44",
        )
    ],
    "roads": [
        feature(
            "LineString",
            [[-97.1, 36.0], [-96.9, 36.0]],
            "way",
            20,
            highway="motorway",
            ref="I 44",
        ),
        feature(
            "LineString",
            [[-96.99, 35.9], [-96.99, 36.1]],
            "way",
            21,
            highway="primary",
            ref="US 69",
        ),
    ],
    "fuel": [
        feature("Point", [-96.99, 36.001], "node", 30, amenity="fuel", brand="Pilot")
    ],
}


@pytest.fixture
def world(tmp_path):
    data, osm = tmp_path / "data", tmp_path / "osm"
    (data / "gazetteer").mkdir(parents=True)
    (data / "geolocation").mkdir()
    osm.mkdir()
    (data / "fuel-prices-for-be-assessment.csv").write_text(
        HEADER
        + "\n"
        + '1,PILOT TRAVEL CENTER #1,"I-44, EXIT 283 & US-69",Big Cabin,OK,1,3.1\n'
        + "2,LOVES #2,US-281,Shady Point,OK,1,3.2\n"
        + "3,QUICK FUEL,US-281,Atlantis,OK,1,3.3\n"
        + "4,KEYES FUEL,US-56,Keyes,OK,1,3.4\n"
    )
    with zipfile.ZipFile(
        data / "gazetteer" / "2026_Gaz_place_national.zip", "w"
    ) as archive:
        archive.writestr(
            "2026_Gaz_place_national.txt",
            GAZETTEER_HEADER + "\nOK|1|x|x|Big Cabin town|43|A|1|0|1|0|36.0|-97.0\n",
        )
    with zipfile.ZipFile(
        data / "gazetteer" / "2026_Gaz_cousubs_national.zip", "w"
    ) as archive:
        archive.writestr(
            "2026_Gaz_cousubs_national.txt",
            SUBDIVISIONS_HEADER + "\nOK|1|x|x|Keyes township|A|1|0|1|0|35.2|-97.2\n",
        )
    (data / "geolocation" / "overrides.csv").write_text(
        "opis_id,latitude,longitude,location_precision,reason\n"
    )
    (data / "geolocation" / "audit.csv").write_text(
        "opis_id,verdict,note\n1,correct,seen\n"
    )
    for name, lines in LAYERS.items():
        (osm / f"us-test.{name}.geojsonseq").write_text("\n".join(lines) + "\n")
    return data, osm


def run(data, osm) -> str:
    out = io.StringIO()
    call_command(
        "locate_stations", snapshot="us-test", data_dir=data, osm_dir=osm, stdout=out
    )
    return out.getvalue()


def read_csv(path) -> list[dict[str, str]]:
    with path.open(newline="") as handle:
        return list(csv.DictReader(handle))


def test_it_writes_the_locations_and_the_review_files(world):
    data, osm = world

    output = run(data, osm)

    assert read_csv(data / "station_locations.csv") == [
        {
            "opis_id": "1",
            "latitude": "36.0",
            "longitude": "-96.99",
            "location_precision": "exit",
        },
        {
            "opis_id": "2",
            "latitude": "36.5",
            "longitude": "-97.5",
            "location_precision": "city",
        },
        {
            "opis_id": "4",
            "latitude": "35.2",
            "longitude": "-97.2",
            "location_precision": "city",
        },
    ]
    assert [
        row["opis_id"] for row in read_csv(data / "geolocation" / "stations.csv")
    ] == ["1", "2", "3", "4"]
    assert [row["flags"] for row in read_csv(data / "geolocation" / "review.csv")] == [
        "city_not_found"
    ]
    assert [
        row["opis_id"] for row in read_csv(data / "geolocation" / "audit_sample.csv")
    ] == ["1"]
    summary = json.loads((data / "geolocation" / "summary.json").read_text())
    assert summary["osm_snapshot"] == "us-test"
    assert summary["location_precision"] == {"city": 2, "exit": 1, "none": 1}
    assert summary["audit"]["exit"]["correct"] == 1
    assert "1 stations flagged for review." in output


def test_it_asks_for_the_osm_extract_when_a_layer_is_missing(world):
    data, osm = world
    (osm / "us-test.fuel.geojsonseq").unlink()

    with pytest.raises(
        CommandError, match="Run make osm-extract first. Missing: .*fuel"
    ):
        run(data, osm)


def test_it_stops_when_a_state_has_no_boundary(world):
    data, osm = world
    (osm / "us-test.states.geojsonseq").write_text("")

    with pytest.raises(CommandError, match="No boundary in the OSM extract for: OK"):
        run(data, osm)


def test_a_bad_review_file_stops_it(world):
    data, osm = world
    (data / "geolocation" / "overrides.csv").write_text(
        "opis_id,latitude,longitude,location_precision,reason\n9,,,exit,typo\n"
    )

    with pytest.raises(CommandError, match="unknown OPIS ID 9"):
        run(data, osm)
