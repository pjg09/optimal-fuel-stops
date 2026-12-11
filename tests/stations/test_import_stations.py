"""The import_stations command: it replaces the table, all or nothing (ADR 0022, ADR 0023)."""

import io
from decimal import Decimal

import pytest
from django.core.management import CommandError, call_command
from django.db import DataError, IntegrityError

from stations.models import Station

HEADER = "OPIS Truckstop ID,Truckstop Name,Address,City,State,Rack ID,Retail Price"
LOCATIONS_HEADER = "opis_id,latitude,longitude,location_precision"

pytestmark = pytest.mark.django_db


@pytest.fixture
def files(tmp_path):
    """Writes a price list and a locations file, and returns the options that point to them."""

    def write(price_rows: list[str], location_rows: list[str]) -> dict:
        price_list, locations = tmp_path / "prices.csv", tmp_path / "locations.csv"
        price_list.write_text("\n".join([HEADER, *price_rows]) + "\n", encoding="utf-8")
        locations.write_text("\n".join([LOCATIONS_HEADER, *location_rows]) + "\n")
        return {"price_list": price_list, "locations": locations}

    return write


def import_stations(**options) -> str:
    out = io.StringIO()
    call_command("import_stations", stdout=out, **options)
    return out.getvalue()


def table() -> list[tuple]:
    columns = (
        "opis_id",
        "name",
        "price",
        "latitude",
        "longitude",
        "location_precision",
    )
    return list(Station.objects.order_by("opis_id").values_list(*columns))


def test_it_loads_the_normalized_stations_with_their_locations(files):
    options = files(
        [
            "1,PILOT,I-40,Amarillo,TX,1,3.1",
            "1,PILOT,I-40,Amarillo,TX,1,3.00733333",
            "2,ESSO,HWY-1,Calgary,AB,1,1.5",
        ],
        ["1,35.2,-101.8,exit"],
    )

    output = import_stations(**options)

    assert table() == [(1, "PILOT", Decimal("3.00733333"), 35.2, -101.8, "exit")]
    assert (
        output
        == "Imported 1 stations from prices.csv (0 without a location left out).\n"
    )


def test_a_station_without_a_location_is_left_out(files):
    options = files(
        ["1,A,I-40,Amarillo,TX,1,3.1", "2,B,US-281,Atlantis,TX,1,3.2"],
        ["1,35.2,-101.8,city"],
    )

    output = import_stations(**options)

    assert [row[0] for row in table()] == [1]
    assert output.endswith("(1 without a location left out).\n")


def test_running_it_again_replaces_the_table(files):
    import_stations(
        **files(
            ["1,A,I-40,X,TX,1,3.1", "2,B,I-40,X,TX,1,3.2"],
            ["1,35,-101,exit", "2,35,-101,exit"],
        )
    )

    import_stations(
        **files(
            ["2,B,I-40,X,TX,1,3.0", "3,C,I-40,Y,TX,1,3.3"],
            ["2,35,-101,city", "3,36,-102,city"],
        )
    )

    assert table() == [
        (2, "B", Decimal("3.0"), 35.0, -101.0, "city"),
        (3, "C", Decimal("3.3"), 36.0, -102.0, "city"),
    ]


def test_an_invalid_price_list_leaves_the_table_untouched(files):
    import_stations(**files(["1,A,I-40,Amarillo,TX,1,3.1"], ["1,35,-101,exit"]))

    with pytest.raises(
        CommandError, match=r"prices\.csv: line 2: price 'abc' is not a number$"
    ):
        import_stations(**files(["2,B,I-40,X,TX,1,abc"], []))

    assert [row[0] for row in table()] == [1]


def test_an_invalid_locations_file_leaves_the_table_untouched(files):
    import_stations(**files(["1,A,I-40,Amarillo,TX,1,3.1"], ["1,35,-101,exit"]))

    with pytest.raises(
        CommandError, match=r"locations\.csv: line 2: 'gps' is not a valid"
    ):
        import_stations(**files(["1,A,I-40,Amarillo,TX,1,3.1"], ["1,35,-101,gps"]))

    assert [row[0] for row in table()] == [1]


def test_locations_of_stations_missing_from_the_price_list_stop_the_import(files):
    options = files(
        ["1,A,I-40,Amarillo,TX,1,3.1"],
        ["1,35,-101,exit", "7,35,-101,exit", "5,35,-101,city"],
    )

    with pytest.raises(
        CommandError,
        match="locations.csv has OPIS IDs that are not in the price list: 5, 7$",
    ):
        import_stations(**options)


def test_a_database_error_rolls_back_the_whole_replacement(files):
    import_stations(**files(["1,A,I-40,Amarillo,TX,1,3.1"], ["1,35,-101,exit"]))
    too_long_name = "N" * 101  # the column holds 100 characters

    with pytest.raises(DataError):
        import_stations(
            **files([f"2,{too_long_name},I-40,X,TX,1,3.2"], ["2,35,-101,exit"])
        )

    assert [row[0] for row in table()] == [1]


def test_missing_files_are_reported(files, tmp_path):
    options = files(["1,A,I-40,Amarillo,TX,1,3.1"], [])

    with pytest.raises(CommandError, match="No such file or directory"):
        import_stations(**options | {"price_list": tmp_path / "missing.csv"})
    with pytest.raises(CommandError, match="No such file or directory"):
        import_stations(**options | {"locations": tmp_path / "missing.csv"})


def station(**values) -> Station:
    fields = {
        "opis_id": 1,
        "name": "A",
        "address": "I-40",
        "city": "Amarillo",
        "state": "TX",
    }
    fields |= {"price": Decimal("3.1"), "latitude": 35.2, "longitude": -101.8}
    return Station(**fields | {"location_precision": "exit"} | values)


@pytest.mark.parametrize(
    ("values", "constraint"),
    [
        ({"price": Decimal(0)}, "station_price_positive"),
        ({"latitude": -101.8, "longitude": 35.2}, "station_in_contiguous_us"),
        ({"location_precision": "gps"}, "station_location_precision_known"),
    ],
)
def test_the_database_rejects_impossible_stations(values, constraint):
    with pytest.raises(IntegrityError, match=constraint):
        station(**values).save()


def test_a_station_reads_as_its_name_and_place():
    assert str(station(name="PILOT #1")) == "PILOT #1 (Amarillo, TX)"


def test_by_default_it_imports_the_committed_price_list_and_locations():
    output = import_stations()

    # 6,626 stations, of which 22 have no city point yet (data/geolocation/summary.json).
    assert Station.objects.count() == 6604
    assert output == (
        "Imported 6604 stations from fuel-prices-for-be-assessment.csv"
        " (22 without a location left out).\n"
    )
