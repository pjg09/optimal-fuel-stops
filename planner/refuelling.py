"""Where to buy fuel along a fixed route, and how much (ADR 0007, ADR 0008, ADR 0028, ADR 0029).

The route is a line from mile 0 to mile `length`. Candidates are the stations along it, ordered by
position, each with its price. Fuel is measured in miles of range, so the tank holds RANGE_MILES
and gallons are only computed for the response.

The state of the tank is kept as its horizon: the mile the fuel in the tank reaches. Buying fuel
moves the horizon forward and driving does not change it, so no rounding builds up along the way.

Three planners share the same start and the same checks:

- `optimal_plan`: the least fuel cost plus a cost per stop (ADR 0029). What the API uses.
- `free_stops_plan`: the least fuel cost when stops cost nothing (ADR 0007), by a simple rule.
  The tests use it to check `optimal_plan` with a stop cost of zero.
- `greedy_plan`: the usual heuristic, the baseline of the comparison (ADR 0028).

Plain Python with no Django imports.
"""

from __future__ import annotations

import itertools
import math
from bisect import bisect_right
from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Decimal

from planner.vehicle import MILES_PER_GALLON, RANGE_MILES

# With less fuel than it takes to reach the first station, the truck is assumed to have just
# enough to reach it, when it is this close to the start (ADR 0008, ADR 0028).
START_ALLOWANCE_MILES = 50.0

# What a stop costs besides the fuel, in USD: a quarter of an hour (an assumption) at the 2024
# operating cost of a truck without fuel, USD 71.57 per hour (ATRI, 2025 update, Table 9).
DEFAULT_STOP_COST = 18.0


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
    stop_cost: float = DEFAULT_STOP_COST,
) -> Plan:
    """The plan with the least fuel cost plus `stop_cost` USD for each stop (ADR 0029).

    Some cheapest plan stops only where it buys, and at each stop either fills the tank or buys
    just enough to reach the next stop. Any other amount could move to the cheaper of the two
    stops without adding one. So on arriving at a stop, the horizon of the tank is one of: the
    stop itself (empty), the horizon of the start, or the horizon of a full tank bought at an
    earlier station. The cheapest way to finish from each stop and arrival horizon is computed
    from the last station back to the first: dynamic programming over exact states, with no
    rounding of fuel levels.

    Costs inside are in miles of fuel times USD per gallon (ten times the dollars), so whole-mile
    routes with whole-dollar prices are computed exactly.
    """
    start_horizon, start_allowance = _start(
        length, candidates, start_fuel, tank, allowance
    )
    if start_horizon >= length:
        return Plan((), start_allowance)

    # At one position only the cheapest station matters: the others can never be better.
    stations = _cheapest_per_position(candidates)
    position = [candidates[k].position for k in stations]
    price = [float(candidates[k].price) for k in stations]
    per_stop = stop_cost * MILES_PER_GALLON
    reach = [
        bisect_right(position, p + tank) for p in position
    ]  # i reaches i+1 .. reach[i]-1

    # best[i][arrival] = (cost to finish from station i, next move), where arrival is "empty",
    # "start", or the index k of the station whose full tank the truck arrives with.
    best: list[dict] = [{} for _ in stations]
    for i in reversed(range(len(stations))):
        ahead = range(i + 1, reach[i])
        # Arriving empty at a next stop j costs p_j * price_i + best[j]["empty"] from here, minus
        # what the horizon already covers. Suffix minima give the best j beyond any horizon.
        suffix = [(math.inf, -1)] * (len(ahead) + 1)
        for t in reversed(range(len(ahead))):
            j = ahead[t]
            here = (position[j] * price[i] + best[j]["empty"][0], j)
            suffix[t] = min(here, suffix[t + 1], key=lambda option: option[0])
        after_filling = min(
            ((best[j][i][0], j) for j in ahead),
            key=lambda option: option[0],
            default=(math.inf, -1),
        )

        # The stations whose full tank reaches i: `reach` never decreases, so they are the last
        # ones before i. Derived from `reach` itself, so both directions agree on every float.
        arrivals: dict = {"empty": position[i]}
        for k in range(bisect_right(reach, i), i):
            arrivals[k] = position[k] + tank
        if position[i] <= start_horizon:
            arrivals["start"] = start_horizon

        for arrival, horizon in arrivals.items():
            options = []
            if length - position[i] <= tank:
                options.append(
                    (max(0.0, length - horizon) * price[i], ("finish", None))
                )
            t = bisect_right(position, horizon, i + 1, reach[i]) - (i + 1)
            cost, j = suffix[t]
            if j >= 0:
                options.append((cost - horizon * price[i], ("empty", j)))
            cost, j = after_filling
            if j >= 0:
                filling = (position[i] + tank - horizon) * price[i]
                options.append((filling + cost, ("fill", j)))
            cost, move = min(options, key=lambda option: option[0])
            best[i][arrival] = (cost + per_stop, move)

    first = min(
        range(bisect_right(position, start_horizon)), key=lambda i: best[i]["start"][0]
    )
    return Plan(
        _follow(best, stations, position, first, start_horizon, length, tank),
        start_allowance,
    )


def _follow(
    best: list[dict],
    stations: list[int],
    position: list[float],
    i: int,
    horizon: float,
    length: float,
    tank: float,
) -> tuple[Purchase, ...]:
    """The purchases of the cheapest plan, from its first stop to the destination."""
    purchases = []
    arrival: object = "start"
    while True:
        kind, j = best[i][arrival][1]
        if kind == "finish":
            target, next_arrival = length, None
        elif kind == "empty":
            target, next_arrival = position[j], "empty"
        else:
            target, next_arrival = position[i] + tank, i
        if target > horizon:
            purchases.append(Purchase(stations[i], target - horizon))
            horizon = target
        if kind == "finish":
            return tuple(purchases)
        i, arrival = j, next_arrival


def _cheapest_per_position(candidates: Sequence[Candidate]) -> list[int]:
    """Indices of the cheapest candidate at each position, in route order.

    On a tie the later one is kept, as `_cheapest` does for the start allowance.
    """
    by_position: dict[float, int] = {}
    for k, candidate in enumerate(candidates):
        kept = by_position.get(candidate.position)
        if (
            kept is None or candidate.price <= candidates[kept].price
        ):  # later wins a tie
            by_position[candidate.position] = k
    return list(by_position.values())


def free_stops_plan(
    length: float,
    candidates: Sequence[Candidate],
    start_fuel: float = 0.0,
    tank: float = RANGE_MILES,
    allowance: float = START_ALLOWANCE_MILES,
) -> Plan:
    """The least fuel cost when stops cost nothing (ADR 0007), by one rule at each stop:

    1. If a cheaper station is within a full tank, buy just enough to reach the nearest one, and
       go there.
    2. Otherwise, if the destination is within a full tank, buy just enough to reach it.
    3. Otherwise, fill the tank, and go to the cheapest station within reach (the farthest of
       them on a tie, for fewer stops).
    """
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
