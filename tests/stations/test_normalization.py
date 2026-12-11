"""The normalization rules of ADR 0003, on small hand-written price lists."""

import io
from decimal import Decimal

import pytest
from hypothesis import given
from hypothesis import strategies as st

from stations.normalization import (
    CANADIAN_PROVINCES,
    CONTIGUOUS_US,
    PriceListError,
    Station,
    normalize,
    read_price_list,
)

HEADER = "OPIS Truckstop ID,Truckstop Name,Address,City,State,Rack ID,Retail Price"


def price_list(*rows: str) -> io.StringIO:
    """A price list with the real header and the given CSV rows."""
    return io.StringIO("\n".join((HEADER, *rows)) + "\n")


def test_a_row_becomes_a_station():
    rows = price_list(
        '7,WOODSHED OF BIG CABIN,"I-44, EXIT 283 & US-69",Big Cabin,OK,307,3.007'
    )

    assert normalize(rows) == [
        Station(
            opis_id=7,
            name="WOODSHED OF BIG CABIN",
            address="I-44, EXIT 283 & US-69",
            city="Big Cabin",
            state="OK",
            price=Decimal("3.007"),
        )
    ]


@pytest.mark.parametrize("province", sorted(CANADIAN_PROVINCES))
def test_canadian_rows_are_excluded(province):
    rows = price_list(
        f"1,ESSO,HWY-1,Calgary,{province},1,1.5",
        "2,LOVES,I-40,Amarillo,TX,1,3.1",
    )

    assert [station.opis_id for station in normalize(rows)] == [2]


def test_every_text_field_is_stripped():
    rows = price_list(" 7 , PILOT #1 , I-40 , Amarillo  , TX , 1 , 3.1 ")

    (station,) = normalize(rows)

    assert station == Station(7, "PILOT #1", "I-40", "Amarillo", "TX", Decimal("3.1"))


def test_a_repeated_id_keeps_the_lowest_price_and_the_name_of_its_row():
    rows = price_list(
        "5,PILOT TRAVEL CENTER #31,I-65,Remington,IN,1,3.829",
        "5,PILOT TRAVEL CENTERS #31,I-65,Remington,IN,1,3.799",
        "5,PILOT #31,I-65,Remington,IN,1,3.9",
    )

    (station,) = normalize(rows)

    assert (station.name, station.price) == (
        "PILOT TRAVEL CENTERS #31",
        Decimal("3.799"),
    )


def test_on_a_price_tie_the_first_row_keeps_its_name():
    rows = price_list(
        "5,PILOT TRAVEL CENTER #1243,I-40,Kingman,AZ,1,3.899",
        "5,PILOT #1243,I-40,Kingman,AZ,1,3.899",
    )

    (station,) = normalize(rows)

    assert station.name == "PILOT TRAVEL CENTER #1243"


def test_ids_sharing_an_address_stay_separate_stations():
    rows = price_list(
        "1,PILOT,I-40 EXIT 75,Amarillo,TX,1,3.1",
        "2,LOVES,I-40 EXIT 75,Amarillo,TX,1,3.2",
    )

    assert [(s.opis_id, s.price) for s in normalize(rows)] == [
        (1, Decimal("3.1")),
        (2, Decimal("3.2")),
    ]


def test_prices_keep_every_decimal():
    (station,) = normalize(price_list("1,PILOT,I-40,Amarillo,TX,1,3.00733333"))

    assert station.price == Decimal("3.00733333")


def test_stations_are_sorted_by_numeric_id():
    rows = price_list("10,A,I-40,Amarillo,TX,1,3.1", "9,B,I-40,Amarillo,TX,1,3.1")

    assert [station.opis_id for station in normalize(rows)] == [9, 10]


