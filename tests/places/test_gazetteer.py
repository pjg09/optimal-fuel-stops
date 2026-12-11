"""Finding a "City, ST" in the Census Gazetteer (ADR 0006, ADR 0025)."""

import pytest

from places.errors import UnknownPlace
from places.gazetteer import (
    CONSOLIDATED_CITIES,
    AmbiguousPlace,
    Gazetteer,
    GazetteerError,
    GazetteerPlace,
    read_gazetteer,
)

HEADER = (
    "USPS|GEOID|GEOIDFQ|ANSICODE|NAME|LSAD|FUNCSTAT|ALAND|AWATER|ALAND_SQMI|AWATER_SQMI|"
    "INTPTLAT|INTPTLONG"
)


def row(state, name, lsad, lat, lon) -> str:
    return f"{state}|1|x|x|{name}|{lsad}|A|1|0|1|0|{lat}|{lon}"


def consolidated_rows() -> list[str]:
    return [
        row(state, name, "00", 30.0 + index, -90.0)
        for index, (state, name) in enumerate(CONSOLIDATED_CITIES)
    ]


def gazetteer_lines(*rows: str) -> list[str]:
    return [HEADER, *rows, *consolidated_rows()]


def test_it_reads_contiguous_places_and_consolidated_cities():
    places = read_gazetteer(
        gazetteer_lines(
            row("TX", "Dallas city", "25", 32.79, -96.77),
            row("TX", "Lakeside CDP", "57", 32.8, -97.5),
            row("AK", "Anchorage municipality", "37", 61.2, -149.9),
            row("PR", "San Juan zona urbana", "62", 18.4, -66.1),
        )
    )

    assert places[:2] == [
        GazetteerPlace("Dallas", "TX", 32.79, -96.77, 0),
        GazetteerPlace("Lakeside", "TX", 32.8, -97.5, 1),
    ]
    assert ("Nashville", "TN", 0) in {(p.name, p.state, p.rank) for p in places}
    assert len(places) == 2 + len(CONSOLIDATED_CITIES)


def test_a_consolidated_city_missing_from_the_file_stops_the_load():
    rows = [r for r in consolidated_rows() if "Nashville" not in r]

    with pytest.raises(GazetteerError, match="Nashville-Davidson"):
        read_gazetteer([HEADER, *rows])


def place(name, rank=0, lat=30.0, state="AL") -> GazetteerPlace:
    return GazetteerPlace(name, state, lat, -87.0, rank)


def test_it_finds_a_place_by_its_key():
    gazetteer = Gazetteer([place("St. Louis", state="MO"), place("Dallas", state="TX")])

    assert gazetteer.find("saint  louis", "MO") == place("St. Louis", state="MO")
    assert gazetteer.find("DALLAS", "TX") == place("Dallas", state="TX")


def test_an_incorporated_place_wins_over_a_census_designated_place():
    gazetteer = Gazetteer(
        [place("Fairview", rank=1, lat=31.0), place("Fairview", lat=32.0)]
    )

    assert gazetteer.find("Fairview", "AL").lat == 32.0


def test_on_a_tie_the_name_written_exactly_wins():
    gazetteer = Gazetteer([place("Lakeview", lat=34.0), place("Lake View", lat=33.0)])

    assert gazetteer.find("Lake View", "AL").lat == 33.0
    assert gazetteer.find("lakeview", "AL").lat == 34.0


def test_a_tie_with_the_same_name_is_ambiguous():
    first, second = place("Mount Olive", lat=33.0), place("Mount Olive", lat=33.6)
    gazetteer = Gazetteer([first, second, place("Mountain Olive", lat=1.0)])

    with pytest.raises(
        AmbiguousPlace, match="'Mount Olive, AL' matches 2 places"
    ) as error:
        gazetteer.find("Mount Olive", "AL")
    assert error.value.candidates == [first, second]


def test_a_tie_with_neither_name_written_exactly_is_ambiguous():
    gazetteer = Gazetteer([place("Lakeview"), place("Lake View")])

    with pytest.raises(AmbiguousPlace):
        gazetteer.find("Lake-View", "AL")


@pytest.mark.parametrize(("city", "state"), [("Atlantis", "AL"), ("Lakeview", "TX")])
def test_an_unknown_place_is_reported(city, state):
    gazetteer = Gazetteer([place("Lakeview")])

    with pytest.raises(UnknownPlace, match=f"'{city}, {state}' is not a place"):
        gazetteer.find(city, state)
