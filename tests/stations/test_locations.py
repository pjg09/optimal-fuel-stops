"""Reading data/station_locations.csv (ADR 0023)."""

import io

import pytest

from stations.geolocation.decisions import Precision
from stations.locations import Location, LocationsError, parse_locations, read_locations

HEADER = "opis_id,latitude,longitude,location_precision"


def locations(*rows: str) -> io.StringIO:
    return io.StringIO("\n".join((HEADER, *rows)) + "\n")


def test_rows_become_locations_by_opis_id():
    assert parse_locations(locations("7,36.0,-96.99,exit", "9,35.5,-97.5,city")) == {
        7: Location(36.0, -96.99, Precision.EXIT),
        9: Location(35.5, -97.5, Precision.CITY),
    }


@pytest.mark.parametrize(
    ("row", "message"),
    [
        ("x,36.0,-96.99,exit", "line 2: invalid literal for int"),
        ("7,north,-96.99,exit", "line 2: could not convert string to float"),
        ("7,36.0,-96.99,gps", "line 2: 'gps' is not a valid Precision"),
        (
            "7,36.0",
            r"line 2: float\(\) argument must be a string or a real number, not 'NoneType'",
        ),
        ("7,nan,-96.99,exit", "line 2: coordinates must be finite numbers"),
    ],
)
def test_bad_rows_are_rejected_with_their_line(row, message):
    with pytest.raises(LocationsError, match=message):
        parse_locations(locations(row))


def test_an_opis_id_twice_is_rejected():
    with pytest.raises(LocationsError, match="line 3: OPIS ID 7 appears twice"):
        parse_locations(locations("7,36.0,-96.99,exit", "7,36.1,-96.99,city"))


def test_the_header_must_match():
    with pytest.raises(
        LocationsError, match="the header must be opis_id,latitude,longitude"
    ):
        parse_locations(io.StringIO("id,lat,lon,precision\n"))


def test_read_locations_reads_a_file(tmp_path):
    path = tmp_path / "locations.csv"
    path.write_text(locations("7,36.0,-96.99,exit").getvalue())

    assert list(read_locations(path)) == [7]
