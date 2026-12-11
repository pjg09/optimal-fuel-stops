"""Locate every station and write the committed geolocation outputs (ADR 0004, ADR 0023).

An offline build step, run with "make locate-stations" after "make osm-extract". It never runs
when the server starts and makes no network calls: its inputs are the price list, the Census
Gazetteer and the OpenStreetMap layers on disk, plus the two hand-written review files.
"""

import csv
import json
import time
import zipfile
from collections.abc import Iterator, Sequence
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from stations.geolocation.addresses import parse_address
from stations.geolocation.geometry import PointIndex
from stations.geolocation.locate import (
    ReviewError,
    RoadFilter,
    apply_overrides,
    audit_sample,
    evidence_rows,
    locate_all,
    location_rows,
    read_audit,
    read_overrides,
    review_rows,
    summarize,
    wanted_roads,
)
from stations.geolocation.osm import (
    read_fuel_stations,
    read_junctions,
    read_places,
    read_road_ways,
    read_states,
)
from stations.geolocation.places import (
    CityLocator,
    read_census_places,
    read_census_subdivisions,
)
from stations.normalization import read_price_list

PRICE_LIST = "fuel-prices-for-be-assessment.csv"
GAZETTEER_PLACES = (
    "gazetteer/2026_Gaz_place_national.zip",
    "2026_Gaz_place_national.txt",
)
GAZETTEER_SUBDIVISIONS = (
    "gazetteer/2026_Gaz_cousubs_national.zip",
    "2026_Gaz_cousubs_national.txt",
)
LOCATIONS = "station_locations.csv"
LAYERS = ("states", "places", "junctions", "motorways", "roads", "fuel")
LOCATION_COLUMNS = ("opis_id", "latitude", "longitude", "location_precision")


class Command(BaseCommand):
    help = "Locate every station from the OpenStreetMap layers and write the outputs."

    def add_arguments(self, parser):
        parser.add_argument(
            "--snapshot",
            required=True,
            help="Geofabrik snapshot, for example us-260101.",
        )
        parser.add_argument(
            "--osm-dir", type=Path, default=settings.BASE_DIR / "data/raw/osm"
        )
        parser.add_argument("--data-dir", type=Path, default=settings.BASE_DIR / "data")

    def handle(
        self, *args, snapshot: str, osm_dir: Path, data_dir: Path, **options
    ) -> None:
        self.started = time.monotonic()
        layers = {name: osm_dir / f"{snapshot}.{name}.geojsonseq" for name in LAYERS}
        missing = [str(path) for path in layers.values() if not path.exists()]
        if missing:
            raise CommandError(
                f"Run make osm-extract first. Missing: {', '.join(missing)}"
            )
        review_dir = data_dir / "geolocation"

        stations = read_price_list(data_dir / PRICE_LIST)
        addresses = {
            station.opis_id: parse_address(station.address) for station in stations
        }

        self.log("Reading state boundaries.")
        states = read_states(_lines(layers["states"]))
        absent = sorted({station.state for station in stations} - states.keys())
        if absent:
            raise CommandError(
                f"No boundary in the OSM extract for: {', '.join(absent)}"
            )

        self.log("Locating cities.")
        locator = CityLocator(
            read_census_places(_zipped_lines(data_dir, *GAZETTEER_PLACES)),
            read_places(_lines(layers["places"])),
            read_census_subdivisions(_zipped_lines(data_dir, *GAZETTEER_SUBDIVISIONS)),
            lambda state, lat, lon: states[state].contains(lat, lon),
        )
        cities = {s.opis_id: locator.locate(s.city, s.state) for s in stations}

        self.log("Reading junctions, roads and fuel stations.")
        junctions = read_junctions(
            _lines(layers["junctions"]), _lines(layers["motorways"])
        )
        road_filter = RoadFilter(wanted_roads(addresses, cities))
        road_ways = read_road_ways(_lines(layers["roads"]), road_filter)
        fuel = PointIndex(
            read_fuel_stations(_lines(layers["fuel"])), lambda s: (s.lat, s.lon)
        )

        self.log(f"Locating {len(stations)} stations.")
        results = locate_all(
            stations, addresses, cities, junctions, road_ways, states, fuel
        )
        try:
            known_ids = {station.opis_id for station in stations}
            overrides = read_overrides(_rows(review_dir / "overrides.csv"), known_ids)
            results = apply_overrides(results, overrides)
            evidence = evidence_rows(results)
            sample = audit_sample(evidence)
            sample_ids = {row["opis_id"] for row in sample}
            verdicts = read_audit(_rows(review_dir / "audit.csv"), sample_ids)
        except ReviewError as error:
            raise CommandError(str(error)) from error

        summary = {"osm_snapshot": snapshot, **summarize(results, sample, verdicts)}
        columns = list(evidence[0])
        _write_csv(data_dir / LOCATIONS, location_rows(results), LOCATION_COLUMNS)
        _write_csv(review_dir / "stations.csv", evidence, columns)
        _write_csv(review_dir / "review.csv", review_rows(evidence), columns)
        _write_csv(review_dir / "audit_sample.csv", sample, columns)
        (review_dir / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")

        self.log(json.dumps(summary["location_precision"]))
        self.log(f"{summary['flagged_stations']} stations flagged for review.")
        self.log("Done.")

    def log(self, message: str) -> None:
        self.stdout.write(f"[{time.monotonic() - self.started:5.0f} s] {message}")


def _lines(path: Path) -> Iterator[str]:
    with path.open(encoding="utf-8") as handle:
        yield from handle


def _zipped_lines(data_dir: Path, archive: str, member: str) -> list[str]:
    with zipfile.ZipFile(data_dir / archive) as zipped:
        return zipped.read(member).decode("utf-8").splitlines()


def _rows(path: Path) -> list[dict[str, str]]:
    with path.open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def _write_csv(path: Path, rows: list[dict], columns: Sequence[str]) -> None:
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=columns, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
