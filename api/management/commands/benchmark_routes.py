"""Measure the route endpoint of a running server, cold and cached (ADR 0013).

For each route of ROUTES it removes the cached route, so the first request is cold and makes one
call to the routing service (paced by the server, ADR 0031), then sends WARM requests that the
cache answers. It writes docs/benchmark.md with the date, the machine and, per route, the time
seen by the client (p50 and p95) and the server's own timings. Run it with `make benchmark`
while `make up` is running.
"""

from __future__ import annotations

import datetime
import json
import math
import os
import platform
import statistics
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from places import loading
from places.resolution import resolve
from routing.providers import route_cache

ROUTES = [
    ("New York, NY", "Los Angeles, CA"),
    ("Seattle, WA", "Miami, FL"),
    ("Chicago, IL", "Dallas, TX"),
    ("Denver, CO", "Atlanta, GA"),
    ("Dallas, TX", "Houston, TX"),
]
WARM = 20
STEPS = ("resolve", "route", "filter", "optimize", "serialize")


def fetch(url: str) -> tuple[int, dict, float]:
    """Status, JSON body and seconds of one GET. A body that is not JSON comes as {"text": ...}."""
    began = time.perf_counter()
    try:
        with urllib.request.urlopen(url, timeout=60) as response:
            status, body = response.status, response.read()
    except urllib.error.HTTPError as error:
        status, body = error.code, error.read()
    seconds = time.perf_counter() - began
    try:
        return status, json.loads(body), seconds
    except ValueError:
        return status, {"text": body[:200].decode(errors="replace")}, seconds


def percentile(values: list[float], share: float) -> float:
    """Nearest-rank percentile: the smallest value with `share` of the values at or below it."""
    ordered = sorted(values)
    return ordered[max(0, math.ceil(share * len(ordered)) - 1)]


def machine() -> str:
    model = platform.processor() or "unknown CPU"
    cpuinfo = Path("/proc/cpuinfo")
    if cpuinfo.exists():
        for line in cpuinfo.read_text().splitlines():
            if line.startswith("model name"):
                model = line.split(":", 1)[1].strip()
                break
    return f"{model}, {os.cpu_count()} logical CPUs, {platform.system()} {platform.release()}"


class Command(BaseCommand):
    help = "Measure the route endpoint of a running server, cold and cached."

    def add_arguments(self, parser):
        parser.add_argument("--base-url", default="http://app:8000")
        parser.add_argument("--warm", type=int, default=WARM)
        parser.add_argument(
            "--output", type=Path, default=settings.BASE_DIR / "docs/benchmark.md"
        )

    def handle(self, *args, base_url: str, warm: int, output: Path, **options) -> None:
        rows = [self.measure(base_url, start, finish, warm) for start, finish in ROUTES]
        output.write_text(report(rows, warm), encoding="utf-8")
        self.stdout.write(f"Wrote {output}")

    def measure(self, base_url: str, start: str, finish: str, warm: int) -> dict:
        gazetteer, territory = loading.gazetteer(), loading.territory()
        a, b = (
            resolve(start, gazetteer, territory),
            resolve(finish, gazetteer, territory),
        )
        routes = route_cache()
        routes.cache.delete(routes.key((a.lat, a.lon), (b.lat, b.lon)))

        query = urllib.parse.urlencode({"start": start, "finish": finish})
        url = f"{base_url.rstrip('/')}/api/v1/route?{query}"
        samples = []
        for _ in range(1 + warm):
            status, body, seconds = fetch(url)
            if status != 200:
                raise CommandError(f"{start} to {finish}: HTTP {status}: {body}")
            samples.append((seconds * 1000, body))
        (cold_ms, cold), warm_samples = samples[0], samples[1:]
        if cold["routing"]["cached"]:
            raise CommandError(f"{start} to {finish}: the first request was not cold")
        self.stdout.write(f"{start} to {finish}: cold {cold_ms:.0f} ms")
        return {
            "route": f"{start} to {finish}",
            "miles": cold["summary"]["distance_miles"],
            "stops": cold["summary"]["stops"],
            "cold_ms": cold_ms,
            "cold_route_ms": cold["timings_ms"]["route"],
            "warm_p50": percentile([ms for ms, _ in warm_samples], 0.50),
            "warm_p95": percentile([ms for ms, _ in warm_samples], 0.95),
            "server": {
                step: statistics.median(
                    body["timings_ms"][step] for _, body in warm_samples
                )
                for step in STEPS
            },
        }


def report(rows: list[dict], warm: int) -> str:
    lines = [
        "# Benchmark",
        "",
        "Written by `make benchmark` (ADR 0013) against the server of `make up`: gunicorn with two",
        "workers and PostgreSQL in Docker Compose, client in a container on the same machine.",
        "",
        f"- Date: {datetime.date.today().isoformat()}",
        f"- Machine: {machine()}",
        (
            "- Requests: per route, one cold (the cached route removed first, so the server "
            f"calls the routing service once) and {warm} cached."
        ),
        "",
        "## Time seen by the client (ms)",
        "",
        "| Route | Miles | Stops | Cold | Of which routing call | Cached p50 | Cached p95 |",
        "|---|---|---|---|---|---|---|",
    ]
    for r in rows:
        lines.append(
            f"| {r['route']} | {r['miles']:,.1f} | {r['stops']} | {r['cold_ms']:,.0f} | "
            f"{r['cold_route_ms']:,.0f} | {r['warm_p50']:.0f} | {r['warm_p95']:.0f} |"
        )
    lines += [
        "",
        "## Server timings of the cached requests, median (ms)",
        "",
        "| Route | " + " | ".join(STEPS) + " |",
        "|---|" + "---|" * len(STEPS),
    ]
    for r in rows:
        cells = " | ".join(f"{r['server'][step]:.1f}" for step in STEPS)
        lines.append(f"| {r['route']} | {cells} |")
    return "\n".join(lines) + "\n"
