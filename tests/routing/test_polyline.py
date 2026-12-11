"""Decoding OSRM's encoded polylines (ADR 0026)."""

import pytest
from hypothesis import given
from hypothesis import strategies as st

from routing.polyline import decode


def encode(points, precision=6) -> str:
    """The reverse of decode, written here only to test it."""
    factor = 10**precision
    text, previous = [], (0, 0)
    for lat, lon in points:
        current = (round(lat * factor), round(lon * factor))
        for delta in (current[0] - previous[0], current[1] - previous[1]):
            value = ~(delta << 1) if delta < 0 else delta << 1
            while value >= 0x20:
                text.append(chr((0x20 | (value & 0x1F)) + 63))
                value >>= 5
            text.append(chr(value + 63))
        previous = current
    return "".join(text)


def test_the_reference_example_of_the_format():
    # The example of Google's description of the format, at precision 5.
    assert decode("_p~iF~ps|U_ulLnnqC_mqNvxq`@", precision=5) == [
        (38.5, -120.2),
        (40.7, -120.95),
        (43.252, -126.453),
    ]


def test_an_empty_polyline_has_no_points():
    assert decode("") == []


@given(
    st.lists(
        st.tuples(
            st.floats(min_value=-90, max_value=90),
            st.floats(min_value=-180, max_value=180),
        ),
        max_size=50,
    )
)
def test_decoding_reverses_encoding_to_the_sixth_decimal(points):
    in_millionths = [
        (round(lat * 1e6) / 1e6, round(lon * 1e6) / 1e6) for lat, lon in points
    ]

    assert decode(encode(points)) == in_millionths


@pytest.mark.parametrize(
    ("text", "message"),
    [
        ("?", "a latitude without its longitude"),
        ("_", "ends in the middle of a number"),
        ("? ", "' ' is not a polyline character"),
        ("?\x7f", "is not a polyline character"),
    ],
)
def test_a_broken_polyline_is_an_error(text, message):
    with pytest.raises(ValueError, match=message):
        decode(text)
