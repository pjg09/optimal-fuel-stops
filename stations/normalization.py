"""Turn the price list into one record per US station (ADR 0003).

Plain Python with no Django imports, so the rules can be tested without a database. The
import_stations command does the database work.

The rules:

- Rows in Canada are excluded. Any other state that is not in the contiguous US is an error.
- Every text field is stripped of surrounding whitespace.
- One station per OPIS ID, priced at the lowest Retail Price among its rows and named after
  the row that carries that price. On a tie, the first row in file order wins.
- Different OPIS IDs stay different stations, even when they share an address.

Any row that breaks the expected shape stops the whole import with its line number: a
half-imported price list would give wrong answers without anyone noticing.
"""

from __future__ import annotations

import csv
from collections.abc import Iterable
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from pathlib import Path

CANADIAN_PROVINCES = frozenset(
    {"AB", "BC", "MB", "NB", "NL", "NS", "NT", "NU", "ON", "PE", "QC", "SK", "YT"}
)

# The 48 contiguous states and DC. Alaska and Hawaii are out of scope (ADR 0006).
CONTIGUOUS_US = frozenset(
    {
        "AL",
        "AR",
        "AZ",
        "CA",
        "CO",
        "CT",
        "DC",
        "DE",
        "FL",
        "GA",
        "IA",
        "ID",
        "IL",
        "IN",
        "KS",
        "KY",
        "LA",
        "MA",
        "MD",
        "ME",
        "MI",
        "MN",
        "MO",
        "MS",
        "MT",
        "NC",
        "ND",
        "NE",
        "NH",
        "NJ",
        "NM",
        "NV",
        "NY",
        "OH",
        "OK",
        "OR",
        "PA",
        "RI",
        "SC",
        "SD",
        "TN",
        "TX",
        "UT",
        "VA",
        "VT",
        "WA",
        "WI",
        "WV",
        "WY",
    }
)

COLUMNS = (
    "OPIS Truckstop ID",
    "Truckstop Name",
    "Address",
    "City",
    "State",
    "Rack ID",
    "Retail Price",
)


class PriceListError(ValueError):
    """The price list does not have the shape the normalization rules expect."""


@dataclass(frozen=True)
class Station:
    opis_id: int
    name: str
    address: str
    city: str
    state: str
    price: Decimal  # USD per gallon, exactly as written in the file


def read_price_list(path: Path) -> list[Station]:
    """Read and normalize the price list file at `path`."""
    with path.open(newline="", encoding="utf-8") as handle:
        return normalize(handle)


def normalize(lines: Iterable[str]) -> list[Station]:
    """Normalize the CSV text in `lines` (with its header row). Sorted by OPIS ID."""
    reader = csv.DictReader(lines)
    missing = [column for column in COLUMNS if column not in (reader.fieldnames or ())]
    if missing:
        raise PriceListError(f"missing columns: {', '.join(missing)}")

    stations: dict[int, Station] = {}
    for row in reader:
        station = _parse_row(row, reader.line_num)
        if station is None:
            continue
        current = stations.get(station.opis_id)
        if current is None:
            stations[station.opis_id] = station
            continue
        if _place(current) != _place(station):
            # ADR 0003 relies on every row of an ID being the same physical station.
            raise PriceListError(
                f"line {reader.line_num}: OPIS ID {station.opis_id} has a different "
                "address, city or state than in its earlier rows"
            )
        # Strictly lower: on a tie, the row seen first keeps its name.
        if station.price < current.price:
            stations[station.opis_id] = station
    return sorted(stations.values(), key=lambda station: station.opis_id)


def _parse_row(row: dict, line: int) -> Station | None:
    """Build the station of one row, or None for a Canadian row."""
    # DictReader keeps extra fields under the key None and fills missing ones with None. Both
    # mean a broken row, for example an address with a comma and no quotes around it.
    if None in row or None in row.values():
        raise PriceListError(
            f"line {line}: the number of fields does not match the header"
        )
    fields = {column: row[column].strip() for column in COLUMNS}
    state = fields["State"]
    if state in CANADIAN_PROVINCES:
        return None
    if state not in CONTIGUOUS_US:
        raise PriceListError(f"line {line}: {state!r} is not a contiguous US state")
    for column in ("Truckstop Name", "Address", "City"):
        if not fields[column]:
            raise PriceListError(f"line {line}: empty {column}")
    # isdecimal(), not isdigit(): it accepts exactly the digits int() accepts.
    if not fields["OPIS Truckstop ID"].isdecimal():
        raise PriceListError(
            f"line {line}: OPIS ID {fields['OPIS Truckstop ID']!r} is not a number"
        )
    return Station(
        opis_id=int(fields["OPIS Truckstop ID"]),
        name=fields["Truckstop Name"],
        address=fields["Address"],
        city=fields["City"],
        state=state,
        price=_parse_price(fields["Retail Price"], line),
    )


def _parse_price(text: str, line: int) -> Decimal:
    try:
        price = Decimal(text)
    except InvalidOperation:
        raise PriceListError(f"line {line}: price {text!r} is not a number") from None
    # is_finite() first: NaN and Infinity parse as Decimal, and NaN cannot be compared.
    if not price.is_finite() or price <= 0:
        raise PriceListError(f"line {line}: price {text!r} is not a positive amount")
    return price


def _place(station: Station) -> tuple[str, str, str]:
    return station.address, station.city, station.state
