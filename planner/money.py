"""What the fuel of a plan costs, in exact decimal arithmetic (ADR 0012, ADR 0028).

Fuel comes in miles of range as a float. It is converted to Decimal exactly (every float is a
finite binary fraction), turned into gallons and multiplied by the price, which keeps all eight
decimals of the price list. Each line of the plan is rounded to cents, half up, and the total is
the sum of the rounded lines, so the figures of a response always add up.
"""

from __future__ import annotations

from collections.abc import Sequence
from decimal import ROUND_HALF_UP, Decimal

from planner.refuelling import Candidate, Plan
from planner.vehicle import MILES_PER_GALLON

CENT = Decimal("0.01")


def gallons(miles: float) -> Decimal:
    return Decimal(miles) / MILES_PER_GALLON


def line_cost(miles: float, price: Decimal) -> Decimal:
    """The cost of `miles` of fuel at `price` per gallon, in USD rounded to cents."""
    return (gallons(miles) * price).quantize(CENT, rounding=ROUND_HALF_UP)


def total_cost(plan: Plan, candidates: Sequence[Candidate]) -> Decimal:
    """Every purchase and the start allowance, each rounded to cents, added up."""
    lines = [*plan.purchases]
    if plan.start_allowance is not None:
        lines.append(plan.start_allowance)
    return sum(
        (line_cost(line.miles, candidates[line.candidate].price) for line in lines),
        start=Decimal("0.00"),
    )
