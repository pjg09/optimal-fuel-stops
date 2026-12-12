"""The route cache the API uses (ADR 0031)."""

from django.core.cache import cache

from routing.osrm import OsrmProvider
from routing.providers import route_cache


def test_it_is_osrm_from_the_settings_behind_the_shared_cache(settings):
    route_cache.cache_clear()
    settings.OSRM_BASE_URL = "https://osrm.example/"
    settings.OSRM_USER_AGENT = "test-agent"
    try:
        routes = route_cache()
    finally:
        route_cache.cache_clear()

    assert isinstance(routes.provider, OsrmProvider)
    assert routes.provider.base_url == "https://osrm.example"
    assert routes.provider.user_agent == "test-agent"
    assert routes.cache is cache
    assert routes.pace.key == "pace:osrm"
