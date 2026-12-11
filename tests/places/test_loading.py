"""The committed Gazetteer and contiguous US area, as the server loads them (ADR 0025)."""

import pytest

from places import loading
from places.gazetteer import CONSOLIDATED_CITIES


@pytest.mark.parametrize(
    ("city", "state", "lat", "lon"),
    [
        ("Dallas", "TX", 32.793333, -96.766513),
        ("New York", "NY", 40.662712, -73.938677),
        ("Saint Louis", "MO", 38.635699, -90.244582),
        ("Louisville", "KY", 38.224692, -85.741067),
    ],
)
def test_cities_resolve_to_their_census_point(city, state, lat, lon):
    place = loading.gazetteer().find(city, state)

    assert (place.lat, place.lon) == (lat, lon)


def test_every_consolidated_city_resolves_to_its_own_row():
    for (state, _), city in CONSOLIDATED_CITIES.items():
        place = loading.gazetteer().find(city, state)
        assert (place.name, place.state) == (city, state)


def test_loading_happens_once_per_process():
    assert loading.gazetteer() is loading.gazetteer()
    assert loading.territory() is loading.territory()


@pytest.mark.parametrize(
    ("name", "lat", "lon", "inside"),
    [
        ("Detroit", 42.3314, -83.0458, True),
        ("Texarkana, on the state line", 33.4251, -94.0430, True),
        ("San Ysidro", 32.5522, -117.0430, True),
        ("Key West", 24.5551, -81.78, True),
        ("Windsor, Ontario", 42.3149, -83.0364, False),
        ("Toronto", 43.6532, -79.3832, False),
        ("Tijuana", 32.5149, -117.0382, False),
        ("Ciudad Juarez", 31.6904, -106.4245, False),
        ("Gulf of Mexico", 28.0, -90.0, False),
    ],
)
def test_the_committed_area_follows_the_border(name, lat, lon, inside):
    assert loading.territory().contains(lat, lon) is inside, name
