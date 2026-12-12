"""The routing provider the API uses: OSRM behind the shared route cache (ADR 0005, ADR 0031)."""

from __future__ import annotations

import functools

from django.conf import settings
from django.core.cache import cache

from routing.cache import Pace, RouteCache
from routing.osrm import OsrmProvider


@functools.cache
def route_cache() -> RouteCache:
    provider = OsrmProvider(
        user_agent=settings.OSRM_USER_AGENT, base_url=settings.OSRM_BASE_URL
    )
    return RouteCache(provider, cache, Pace(cache, f"pace:{provider.name}"))
