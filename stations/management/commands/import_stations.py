"""Load the price list into the stations table (ADR 0003, ADR 0022).

Runs on every server start, from docker/entrypoint.sh. It replaces the whole table inside one
transaction, so running it again is safe, and a failure leaves the previous contents in place.
"""

from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from stations.models import Station
from stations.normalization import PriceListError, read_price_list

DEFAULT_PRICE_LIST = settings.BASE_DIR / "data" / "fuel-prices-for-be-assessment.csv"


class Command(BaseCommand):
    help = "Replace the stations table with the normalized price list."

    def add_arguments(self, parser):
        parser.add_argument(
            "--price-list",
            type=Path,
            default=DEFAULT_PRICE_LIST,
            help="CSV file with the price list (default: the committed one).",
        )

    def handle(self, *args, price_list: Path, **options) -> None:
        try:
            stations = read_price_list(price_list)
        except (OSError, PriceListError) as error:
            raise CommandError(f"Cannot import {price_list}: {error}") from error

        with transaction.atomic():
            Station.objects.all().delete()
            Station.objects.bulk_create(
                (
                    Station(
                        opis_id=station.opis_id,
                        name=station.name,
                        address=station.address,
                        city=station.city,
                        state=station.state,
                        price=station.price,
                    )
                    for station in stations
                ),
                # Keeps each INSERT far below PostgreSQL's limit of 65,535 parameters.
                batch_size=1000,
            )
        self.stdout.write(f"Imported {len(stations)} stations from {price_list.name}.")
