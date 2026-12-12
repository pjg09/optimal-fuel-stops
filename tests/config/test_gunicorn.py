"""The gunicorn hook that loads the data of each worker before its first request (ADR 0031)."""

import pytest

from config import gunicorn_hooks
from places import loading
from stations.arrays import station_arrays

CACHED = (loading.gazetteer, loading.territory, station_arrays)


@pytest.mark.django_db
def test_a_new_worker_loads_the_gazetteer_the_area_and_the_stations():
    for cached in CACHED:
        cached.cache_clear()

    gunicorn_hooks.post_worker_init(worker=None)

    assert [cached.cache_info().currsize for cached in CACHED] == [1, 1, 1]
    station_arrays.cache_clear()
