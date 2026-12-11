"""Load the Gazetteer and the contiguous US area once per process, on first use (ADR 0025).

Not at import time: management commands such as `migrate` import every app and do not need them.
Each server worker pays the load on its first request that resolves a location.
"""

from __future__ import annotations

import functools
import io
import json
import zipfile
from pathlib import Path

from places.gazetteer import Gazetteer, read_gazetteer
from places.territory import Territory

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
GAZETTEER_ZIP = DATA_DIR / "gazetteer" / "2026_Gaz_place_national.zip"
GAZETTEER_MEMBER = "2026_Gaz_place_national.txt"
TERRITORY_FILE = DATA_DIR / "contiguous_states.geojson"


@functools.cache
def gazetteer() -> Gazetteer:
    with (
        zipfile.ZipFile(GAZETTEER_ZIP) as archive,
        archive.open(GAZETTEER_MEMBER) as member,
    ):
        return Gazetteer(read_gazetteer(io.TextIOWrapper(member, encoding="utf-8")))


@functools.cache
def territory() -> Territory:
    with TERRITORY_FILE.open(encoding="utf-8") as handle:
        return Territory(json.load(handle))
