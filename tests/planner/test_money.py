"""Money: exact decimals, cents rounded half up, totals that add up (ADR 0012, ADR 0028)."""

from decimal import Decimal

import pytest

from planner.money import gallons, line_cost, total_cost
from planner.refuelling import Candidate, Plan, Purchase


def test_fuel_in_miles_becomes_gallons_at_ten_miles_per_gallon():
    assert gallons(125.0) == Decimal("12.5")


def test_a_float_is_converted_exactly():
    # 0.1 is not exact in binary: the conversion keeps its true value, not "0.1".
    assert gallons(0.1) == Decimal.from_float(0.1) / 10
    assert gallons(0.1) != Decimal("0.01")


@pytest.mark.parametrize(
    ("miles", "price", "cost"),
    [
        (100.0, Decimal("3.12345678"), Decimal("31.23")),  # 31.2345678
        (10.0, Decimal("3.125"), Decimal("3.13")),  # half a cent goes up
        (10.0, Decimal("3.12499999"), Decimal("3.12")),
        (0.0, Decimal("3.5"), Decimal("0.00")),
    ],
)
def test_each_line_is_rounded_to_cents_half_up(miles, price, cost):
    assert line_cost(miles, price) == cost


def test_the_total_is_the_sum_of_the_rounded_lines():
    candidates = [Candidate(0.0, Decimal("3.125")), Candidate(10.0, Decimal("3.125"))]
    plan = Plan(
        (Purchase(0, 10.0), Purchase(1, 10.0)), start_allowance=Purchase(0, 10.0)
    )

    # Three lines of 3.125 each round to 3.13: 9.39, where the unrounded 9.375 gives 9.38.
    assert total_cost(plan, candidates) == Decimal("9.39")


def test_a_plan_without_purchases_costs_nothing():
    assert total_cost(Plan(()), []) == Decimal("0.00")
