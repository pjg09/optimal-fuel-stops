"""City points from the Census Gazetteer and OSM place nodes (ADR 0023)."""

import io
import zipfile
from collections import Counter
from pathlib import Path

import pytest

from stations.geolocation.places import (
    CityLocator,
    CityLookup,
    CityPoint,
    CitySource,
    Place,
    place_key,
    read_census_places,
    read_census_subdivisions,
)
from stations.normalization import read_price_list

DATA = Path(__file__).resolve().parents[3] / "data"


@pytest.mark.parametrize(
    ("one", "other"),
    [
        ("Cañon City", "CANON CITY"),
        ("St. Louis", "Saint Louis"),
        ("ST LOUIS", "Saint Louis"),
        ("Mt Vernon", "Mount Vernon"),
        ("Ft. Worth", "FORT WORTH"),
        ("DeForest", "De Forest"),
        ("Bois D'Arc", "Bois D Arc"),
        ("Winston-Salem", "WINSTON SALEM"),
        ("McComb", "Mccomb"),
        ("S Coffeyville", "South Coffeyville"),
    ],
)
def test_place_keys_ignore_how_a_name_is_written(one, other):
    assert place_key(one) == place_key(other)


def test_place_keys_keep_different_names_apart():
    assert place_key("Salina") != place_key("Saline")


GAZETTEER = (
    "USPS|GEOID|GEOIDFQ|ANSICODE|NAME|LSAD|FUNCSTAT|ALAND|AWATER|ALAND_SQMI|AWATER_SQMI|"
    "INTPTLAT|INTPTLONG     \n"
    "OK|4006200|x|x|Big Cabin town|43|A|1|0|1|0|36.539713|-95.222433    \n"
    "OK|4000100|x|x|Abanda CDP|57|S|1|0|1|0|35.0|-97.0\n"
    "TN|4752006|x|x|Nashville-Davidson metropolitan government (balance)|00|F|1|0|1|0|36.1|-86.7\n"
    "AL|0100124|x|x|Carson City|25|A|1|0|1|0|33.0|-86.0\n"
)


def test_census_places_drop_their_descriptor_and_rank_cdps_last():
    places = read_census_places(io.StringIO(GAZETTEER))

    assert places == [
        ("OK", "Big Cabin", Place(36.539713, -95.222433, rank=0)),
        ("OK", "Abanda", Place(35.0, -97.0, rank=1)),
        ("AL", "Carson City", Place(33.0, -86.0, rank=0)),  # no descriptor to drop
    ]


def everywhere(state: str, lat: float, lon: float) -> bool:
    return True


def west_of_100(state: str, lat: float, lon: float) -> bool:
    return lon < -100


def test_a_census_place_is_found_first():
    locator = CityLocator(
        [("TX", "Amarillo", Place(35.2, -101.8, 0))],
        [("Amarillo", Place(9, 9, 0))],
        [],
        everywhere,
    )

    assert locator.locate("AMARILLO", "TX").point == CityPoint(
        35.2, -101.8, CitySource.CENSUS
    )


def test_an_incorporated_place_wins_over_a_cdp_with_its_name():
    locator = CityLocator(
        [("TX", "Lakeside", Place(1, 1, 1)), ("TX", "Lakeside", Place(2, 2, 0))],
        [],
        [],
        everywhere,
    )

    assert locator.locate("Lakeside", "TX").point == CityPoint(2, 2, CitySource.CENSUS)


def test_the_same_name_in_another_state_does_not_count():
    locator = CityLocator([("NM", "Amarillo", Place(1, 1, 0))], [], [], everywhere)

    assert locator.locate("Amarillo", "TX").status == "not_found"


def test_osm_places_cover_what_the_census_does_not_list():
    locator = CityLocator(
        [],
        [("Breezewood", Place(40.0, -78.2, 4)), ("Breezewood", Place(40.1, -78.3, 2))],
        [],
        everywhere,
    )

    lookup = locator.locate("BREEZEWOOD", "PA")

    assert lookup == CityLookup(CityPoint(40.1, -78.3, CitySource.OSM), "osm")


def test_osm_places_outside_the_state_are_ignored():
    locator = CityLocator(
        [], [("Boise", Place(43.6, -116.2, 0))], [], lambda state, lat, lon: False
    )

    assert locator.locate("Boise", "ID").status == "not_found"


