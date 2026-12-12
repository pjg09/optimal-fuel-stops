"""The refuelling plans against an exhaustive search, and against each other.

ADR 0007, ADR 0008, ADR 0028, ADR 0029. Small routes with whole-mile positions, whole-dollar prices
and whole-dollar stop costs make every cost exact, so plans are compared with the search for
equality, not approximately.
"""

import itertools
import math
from collections import defaultdict
from decimal import Decimal

import pytest
from hypothesis import example, given, settings
from hypothesis import strategies as st

from planner.money import total_cost
from planner.refuelling import (
    Candidate,
    NoFeasiblePlan,
    Plan,
    Purchase,
    free_stops_plan,
    greedy_plan,
    optimal_plan,
)
from planner.vehicle import MILES_PER_GALLON

PLANNERS = [optimal_plan, free_stops_plan, greedy_plan]


def stations(*pairs) -> list[Candidate]:
    return [
        Candidate(float(position), Decimal(str(price))) for position, price in pairs
    ]


def raw_cost(plan: Plan, candidates) -> Decimal:
    """Miles of fuel times price, unrounded: exact for whole-mile purchases."""
    lines = [*plan.purchases, *([plan.start_allowance] if plan.start_allowance else [])]
    return sum(
        (Decimal(line.miles) * candidates[line.candidate].price for line in lines),
        Decimal(0),
    )


def objective(plan: Plan, candidates, stop_cost) -> Decimal:
    """What optimal_plan minimises, in the same units as raw_cost."""
    return raw_cost(plan, candidates) + len(plan.purchases) * Decimal(
        stop_cost * MILES_PER_GALLON
    )


def search(length, candidates, start_fuel, tank, allowance, stop_cost=0):
    """The least objective by trying every whole amount of fuel at every station, or None.

    Dynamic programming over (station, fuel in the tank), paying `stop_cost` wherever it buys.
    With whole-mile positions, tank and start fuel, some cheapest plan buys whole miles: for a
    given set of stops, the constraints only bound sums of purchases by whole numbers. The start
    follows ADR 0028: with too little fuel for the first station, the truck has just enough to
    reach it if it is within the allowance, billed at the cheapest price at that position.
    """
    if start_fuel >= length:
        return Decimal(0)
    if not candidates or candidates[0].position > max(start_fuel, allowance):
        return None
    first = candidates[0].position
    extra = max(0, int(first - start_fuel))
    first_price = min(c.price for c in candidates if c.position == first)
    per_stop = Decimal(stop_cost * MILES_PER_GALLON)
    costs = {int(max(start_fuel, first)): Decimal(0)}  # fuel: cheapest cost so far
    here = 0
    for candidate in candidates:
        step = int(candidate.position) - here
        here = int(candidate.position)
        arrived = {fuel - step: cost for fuel, cost in costs.items() if fuel >= step}
        costs = {}
        for fuel, cost in arrived.items():
            for buy in range(int(tank) - fuel + 1):
                total = cost + buy * candidate.price + (per_stop if buy else 0)
                if total < costs.get(fuel + buy, math.inf):
                    costs[fuel + buy] = total
    finishing = [cost for fuel, cost in costs.items() if fuel >= int(length) - here]
    return min(finishing) + extra * first_price if finishing else None


@st.composite
def small_routes(draw, whole=True):
    tank = draw(st.integers(1, 12))
    length = draw(st.integers(0, 3 * tank))
    if whole:
        positions = draw(st.lists(st.integers(0, length), max_size=9))
    else:
        positions = draw(st.lists(st.floats(0, length), max_size=9))
    prices = draw(
        st.lists(st.integers(1, 5), min_size=len(positions), max_size=len(positions))
    )
    candidates = [
        Candidate(float(p), Decimal(c))
        for p, c in zip(sorted(positions), prices, strict=True)
    ]
    start_fuel = draw(st.integers(0, tank))
    allowance = draw(st.integers(0, tank))
    return float(length), candidates, float(start_fuel), float(tank), float(allowance)


