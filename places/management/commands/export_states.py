"""Write data/contiguous_states.geojson from the OSM states layer (ADR 0025).

Offline: it reads the layer that `make osm-extract` exported from the pinned snapshot.
"""

from __future__ import annotations

import json
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from places.territory import contiguous_states

OUTPUT = "contiguous_states.geojson"


class Command(BaseCommand):
    help = "Simplify the contiguous states of the OSM extract and write them to data/."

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
        layer = osm_dir / f"{snapshot}.states.geojsonseq"
        if not layer.exists():
            raise CommandError(f"Run make osm-extract first. Missing: {layer}")
        with layer.open(encoding="utf-8") as lines:
            try:
                collection = contiguous_states(lines)
            except ValueError as error:
                raise CommandError(str(error)) from error

        # One feature per line, so a change to one state shows as one changed line.
        features = ",\n".join(
            json.dumps(feature, separators=(",", ":"))
            for feature in collection["features"]
        )
        output = data_dir / OUTPUT
        output.write_text(
            f'{{"type":"FeatureCollection","features":[\n{features}\n]}}\n',
            encoding="utf-8",
        )
        vertices = sum(
            len(ring)
            for feature in collection["features"]
            for polygon in feature["geometry"]["coordinates"]
            for ring in polygon
        )
        self.stdout.write(
            f"Wrote {output}: {len(collection['features'])} areas, {vertices} vertices."
        )
