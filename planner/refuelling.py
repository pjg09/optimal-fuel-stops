"""Where to buy fuel along a fixed route, and how much (ADR 0007, ADR 0008, ADR 0028).

The route is a line from mile 0 to mile `length`. Candidates are the stations along it, ordered by
position, each with its price. Fuel is measured in miles of range, so the tank holds RANGE_MILES
and gallons are only computed for the response.

The state of the tank is kept as its horizon: the mile the fuel in the tank reaches. Buying fuel
moves the horizon forward and driving does not change it, so no rounding builds up along the way.

The optimal plan follows one rule at each station where the truck stops:

1. If a cheaper station is within a full tank, buy just enough to reach the nearest one, and go
   there.
2. Otherwise, if the destination is within a full tank, buy just enough to reach it.
3. Otherwise, fill the tank, and go to the cheapest station within reach (the farthest of them
   on a tie, for fewer stops).

Rule 1 never pays more than needed for fuel a cheaper station could sell later; rule 3 buys as
much as possible where it is cheapest within reach. The tests check the result against an
exhaustive search on small routes. The greedy plan, kept as a baseline, skips rule 1.

Plain Python with no Django imports.
"""

from __future__ import annotations

import itertools
from bisect import bisect_right
from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Decimal

from planner.vehicle import RANGE_MILES

# With less fuel than it takes to reach the first station, the truck is assumed to have just
# enough to reach it, when it is this close to the start (ADR 0008, ADR 0028).
START_ALLOWANCE_MILES = 50.0


@dataclass(frozen=True)
class Candidate:
    position: float  # miles from the start of the route
    price: Decimal  # USD per gallon


@dataclass(frozen=True)
class Purchase:
    candidate: int  # index into the candidates
    miles: float  # fuel bought, in miles of range


@dataclass(frozen=True)
class Plan:
    purchases: tuple[Purchase, ...]
    # Fuel assumed in the tank to reach the first station, billed at the cheapest candidate at
    # that position (several stations often share an exit). None when the start fuel is enough.
    start_allowance: Purchase | None = None


class NoFeasiblePlan(Exception):
    """No plan reaches the destination. The message is meant for the caller (422, ADR 0011)."""

    def __init__(self, gap_start: float, gap_end: float, message: str) -> None:
        super().__init__(message)
        self.gap_start, self.gap_end = gap_start, gap_end


def optimal_plan(
    length: float,
    candidates: Sequence[Candidate],
    start_fuel: float = 0.0,
    tank: float = RANGE_MILES,
    allowance: float = START_ALLOWANCE_MILES,
) -> Plan:
    """The cheapest plan from mile 0 to `length`, starting with `start_fuel` miles of fuel."""
    horizon, start_allowance = _start(length, candidates, start_fuel, tank, allowance)
    positions = [candidate.position for candidate in candidates]
    purchases: list[Purchase] = []
    # Rule 1 moves on to a cheaper station at the same position at no cost.
    i = None if horizon >= length else 0
    while i is not None:
        here = candidates[i]
        ahead = _within_reach(positions, i, tank)
        cheaper = next((j for j in ahead if candidates[j].price < here.price), None)
        if cheaper is not None:
            target, i_next = candidates[cheaper].position, cheaper
        elif length - here.position <= tank:
            target, i_next = length, None
        else:
            target, i_next = here.position + tank, _cheapest(candidates, ahead)
        horizon = _buy_up_to(purchases, i, horizon, target)
        i = i_next
    return Plan(tuple(purchases), start_allowance)


def greedy_plan(
    length: float,
    candidates: Sequence[Candidate],
    start_fuel: float = 0.0,
    tank: float = RANGE_MILES,
    allowance: float = START_ALLOWANCE_MILES,
) -> Plan:
    """The usual heuristic: stop at the cheapest station within reach and fill the tank.

    It buys just enough on the last stop, so it never pays for fuel left at the destination.
    """
    horizon, start_allowance = _start(length, candidates, start_fuel, tank, allowance)
    positions = [candidate.position for candidate in candidates]
    purchases: list[Purchase] = []
    i = None
    if horizon < length:
        i = _cheapest(candidates, range(bisect_right(positions, horizon)))
    while i is not None:
        here = candidates[i]
        if length - here.position <= tank:
            target, i_next = length, None
        else:
            ahead = _within_reach(positions, i, tank)
            target, i_next = here.position + tank, _cheapest(candidates, ahead)
        horizon = _buy_up_to(purchases, i, horizon, target)
        i = i_next
    return Plan(tuple(purchases), start_allowance)


def _start(
    length: float,
    candidates: Sequence[Candidate],
    start_fuel: float,
    tank: float,
    allowance: float,
) -> tuple[float, Purchase | None]:
    """The horizon of the tank at the start, and the start allowance if one is needed.

    Raises NoFeasiblePlan when some stretch of the route is longer than a tank, or when the first
    station is beyond both the start fuel and the allowance.
    """
    _check(length, candidates, start_fuel, tank, allowance)
    if start_fuel >= length:
        return start_fuel, None
    if not candidates:
        raise NoFeasiblePlan(
            0.0,
            length,
            "There is no fuel station along the route to reach the destination.",
        )
    first = candidates[0].position
    if first > max(start_fuel, allowance):
        raise NoFeasiblePlan(
            0.0,
            first,
            f"The first fuel station along the route is at mile {first:.1f}, more than "
            f"{allowance:g} miles from the start. Give the fuel in the tank at the start.",
        )
    stops = [candidate.position for candidate in candidates] + [length]
    for here, there in itertools.pairwise(stops):
        if there - here > tank:
            raise NoFeasiblePlan(
                here,
                there,
                f"No fuel station within reach between mile {here:.1f} and mile {there:.1f}.",
            )
    if start_fuel >= first:
        return start_fuel, None
    at_first = [i for i, c in enumerate(candidates) if c.position == first]
    return first, Purchase(_cheapest(candidates, at_first), first - start_fuel)


def _check(
    length: float,
    candidates: Sequence[Candidate],
    start_fuel: float,
    tank: float,
    allowance: float,
) -> None:
    """Reject inputs that only a bug in the caller could produce."""
    if not 0 <= start_fuel <= tank:
        raise ValueError(f"the start fuel must be between 0 and {tank:g} miles")
    if not 0 <= allowance <= tank:
        raise ValueError(f"the start allowance must be between 0 and {tank:g} miles")
    positions = [candidate.position for candidate in candidates]
    if any(not 0 <= p <= length for p in positions):
        raise ValueError("every candidate must lie on the route")
    if positions != sorted(positions):
        raise ValueError("the candidates must be ordered by position")


def _within_reach(positions: list[float], i: int, tank: float) -> range:
    """Indices of the candidates after `i` that a full tank bought at `i` reaches."""
    return range(i + 1, bisect_right(positions, positions[i] + tank))


def _cheapest(candidates: Sequence[Candidate], indices: Sequence[int]) -> int:
    """The cheapest of `indices`, the farthest one on a tie."""
    return min(indices, key=lambda j: (candidates[j].price, -j))


def _buy_up_to(
    purchases: list[Purchase], i: int, horizon: float, target: float
) -> float:
    """Buy at candidate `i` the fuel to reach mile `target`, if the tank does not already."""
    if target > horizon:
        purchases.append(Purchase(i, target - horizon))
        return target
    return horizon
