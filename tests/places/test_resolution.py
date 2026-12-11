"""From the text of a location to a point in the contiguous US (ADR 0006, ADR 0025)."""

import pytest

from places.errors import InvalidLocation, OutsideContiguousUS, UnknownPlace
from places.gazetteer import Gazetteer, GazetteerPlace
from places.resolution import ResolvedLocation, resolve


class Square:
    """A territory that is the square 30 to 40 north, 100 to 90 west."""

    def contains(self, lat: float, lon: float) -> bool:
        return 30 <= lat <= 40 and -100 <= lon <= -90


GAZETTEER = Gazetteer([GazetteerPlace("Nashville", "TN", 36.17, -86.78, 0)])


def test_a_place_resolves_to_its_gazetteer_point_and_name():
    assert resolve("nashville, tn", GAZETTEER, Square()) == ResolvedLocation(
        36.17, -86.78, "Nashville, TN"
    )


def test_a_point_inside_resolves_to_itself():
    assert resolve("35.50, -95.250", GAZETTEER, Square()) == ResolvedLocation(
        35.5, -95.25, "35.5,-95.25"
    )


def test_a_point_outside_is_rejected():
    with pytest.raises(OutsideContiguousUS, match="'43.65,-79.38' is outside"):
        resolve("43.65,-79.38", GAZETTEER, Square())


@pytest.mark.parametrize(
    ("text", "error"),
    [("Memphis, TN", UnknownPlace), ("Memphis", InvalidLocation)],
)
def test_errors_of_the_text_and_the_gazetteer_reach_the_caller(text, error):
    with pytest.raises(error):
        resolve(text, GAZETTEER, Square())
