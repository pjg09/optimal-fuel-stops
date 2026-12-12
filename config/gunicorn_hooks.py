"""gunicorn settings read on top of the command line (ADR 0020, ADR 0031)."""


def post_worker_init(worker) -> None:
    """Load the Gazetteer, the contiguous US area and the station arrays before any request.

    Each worker would otherwise pay about half a second on its first request (ADR 0027).
    Django is set up by then: gunicorn has loaded the WSGI application.
    """
    from places import loading
    from stations.arrays import station_arrays

    loading.gazetteer()
    loading.territory()
    station_arrays()
