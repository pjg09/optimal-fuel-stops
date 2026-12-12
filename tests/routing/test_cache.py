"""The route cache and the pace of calls to the provider (ADR 0013, ADR 0031)."""

import numpy as np
import pytest
from django.core.cache import cache as django_cache

from routing.cache import (
    POLL_S,
    SLOT_S,
    WAIT_S,
    CachedRoute,
    Pace,
    ProviderBusy,
    RouteCache,
)
from routing.provider import Route

ROUTE = Route(1000.0, 60.0, [(35.0, -97.0), (35.0, -96.995), (35.0, -96.99)])


class DictCache:
    """The two methods of a Django cache that RouteCache and Pace use, in memory."""

    def __init__(self):
        self.values, self.timeouts = {}, {}

    def get(self, key):
        return self.values.get(key)

    def set(self, key, value, timeout):
        self.values[key], self.timeouts[key] = value, timeout

    def add(self, key, value, timeout):
        if key in self.values:
            return False
        self.set(key, value, timeout)
        return True


class FakeProvider:
    name = "fake"

    def __init__(self):
        self.calls = []

    def route(self, start, finish):
        self.calls.append((start, finish))
        return ROUTE


class FreePace:
    def __init__(self):
        self.claims = 0

    def claim(self):
        self.claims += 1


def test_a_miss_asks_the_provider_for_the_rounded_points_once():
    provider, pace, cache = FakeProvider(), FreePace(), DictCache()
    routes = RouteCache(provider, cache, pace)

    first, cached_first = routes.get((35.123456, -97.987654), (36.00004, -96.5))
    second, cached_second = routes.get((35.12346, -97.98765), (36.0, -96.50004))

    assert provider.calls == [((35.1235, -97.9877), (36.0, -96.5))]
    assert pace.claims == 1
    assert (cached_first, cached_second) == (False, True)
    assert second is first
    assert cache.timeouts == {"route:fake:35.1235,-97.9877;36.0,-96.5": 7 * 24 * 3600}


def test_the_cached_entry_keeps_the_full_geometry_and_its_simplified_copy():
    entry, _ = RouteCache(FakeProvider(), DictCache(), FreePace()).get(
        (35, -97), (35, -96.99)
    )

    assert isinstance(entry, CachedRoute)
    assert (entry.distance_m, entry.duration_s) == (1000.0, 60.0)
    assert entry.points.tolist() == [list(p) for p in ROUTE.points]
    assert entry.display.tolist() == [0, 2]  # the middle point lies on the line


class Clock:
    def __init__(self):
        self.now = 100.0

    def __call__(self):
        return self.now

    def sleep(self, seconds):
        self.now += seconds


def test_a_free_slot_is_claimed_at_once():
    cache, clock = DictCache(), Clock()

    Pace(cache, "pace:fake", clock, clock.sleep).claim()

    assert cache.timeouts == {"pace:fake": SLOT_S}
    assert clock.now == 100.0


def test_a_busy_slot_is_waited_for():
    cache, clock = DictCache(), Clock()
    cache.add("pace:fake", True, SLOT_S)

    def sleep(seconds):
        clock.sleep(seconds)
        if clock.now >= 100.5:
            cache.values.clear()  # the slot expires

    Pace(cache, "pace:fake", clock, sleep).claim()

    assert clock.now == pytest.approx(100.5, abs=POLL_S)


@pytest.mark.django_db
def test_a_slot_held_for_too_long_answers_busy_with_the_real_cache():
    clock = Clock()
    Pace(django_cache, "pace:test", clock, clock.sleep).claim()

    with pytest.raises(ProviderBusy, match="busy with other requests"):
        Pace(django_cache, "pace:test", clock, clock.sleep).claim()
    assert clock.now >= 100.0 + WAIT_S


def test_simplified_indices_are_integers():
    entry, _ = RouteCache(FakeProvider(), DictCache(), FreePace()).get(
        (35, -97), (35, -96.99)
    )

    assert entry.display.dtype.kind == "i"
    assert np.all(np.diff(entry.display) > 0)