@pytest.mark.parametrize(
    ("row", "message"),
    [
        (
            "1,PILOT,I-40,Anchorage,AK,1,3.1",
            "line 2: 'AK' is not a contiguous US state",
        ),
        ("1,PILOT,I-40,Amarillo,,1,3.1", "line 2: '' is not a contiguous US state"),
        ("1,,I-40,Amarillo,TX,1,3.1", "line 2: empty Truckstop Name"),
        ("1,PILOT,,Amarillo,TX,1,3.1", "line 2: empty Address"),
        ("1,PILOT,I-40,,TX,1,3.1", "line 2: empty City"),
        ("A1,PILOT,I-40,Amarillo,TX,1,3.1", "line 2: OPIS ID 'A1' is not a number"),
        ("²,PILOT,I-40,Amarillo,TX,1,3.1", "line 2: OPIS ID '²' is not a number"),
        (
            "1,PILOT,I-40,Amarillo,TX,1,3,1",
            "line 2: the number of fields does not match the header",
        ),
        (
            "1,PILOT,I-40,Amarillo,TX,1",
            "line 2: the number of fields does not match the header",
        ),
        ("1,PILOT,I-40,Amarillo,TX,1,abc", "line 2: price 'abc' is not a number"),
        ("1,PILOT,I-40,Amarillo,TX,1,0", "line 2: price '0' is not a positive amount"),
        (
            "1,PILOT,I-40,Amarillo,TX,1,-3.1",
            "line 2: price '-3.1' is not a positive amount",
        ),
        (
            "1,PILOT,I-40,Amarillo,TX,1,NaN",
            "line 2: price 'NaN' is not a positive amount",
        ),
        (
            "1,PILOT,I-40,Amarillo,TX,1,Infinity",
            "line 2: price 'Infinity' is not a positive amount",
        ),
    ],
)
def test_a_malformed_row_stops_the_import_with_its_line(row, message):
    with pytest.raises(PriceListError) as error:
        normalize(price_list(row))

    assert str(error.value) == message


def test_the_line_number_counts_the_header_and_earlier_rows():
    rows = price_list(
        "1,A,I-40,Amarillo,TX,1,3.1", "2,B,I-40,Amarillo,TX,1,3.1", "3,C,I-40,X,ZZ,1,3"
    )

    with pytest.raises(PriceListError, match="^line 4: "):
        normalize(rows)


def test_an_id_with_two_addresses_stops_the_import():
    rows = price_list(
        "1,PILOT,I-40,Amarillo,TX,1,3.1", "1,PILOT,I-40,Shamrock,TX,1,3.0"
    )

    with pytest.raises(PriceListError) as error:
        normalize(rows)

    assert str(error.value) == (
        "line 3: OPIS ID 1 has a different address, city or state than in its earlier rows"
    )


def test_missing_columns_are_named():
    rows = io.StringIO("OPIS Truckstop ID,Truckstop Name,Address,City,State,Rack ID\n")

    with pytest.raises(PriceListError, match="^missing columns: Retail Price$"):
        normalize(rows)


def test_an_empty_file_has_every_column_missing():
    with pytest.raises(PriceListError, match="^missing columns: OPIS Truckstop ID, "):
        normalize(io.StringIO(""))


def test_read_price_list_reads_a_file(tmp_path):
    path = tmp_path / "prices.csv"
    path.write_text(
        price_list("1,PILOT,I-40,Amarillo,TX,1,3.1").getvalue(), encoding="utf-8"
    )

    assert [station.opis_id for station in read_price_list(path)] == [1]


def test_the_state_lists_cover_the_contiguous_us_and_canada():
    assert len(CONTIGUOUS_US) == 49  # 48 states and DC
    assert {"AK", "HI"}.isdisjoint(CONTIGUOUS_US)
    assert len(CANADIAN_PROVINCES) == 13
    assert CONTIGUOUS_US.isdisjoint(CANADIAN_PROVINCES)


# Random price lists. Few IDs and few prices, so repeated IDs and price ties are common. The
# place of a row depends only on its ID, as in the real file. Odd IDs are Canadian.
random_rows = st.lists(
    st.tuples(
        st.integers(min_value=1, max_value=6),
        st.sampled_from(["NAME A", "NAME B", "NAME C"]),
        st.sampled_from(
            [Decimal("3.1"), Decimal("3.15"), Decimal("3.2"), Decimal("3.00733333")]
        ),
    ),
    max_size=20,
)


@given(random_rows)
def test_each_us_id_gets_its_lowest_price_and_the_first_name_at_that_price(rows):
    lines = [
        f"{opis_id},{name},I-{opis_id},City {opis_id},{'ON' if opis_id % 2 else 'TX'},1,{price}"
        for opis_id, name, price in rows
    ]

    stations = normalize(price_list(*lines))

    us_ids = sorted({opis_id for opis_id, _, _ in rows if opis_id % 2 == 0})
    assert [station.opis_id for station in stations] == us_ids
    for station in stations:
        own_rows = [
            (name, price) for opis_id, name, price in rows if opis_id == station.opis_id
        ]
        lowest = min(price for _, price in own_rows)
        first_name_at_lowest = next(name for name, price in own_rows if price == lowest)
        assert (station.name, station.price) == (first_name_at_lowest, lowest)
