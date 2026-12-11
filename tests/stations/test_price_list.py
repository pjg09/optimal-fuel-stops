"""The committed price list after normalization: the figures of docs/dataset.md and ADR 0003."""

import hashlib
from decimal import Decimal
from pathlib import Path

import pytest

from stations.normalization import CANADIAN_PROVINCES, read_price_list

PRICE_LIST = (
    Path(__file__).resolve().parents[2] / "data" / "fuel-prices-for-be-assessment.csv"
)


@pytest.fixture(scope="module")
def stations():
    return {station.opis_id: station for station in read_price_list(PRICE_LIST)}


def test_the_file_is_the_one_received_unmodified():
    digest = hashlib.sha256(PRICE_LIST.read_bytes()).hexdigest()

    assert digest == "c704371f141ded9c54df6c32d488a0ba2ceb589f88c936c967daa5330e0cd241"


def test_it_has_6626_us_stations_in_48_states(stations):
    states = {station.state for station in stations.values()}

    assert len(stations) == 6626
    assert len(states) == 48
    assert states.isdisjoint(CANADIAN_PROVINCES | {"AK", "HI", "DC"})


def test_city_and_state_pairs_match_the_dataset_notes(stations):
    pairs = {(station.city.upper(), station.state) for station in stations.values()}

    assert len(pairs) == 3808


def test_id_65092_gets_the_lowest_of_its_four_prices(stations):
    # Its rows list 3.579, 3.759, 4.099 and 3.199: the largest spread in the file (USD 0.90).
    assert stations[65092].price == Decimal("3.199")


def test_id_203_takes_the_name_of_its_cheaper_second_row(stations):
    # Rows: "PILOT TRAVEL CENTER #31" at 3.829, then "PILOT TRAVEL CENTERS #31" at 3.799.
    assert (stations[203].name, stations[203].price) == (
        "PILOT TRAVEL CENTERS #31",
        Decimal("3.799"),
    )


def test_id_20_keeps_the_first_name_on_a_price_tie(stations):
    # Rows: "PILOT TRAVEL CENTER #1243" and "PILOT #1243", both at 3.899.
    assert stations[20].name == "PILOT TRAVEL CENTER #1243"