@st.composite
def dense_routes(draw, whole=True):
    """Routes whose stations are never more than a tank apart, so most have a plan to compare."""
    tank = draw(st.integers(1, 12))
    step = st.integers(0, tank) if whole else st.floats(0, tank)
    steps = draw(st.lists(step, min_size=1, max_size=9))
    positions = list(itertools.accumulate(steps))
    length = positions[-1] + draw(st.integers(0, tank))
    prices = draw(st.lists(st.integers(1, 5), min_size=len(steps), max_size=len(steps)))
    candidates = [
        Candidate(float(p), Decimal(c)) for p, c in zip(positions, prices, strict=True)
    ]
    start_fuel = draw(st.integers(0, tank))
    allowance = draw(st.integers(0, tank))
    return float(length), candidates, float(start_fuel), float(tank), float(allowance)


whole_routes = st.one_of(small_routes(), dense_routes())
float_routes = st.one_of(small_routes(whole=False), dense_routes(whole=False))
stop_costs = st.sampled_from([0, 1, 2, 5])


def run(plan_function, route, **options):
    length, candidates, start_fuel, tank, allowance = route
    return plan_function(
        length, candidates, start_fuel, tank=tank, allowance=allowance, **options
    )


@settings(max_examples=1000)
@given(whole_routes, stop_costs)
# Buying one mile to reach a station one mile on costs a stop: one stop is cheaper.
@example((10.0, stations((0, 3), (1, 2)), 0.0, 10.0, 0.0), 1)
def test_the_optimum_matches_the_exhaustive_search(route, stop_cost):
    expected = search(*route, stop_cost=stop_cost)
    try:
        plan = run(optimal_plan, route, stop_cost=stop_cost)
    except NoFeasiblePlan:
        assert expected is None
    else:
        assert objective(plan, route[1], stop_cost) == expected


@settings(max_examples=500)
@given(whole_routes)
# Two stations at the same exit, the cheaper one second, reached with the start allowance.
@example((10.0, stations((3, 4), (3, 2), (8, 5)), 0.0, 6.0, 4.0))
def test_the_free_stops_rule_matches_the_exhaustive_search(route):
    expected = search(*route)
    try:
        plan = run(free_stops_plan, route)
    except NoFeasiblePlan:
        assert expected is None
    else:
        assert raw_cost(plan, route[1]) == expected


@settings(max_examples=300)
@given(float_routes)
def test_with_free_stops_the_optimum_costs_what_the_rule_does(route):
    try:
        rule = run(free_stops_plan, route)
    except NoFeasiblePlan:
        return
    optimum = run(optimal_plan, route, stop_cost=0)
    assert raw_cost(optimum, route[1]) == pytest.approx(raw_cost(rule, route[1]))


EPSILON = 1e-9


def assert_feasible(route, plan: Plan):
    """Drive the route: the tank never runs dry and never holds more than it can."""
    length, candidates, start_fuel, tank, _ = route
    bought = defaultdict(float)
    for purchase in plan.purchases:
        assert purchase.miles > 0
        bought[purchase.candidate] += purchase.miles
    stops = [purchase.candidate for purchase in plan.purchases]
    assert stops == sorted(set(stops))
    fuel = start_fuel + (plan.start_allowance.miles if plan.start_allowance else 0.0)
    here = 0.0
    for i, candidate in enumerate(candidates):
        fuel -= candidate.position - here
        here = candidate.position
        assert fuel >= -EPSILON
        fuel += bought[i]
        assert fuel <= tank + EPSILON
    assert fuel - (length - here) >= -EPSILON


@settings(max_examples=500)
@given(float_routes, st.sampled_from(PLANNERS))
def test_every_plan_reaches_the_destination_within_the_tank(route, plan_function):
    try:
        plan = run(plan_function, route)
    except NoFeasiblePlan:
        return
    assert_feasible(route, plan)


@settings(max_examples=500)
@given(whole_routes, stop_costs)
def test_the_optimum_is_never_worse_than_the_greedy_plan(route, stop_cost):
    candidates = route[1]
    try:
        greedy = run(greedy_plan, route)
    except NoFeasiblePlan:
        for plan_function in (optimal_plan, free_stops_plan):
            with pytest.raises(NoFeasiblePlan):
                run(plan_function, route)
        return
    optimum = run(optimal_plan, route, stop_cost=stop_cost)
    rule = run(free_stops_plan, route)
    assert objective(optimum, candidates, stop_cost) <= objective(
        greedy, candidates, stop_cost
    )
    assert raw_cost(rule, candidates) <= raw_cost(greedy, candidates)


