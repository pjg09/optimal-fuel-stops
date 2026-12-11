"""Record the OSRM responses that the tests use instead of the network (ADR 0026).

The only command that calls the public OSRM server on purpose. It makes one request per route,
at least PAUSE_S apart (the server's policy is one request per second at most), and writes each
response with how it was obtained. Run it only to add or refresh a route: `make record-routes`.
"""

from __future__ import annotations

import datetime
import json
import time
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from places import loading
from places.errors import LocationError
from places.resolution import resolve
from routing.osrm import OsrmProvider
from routing.provider import RoutingError

USER_AGENT = "optimal-fuel-stops/0.2.0 (route fixture recording)"
PAUSE_S = 1.0

# name: (start, finish). The coordinates come from the Gazetteer, like an API request.
ROUTES = {
    "new-york-los-angeles": ("New York, NY", "Los Angeles, CA"),
    "chicago-dallas": ("Chicago, IL", "Dallas, TX"),
    "dallas-houston": ("Dallas, TX", "Houston, TX"),
}


def make_provider() -> OsrmProvider:
    return OsrmProvider(user_agent=USER_AGENT)


class Command(BaseCommand):
    help = (
        "Call the public OSRM server once per route and save the responses as fixtures."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "routes",
            nargs="*",
            help=f"Routes to record, all when none is given: {', '.join(ROUTES)}.",
        )
        parser.add_argument(
            "--out-dir",
            type=Path,
            default=settings.BASE_DIR / "tests/fixtures/osrm",
        )

    def handle(self, *args, routes: list[str], out_dir: Path, **options) -> None:
        unknown = [name for name in routes if name not in ROUTES]
        if unknown:
            raise CommandError(f"Unknown routes: {', '.join(unknown)}")
        provider = make_provider()
        out_dir.mkdir(parents=True, exist_ok=True)
        for position, name in enumerate(routes or ROUTES):
            if position:
                time.sleep(PAUSE_S)
            start_text, finish_text = ROUTES[name]
            try:
                start = resolve(start_text, loading.gazetteer(), loading.territory())
                finish = resolve(finish_text, loading.gazetteer(), loading.territory())
            except LocationError as error:
                raise CommandError(str(error)) from error
            points = (start.lat, start.lon), (finish.lat, finish.lon)

            began = time.monotonic()
            try:
                download = provider.download(*points)
            except RoutingError as error:
                raise CommandError(f"{name}: {error}") from error
            elapsed = time.monotonic() - began
            if download.status != 200:
                raise CommandError(
                    f"{name}: HTTP {download.status}: {download.body[:200]!r}"
                )

            record = {
                "recorded_on": datetime.date.today().isoformat(),
                "url": provider.url(*points),
                "user_agent": provider.user_agent,
                "start": start.label,
                "finish": finish.label,
                "http_status": download.status,
                "content_encoding": download.content_encoding,
                "wire_bytes": download.wire_bytes,
                "elapsed_s": round(elapsed, 3),
                "response": json.loads(download.body),
            }
            path = out_dir / f"{name}.json"
            path.write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
            self.stdout.write(
                f"{name}: HTTP {download.status}, {download.wire_bytes} bytes "
                f"({download.content_encoding or 'not compressed'}), {elapsed:.2f} s"
            )
