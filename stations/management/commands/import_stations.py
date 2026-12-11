"""Load the price list and the station locations into the stations table (ADR 0022, ADR 0023).

Runs on every server start, from docker/entrypoint.sh. It replaces the whole table inside one
transaction, so running it again is safe, and a failure leaves the previous contents in place.
A station without a location (ADR 0023) is left out and counted.
"""

from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from stations.locations import LocationsError, read_locations
from stations.models import Station
from stations.normalization import PriceListError, read_price_list

DEFAULT_PRICE_LIST = settings.BASE_DIR / "data" / "fuel-prices-for-be-assessment.csv"
DEFAULT_LOCATIONS = settings.BASE_DIR / "data" / "station_locations.csv"


class Command(BaseCommand):
    help = (
        "Replace the stations table with the normalized price list and its locations."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "--price-list",
            type=Path,
            default=DEFAULT_PRICE_LIST,
            help="CSV file with the price list (default: the committed one).",
        )
        parser.add_argument(
            "--locations",
            type=Path,
            default=DEFAULT_LOCATIONS,
            help="CSV file written by locate_stations (default: the committed one).",
        )

    def handle(self, *args, price_list: Path, locations: Path, **options) -> None:
        try:
            stations = read_price_list(price_list)
        except (OSError, PriceListError) as error:
            raise CommandError(f"Cannot import {price_list}: {error}") from error
        try:
            located = read_locations(locations)
        except (OSError, LocationsError) as error:
            raise CommandError(f"Cannot import {locations}: {error}") from error
        unknown = located.keys() - {station.opis_id for station in stations}
        if unknown:
            raise CommandError(
                f"{locations.name} has OPIS IDs that are not in the price list: "
                f"{', '.join(map(str, sorted(unknown)))}"
            )

        rows = [
            Station(
                opis_id=station.opis_id,
                name=station.name,
                address=station.address,
                city=station.city,
                state=station.state,
                price=station.price,
                latitude=located[station.opis_id].lat,
                longitude=located[station.opis_id].lon,
                location_precision=located[station.opis_id].precision.value,
            )
            for station in stations
            if station.opis_id in located
        ]
        with transaction.atomic():
            Station.objects.all().delete()
            # batch_size keeps each INSERT far below PostgreSQL's limit of 65,535 parameters.
            Station.objects.bulk_create(rows, batch_size=1000)
        skipped = len(stations) - len(rows)
        self.stdout.write(
            f"Imported {len(rows)} stations from {price_list.name}"
            f" ({skipped} without a location left out)."
        )