@settings(max_examples=500)
@given(whole_routes, stop_costs, stop_costs)
def test_a_dearer_stop_never_adds_stops_nor_saves_fuel(route, cost_a, cost_b):
    low, high = sorted((cost_a, cost_b))
    try:
        cheap_stops = run(optimal_plan, route, stop_cost=low)
    except NoFeasiblePlan:
        return
    dear_stops = run(optimal_plan, route, stop_cost=high)
    assert len(dear_stops.purchases) <= len(cheap_stops.purchases)
    assert raw_cost(dear_stops, route[1]) >= raw_cost(cheap_stops, route[1])


@settings(max_examples=300)
@given(whole_routes, st.sampled_from(PLANNERS))
def test_no_plan_is_cheaper_than_the_cheapest_price_for_every_mile(
    route, plan_function
):
    length, candidates, start_fuel, *_ = route
    try:
        plan = run(plan_function, route)
    except NoFeasiblePlan:
        return
    if start_fuel < length:
        cheapest = min(candidate.price for candidate in candidates)
        assert raw_cost(plan, candidates) >= Decimal(length - start_fuel) * cheapest


@settings(max_examples=300)
@given(float_routes)
def test_a_reported_gap_really_has_no_station(route):
    length, candidates, start_fuel, tank, allowance = route
    try:
        run(optimal_plan, route)
    except NoFeasiblePlan as error:
        inside = [c for c in candidates if error.gap_start < c.position < error.gap_end]
        assert inside == []
        if not candidates:
            assert (error.gap_start, error.gap_end) == (0, length)
            assert start_fuel < length
        elif error.gap_start == 0 and error.gap_end == candidates[0].position:
            assert error.gap_end > max(start_fuel, allowance)
        else:
            assert error.gap_end - error.gap_start > tank


# Examples, in miles with the real tank of 500 miles (50 gallons at 10 miles per gallon).


def test_the_example_of_adr_0007():
    # A station at USD 4.00 at the start, one at USD 3.00 at mile 100, destination at mile 400.
    candidates = stations((0, "4.00"), (100, "3.00"))

    rule = free_stops_plan(400, candidates)
    greedy = greedy_plan(400, candidates)

    assert rule == Plan((Purchase(0, 100.0), Purchase(1, 300.0)))
    assert total_cost(rule, candidates) == Decimal("130.00")
    assert greedy == Plan((Purchase(0, 400.0),))
    assert total_cost(greedy, candidates) == Decimal("160.00")
    # Saving USD 30 is worth a second stop at the default USD 18.
    assert optimal_plan(400, candidates) == rule


def test_a_tiny_top_up_is_not_worth_a_stop():
    # One mile to reach a station ten cents cheaper: the free rule stops twice.
    candidates = stations((0, "3.10"), (1, "3.00"))

    assert free_stops_plan(400, candidates) == Plan(
        (Purchase(0, 1.0), Purchase(1, 399.0))
    )
    assert optimal_plan(400, candidates, stop_cost=0) == free_stops_plan(
        400, candidates
    )
    plan = optimal_plan(400, candidates, stop_cost=20)
    assert plan == Plan((Purchase(0, 400.0),))
    assert total_cost(plan, candidates) == Decimal("124.00")


def test_only_the_cheapest_station_of_an_exit_is_used():
    assert optimal_plan(400, stations((0, 4), (0, 3))) == Plan((Purchase(1, 400.0),))
    assert optimal_plan(400, stations((0, 3), (0, 3))) == Plan((Purchase(1, 400.0),))


def test_a_stop_where_the_tank_is_already_full_buys_nothing():
    # A full tank at a station at mile 0: with free stops, stopping there buys nothing.
    plan = optimal_plan(800, stations((0, 3), (400, 3)), start_fuel=500, stop_cost=0)

    assert plan == Plan((Purchase(1, 300.0),))


def test_a_full_enough_tank_needs_no_stop():
    for plan_function in PLANNERS:
        assert plan_function(450, stations((10, 3)), start_fuel=450) == Plan(())


def test_an_empty_tank_reaches_the_first_station_on_the_allowance():
    candidates = stations((30, "3.50"), (300, "3.00"))

    plan = optimal_plan(600, candidates)

    assert plan.start_allowance == Purchase(0, 30.0)
    assert plan.purchases == (Purchase(0, 270.0), Purchase(1, 300.0))
    # 3 gallons at 3.50 to get there, 27 at 3.50, 30 at 3.00.
    assert total_cost(plan, candidates) == Decimal("10.50") + Decimal(
        "94.50"
    ) + Decimal("90.00")


