"""The import_stations command: it replaces the table, all or nothing (ADR 0022)."""

import io
from decimal import Decimal

import pytest
from django.core.management import CommandError, call_command
from django.db import DataError, IntegrityError

from stations.models import Station

HEADER = "OPIS Truckstop ID,Truckstop Name,Address,City,State,Rack ID,Retail Price"

pytestmark = pytest.mark.django_db


@pytest.fixture
def write_price_list(tmp_path):
    def write(*rows: str):
        path = tmp_path / "prices.csv"
        path.write_text("\n".join((HEADER, *rows)) + "\n", encoding="utf-8")
        return path

    return write


def import_stations(**options) -> str:
    out = io.StringIO()
    call_command("import_stations", stdout=out, **options)
    return out.getvalue()


def table() -> list[tuple[int, str, Decimal]]:
    return list(
        Station.objects.order_by("opis_id").values_list("opis_id", "name", "price")
    )


def test_it_loads_the_normalized_stations(write_price_list):
    path = write_price_list(
        "1,PILOT,I-40,Amarillo,TX,1,3.1",
        "1,PILOT,I-40,Amarillo,TX,1,3.00733333",
        "2,ESSO,HWY-1,Calgary,AB,1,1.5",
    )

    output = import_stations(price_list=path)

    assert table() == [(1, "PILOT", Decimal("3.00733333"))]
    assert output == "Imported 1 stations from prices.csv.\n"


def test_running_it_again_replaces_the_table(write_price_list):
    import_stations(
        price_list=write_price_list("1,A,I-40,Amarillo,TX,1,3.1", "2,B,I-40,X,TX,1,3.2")
    )

    import_stations(
        price_list=write_price_list("2,B,I-40,X,TX,1,3.0", "3,C,I-40,Y,TX,1,3.3")
    )

    assert table() == [(2, "B", Decimal("3.0")), (3, "C", Decimal("3.3"))]


def test_an_invalid_price_list_leaves_the_table_untouched(write_price_list):
    import_stations(price_list=write_price_list("1,A,I-40,Amarillo,TX,1,3.1"))

    with pytest.raises(
        CommandError, match=r"prices\.csv: line 2: price 'abc' is not a number$"
    ):
        import_stations(price_list=write_price_list("2,B,I-40,X,TX,1,abc"))

    assert table() == [(1, "A", Decimal("3.1"))]


def test_a_database_error_rolls_back_the_whole_replacement(write_price_list):
    import_stations(price_list=write_price_list("1,A,I-40,Amarillo,TX,1,3.1"))
    too_long_name = "N" * 101  # the column holds 100 characters

    with pytest.raises(DataError):
        import_stations(
            price_list=write_price_list(f"2,{too_long_name},I-40,X,TX,1,3.2")
        )

    assert table() == [(1, "A", Decimal("3.1"))]


def test_a_missing_file_is_reported(tmp_path):
    with pytest.raises(CommandError, match="No such file or directory"):
        import_stations(price_list=tmp_path / "missing.csv")


def test_by_default_it_imports_the_committed_price_list():
    output = import_stations()

    assert Station.objects.count() == 6626
    assert output == "Imported 6626 stations from fuel-prices-for-be-assessment.csv.\n"


def test_the_database_rejects_a_price_that_is_not_positive():
    with pytest.raises(IntegrityError, match="station_price_positive"):
        Station.objects.create(
            opis_id=1,
            name="A",
            address="I-40",
            city="Amarillo",
            state="TX",
            price=Decimal(0),
        )


def test_a_station_reads_as_its_name_and_place():
    station = Station(
        opis_id=1, name="PILOT #1", address="I-40", city="Amarillo", state="TX"
    )

    assert str(station) == "PILOT #1 (Amarillo, TX)"