def test_a_census_tie_falls_back_to_osm():
    locator = CityLocator(
        [("PA", "Greentown", Place(1, 1, 1)), ("PA", "Greentown", Place(2, 2, 1))],
        [("Greentown", Place(41.3, -75.3, 4))],
        [],
        everywhere,
    )

    assert locator.locate("Greentown", "PA") == CityLookup(
        CityPoint(41.3, -75.3, CitySource.OSM), "osm"
    )


def test_a_tie_in_every_source_is_ambiguous():
    locator = CityLocator(
        [("PA", "Greentown", Place(1, 1, 1)), ("PA", "Greentown", Place(2, 2, 1))],
        [("Greentown", Place(41.3, -101.3, 4)), ("Greentown", Place(41.4, -101.4, 4))],
        [],
        west_of_100,
    )

    assert locator.locate("Greentown", "PA").status == "ambiguous"


def test_an_osm_tie_alone_is_ambiguous():
    locator = CityLocator(
        [],
        [("Diamond", Place(1, -101, 4)), ("Diamond", Place(2, -102, 4))],
        [],
        west_of_100,
    )

    assert locator.locate("Diamond", "OH") == CityLookup(None, "ambiguous")


def test_the_census_gazetteer_alone_finds_most_cities_of_the_price_list():
    # Counted on 2026-12-10. The rest is left to OSM place nodes.
    with zipfile.ZipFile(DATA / "gazetteer" / "2026_Gaz_place_national.zip") as archive:
        text = archive.read("2026_Gaz_place_national.txt").decode("utf-8")
    locator = CityLocator(read_census_places(io.StringIO(text)), [], [], everywhere)
    stations = read_price_list(DATA / "fuel-prices-for-be-assessment.csv")
    pairs = {(place_key(station.city), station.state): station for station in stations}

    statuses = [locator.locate(s.city, s.state).status for s in pairs.values()]

    assert len(pairs) == 3808
    assert Counter(statuses) == {"census": 3561, "not_found": 241, "ambiguous": 6}


SUBDIVISIONS = (
    "USPS|GEOID|GEOIDFQ|ANSICODE|NAME|FUNCSTAT|ALAND|AWATER|ALAND_SQMI|AWATER_SQMI|"
    "INTPTLAT|INTPTLONG  \n"
    "NJ|1|x|x|Montague township|A|1|0|1|0|41.280958|-74.730511  \n"
    "MI|2|x|x|Canton charter township|A|1|0|1|0|42.307541|-83.485775\n"
    "GA|3|x|x|Augusta CCD|S|1|0|1|0|33.4|-82.0\n"
    "VT|4|x|x|Derby town|A|1|0|1|0|44.951714|-72.13611\n"
)


def test_census_subdivisions_keep_municipalities_and_drop_their_descriptor():
    assert read_census_subdivisions(io.StringIO(SUBDIVISIONS)) == [
        ("NJ", "Montague", Place(41.280958, -74.730511, 0)),
        ("MI", "Canton", Place(42.307541, -83.485775, 0)),
        ("VT", "Derby", Place(44.951714, -72.13611, 0)),
    ]


def test_county_subdivisions_come_after_osm_places():
    locator = CityLocator(
        [],
        [("Montague", Place(41.3, -74.8, 4))],
        [
            ("NJ", "Montague", Place(41.28, -74.73, 0)),
            ("MI", "Canton", Place(42.3, -83.5, 0)),
        ],
        everywhere,
    )

    assert locator.locate("Montague", "NJ").point == CityPoint(
        41.3, -74.8, CitySource.OSM
    )
    assert locator.locate("Canton", "MI") == CityLookup(
        CityPoint(42.3, -83.5, CitySource.CENSUS_SUBDIVISION), "census_subdivision"
    )


def test_a_tie_among_county_subdivisions_is_ambiguous():
    locator = CityLocator(
        [],
        [],
        [("PA", "Liberty", Place(1, 1, 0)), ("PA", "Liberty", Place(2, 2, 0))],
        everywhere,
    )

    assert locator.locate("Liberty", "PA").status == "ambiguous"