@pytest.mark.parametrize("plan_function", PLANNERS)
def test_the_allowance_is_billed_at_the_cheapest_station_of_the_first_exit(
    plan_function,
):
    candidates = stations((30, "3.50"), (30, "3.10"), (300, "3.00"))

    plan = plan_function(600, candidates)

    assert plan.start_allowance == Purchase(1, 30.0)
    assert plan.purchases[0].candidate == 1


def test_enough_start_fuel_for_the_first_station_needs_no_allowance():
    plan = free_stops_plan(600, stations((30, 3), (300, 3)), start_fuel=40)

    # It arrives at mile 30 with 10 miles left, fills up, and buys the last 70 at mile 300.
    assert plan.start_allowance is None
    assert plan.purchases == (Purchase(0, 490.0), Purchase(1, 70.0))


def test_a_first_station_beyond_the_allowance_is_reported():
    with pytest.raises(
        NoFeasiblePlan, match="at mile 60.0, more than 50 miles"
    ) as error:
        optimal_plan(400, stations((60, 3)))
    assert (error.value.gap_start, error.value.gap_end) == (0.0, 60.0)


def test_start_fuel_can_reach_a_first_station_beyond_the_allowance():
    plan = optimal_plan(400, stations((60, 3)), start_fuel=100)

    assert plan == Plan((Purchase(0, 300.0),))


WITHIN_REACH = "No fuel station within reach between mile 0.0 and mile 600.0."
NO_STATION = "There is no fuel station along the route to reach the destination."


@pytest.mark.parametrize(
    ("length", "pairs", "gap", "message"),
    [
        (700, [(0, 3), (600, 3)], (0.0, 600.0), WITHIN_REACH),  # between two stations
        (600, [(0, 3)], (0.0, 600.0), WITHIN_REACH),  # last station to the destination
        (300, [], (0.0, 300.0), NO_STATION),  # no station at all
    ],
)
def test_a_stretch_longer_than_a_tank_is_reported(length, pairs, gap, message):
    with pytest.raises(NoFeasiblePlan) as error:
        optimal_plan(length, stations(*pairs))
    assert (error.value.gap_start, error.value.gap_end) == gap
    assert str(error.value) == message


def test_on_equal_prices_the_free_rule_goes_to_the_farthest_station():
    plan = free_stops_plan(900, stations((0, 3), (100, 3), (400, 3)))

    assert plan == Plan((Purchase(0, 500.0), Purchase(2, 400.0)))


def test_a_cheaper_station_at_the_same_exit_is_used_by_the_free_rule():
    plan = free_stops_plan(400, stations((0, 4), (0, 3)))

    assert plan == Plan((Purchase(1, 400.0),))


def test_fuel_already_in_the_tank_is_used_before_buying():
    # 200 miles in the tank: nothing is bought at the dear station at mile 10.
    for plan_function in (optimal_plan, free_stops_plan):
        plan = plan_function(600, stations((10, 5), (150, 3)), start_fuel=200)
        assert plan == Plan((Purchase(1, 400.0),))


def test_the_greedy_plan_fills_up_where_the_optimum_buys_just_enough():
    candidates = stations((0, 3), (450, 4), (480, 2))

    rule = free_stops_plan(900, candidates)
    greedy = greedy_plan(900, candidates)

    assert rule.purchases == (Purchase(0, 480.0), Purchase(2, 420.0))
    assert greedy.purchases == (Purchase(0, 500.0), Purchase(2, 400.0))


@pytest.mark.parametrize(
    ("arguments", "message"),
    [
        ({"start_fuel": -1}, "the start fuel must be between 0 and 500 miles"),
        ({"start_fuel": 501}, "the start fuel must be between 0 and 500 miles"),
        ({"allowance": 600}, "the start allowance must be between 0 and 500 miles"),
        (
            {"candidates": stations((10, 3), (5, 3))},
            "the candidates must be ordered by position",
        ),
        ({"candidates": stations((-1, 3))}, "every candidate must lie on the route"),
        ({"candidates": stations((101, 3))}, "every candidate must lie on the route"),
    ],
)
def test_inputs_only_a_bug_could_produce_are_rejected(arguments, message):
    call = {"length": 100, "candidates": stations((0, 3)), **arguments}
    with pytest.raises(ValueError) as error:
        optimal_plan(**call)
    assert str(error.value) == message
