"""The station arrays the corridor filter reads (ADR 0010, ADR 0027)."""

from decimal import Decimal

import pytest

from planner.corridor import WIDTH_M
from stations.arrays import station_arrays
from stations.models import Station

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def fresh_arrays():
    station_arrays.cache_clear()
    yield
    station_arrays.cache_clear()


def station(opis_id, precision, lat=36.0, lon=-97.0) -> Station:
    return Station(
        opis_id=opis_id,
        name=f"STATION {opis_id}",
        address="I-35, EXIT 1",
        city="Perry",
        state="OK",
        price=Decimal("3.12345678"),
        latitude=lat,
        longitude=lon,
        location_precision=precision,
    )


def test_arrays_follow_the_table_ordered_by_opis_id():
    Station.objects.bulk_create(
        [
            station(9, "city", 35.5, -97.5),
            station(2, "exit"),
            station(5, "intersection"),
        ]
    )

    arrays = station_arrays()

    assert [s.opis_id for s in arrays.stations] == [2, 5, 9]
    assert list(arrays.lat) == [36.0, 36.0, 35.5]
    assert list(arrays.lon) == [-97.0, -97.0, -97.5]
    assert list(arrays.width_m) == [
        WIDTH_M["exit"],
        WIDTH_M["intersection"],
        WIDTH_M["city"],
    ]
    assert arrays.price == (Decimal("3.12345678"),) * 3


def test_they_are_built_once_per_process():
    Station.objects.bulk_create([station(1, "exit")])
    first = station_arrays()
    Station.objects.all().delete()

    assert station_arrays() is first


def test_an_empty_table_gives_empty_arrays():
    arrays = station_arrays()

    assert arrays.stations == () and arrays.price == ()
    assert arrays.lat.size == 0 and arrays.width_m.size == 0
