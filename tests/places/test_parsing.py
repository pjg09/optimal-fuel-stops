"""Reading "City, ST" and "lat,lon" (ADR 0006)."""

import pytest
from hypothesis import given
from hypothesis import strategies as st

from places.errors import InvalidLocation, OutsideContiguousUS
from places.parsing import MAX_LENGTH, Coordinates, PlaceName, parse_location


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("32.78,-96.8", Coordinates(32.78, -96.8)),
        (" 32.78 , -96.8 ", Coordinates(32.78, -96.8)),
        ("+40,-74", Coordinates(40.0, -74.0)),
        ("Dallas, TX", PlaceName("Dallas", "TX")),
        ("dallas,tx", PlaceName("dallas", "TX")),
        ("  St.  Louis ,  mo ", PlaceName("St. Louis", "MO")),
        ("Winston-Salem, NC", PlaceName("Winston-Salem", "NC")),
        ("Washington, DC", PlaceName("Washington", "DC")),
    ],
)
def test_it_reads_points_and_places(text, expected):
    assert parse_location(text) == expected


@given(
    st.floats(min_value=-90, max_value=90),
    st.floats(min_value=-180, max_value=180),
    st.sampled_from([",", ", ", " , "]),
)
def test_any_valid_point_reads_back_as_written(lat, lon, separator):
    text = f"{lat:.6f}{separator}{lon:.6f}"

    assert parse_location(text) == Coordinates(float(f"{lat:.6f}"), float(f"{lon:.6f}"))


@pytest.mark.parametrize(
    ("text", "message"),
    [
        ("-96.8,32.78", "write the latitude first"),
        ("32.78,-96.8,", "is not a location"),
        ("91,-96.8", "write the latitude first"),
        ("32.78,-181", "write the latitude first"),
        ("1e1,2", "is not a location"),
        ("Dallas", "is not a location"),
        ("Dallas, Texas", "is not a location"),
        ("", "is not a location"),
        ("Dallas, ZZ", "'ZZ' is not a US state code"),
        ("x" * (MAX_LENGTH - 3) + ", TX", "at most 100 characters"),
    ],
)
def test_it_rejects_what_it_cannot_read(text, message):
    with pytest.raises(InvalidLocation, match=message):
        parse_location(text)


def test_a_place_at_the_length_limit_is_read():
    text = "x" * (MAX_LENGTH - 4) + ", TX"

    assert parse_location(text) == PlaceName("x" * (MAX_LENGTH - 4), "TX")


@pytest.mark.parametrize(
    "text", ["Anchorage, AK", "Honolulu, hi", "Toronto, ON", "San Juan, PR"]
)
def test_states_outside_the_contiguous_us_are_rejected(text):
    with pytest.raises(
        OutsideContiguousUS, match="outside the contiguous United States"
    ):
        parse_location(text)
