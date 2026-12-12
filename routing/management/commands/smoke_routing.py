"""Call the live routing service once and compare its answer with the recorded one (ADR 0014).

The tests never reach the network (ADR 0026), so nothing else notices if the public OSRM server
changes its answers or stops answering. This command makes exactly one call, Dallas to Houston,
with the provider and User-Agent of the server, and fails when the route is not the recorded one
within a tolerance. It is run by `make smoke` and by a manually triggered workflow, never by
`make test`, and never gates a release (ADR 0017).
"""

from __future__ import annotations

import json
import time

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from places import loading
from places.resolution import resolve
from routing.osrm import OsrmProvider, parse_response
from routing.provider import RoutingError
from stations.geolocation.geometry import haversine_m

FIXTURE = settings.BASE_DIR / "tests/fixtures/osrm/dallas-houston.json"
START, FINISH = "Dallas, TX", "Houston, TX"
# Map data changes over time; a different road would change the distance more than this.
DISTANCE_TOLERANCE = 0.02
ENDS_WITHIN_M = 200


def make_provider() -> OsrmProvider:
    return OsrmProvider(
        user_agent=settings.OSRM_USER_AGENT, base_url=settings.OSRM_BASE_URL
    )


class Command(BaseCommand):
    help = "Call the live routing service once and compare with the recorded route."

    def handle(self, *args, **options) -> None:
        gazetteer, territory = loading.gazetteer(), loading.territory()
        start = resolve(START, gazetteer, territory)
        finish = resolve(FINISH, gazetteer, territory)
        recorded = parse_response(
            json.dumps(json.loads(FIXTURE.read_text())["response"]).encode()
        )

        provider = make_provider()
        began = time.monotonic()
        try:
            route = provider.route((start.lat, start.lon), (finish.lat, finish.lon))
        except RoutingError as error:
            raise CommandError(f"{provider.base_url}: {error}") from error
        elapsed = time.monotonic() - began

        problems = []
        change = route.distance_m / recorded.distance_m - 1
        if abs(change) > DISTANCE_TOLERANCE:
            problems.append(
                f"distance {route.distance_m:.0f} m, recorded {recorded.distance_m:.0f} m "
                f"({change:+.1%})"
            )
        for verb, place, end in (
            ("starts", start, route.points[0]),
            ("ends", finish, route.points[-1]),
        ):
            gap = haversine_m(place.lat, place.lon, *end)
            if gap > ENDS_WITHIN_M:
                problems.append(f"the route {verb} {gap:.0f} m from {place.label}")
        if problems:
            raise CommandError("The live route differs: " + "; ".join(problems))
        self.stdout.write(
            f"{provider.base_url}: {START} to {FINISH}, {route.distance_m / 1609.344:.1f} "
            f"miles ({change:+.2%} from the recording), {len(route.points)} points, "
            f"{elapsed:.2f} s"
        )
