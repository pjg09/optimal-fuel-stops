"""A trip: the fuel plan of one route, with every figure the response needs (ADR 0012, ADR 0030).

It runs the corridor filter on the full geometry and the optimizer on the stations it finds, and
turns the plan into lines with gallons, price and cost. Timings of both steps go with it (ADR 0013).

Plain Python with no Django imports.
"""

from __future__ import annotations

import time
from collections.abc import Sequence
from dataclasses import dataclass, field
from decimal import Decimal

import numpy as np

from planner.corridor import METRES_PER_MILE, stations_along
from planner.money import gallons, line_cost
from planner.refuelling import Candidate, Purchase, optimal_plan
from planner.vehicle import MILES_PER_GALLON


@dataclass(frozen=True)
class Line:
    """Fuel bought, or assumed in the tank, at one station."""

    station: int  # index into the station arrays
    mile: float  # where the station is along the route
    gallons: Decimal
    price: Decimal  # USD per gallon
    cost: Decimal  # USD, rounded to cents


@dataclass(frozen=True)
class Trip:
    distance_miles: float
    stops: tuple[Line, ...]
    start_allowance: Line | None  # fuel to reach the first station (ADR 0028)
    gallons: Decimal  # every line, the allowance included
    fuel_cost: Decimal  # USD, the sum of the rounded lines
    timings_ms: dict[str, float] = field(compare=False)


def plan_trip(
    points: np.ndarray,
    station_lat: np.ndarray,
    station_lon: np.ndarray,
    station_width: np.ndarray,
    station_price: Sequence[Decimal],
    start_fuel_gallons: float,
    stop_cost: float,
) -> Trip:
    """The cheapest plan for the route through `points`, given as (lat, lon) rows.

    Raises planner.refuelling.NoFeasiblePlan when no plan reaches the destination.
    """
    began = time.perf_counter()
    along = stations_along(points, station_lat, station_lon, station_width)
    filtered = time.perf_counter()

    length = along.route_length_m / METRES_PER_MILE
    candidates = [
        Candidate(float(position / METRES_PER_MILE), station_price[k])
        for k, position in zip(along.index, along.position_m, strict=True)
    ]
    plan = optimal_plan(
        length,
        candidates,
        start_fuel=start_fuel_gallons * MILES_PER_GALLON,
        stop_cost=stop_cost,
    )
    optimized = time.perf_counter()

    def line(purchase: Purchase) -> Line:
        candidate = candidates[purchase.candidate]
        return Line(
            station=int(along.index[purchase.candidate]),
            mile=candidate.position,
            gallons=gallons(purchase.miles),
            price=candidate.price,
            cost=line_cost(purchase.miles, candidate.price),
        )

    stops = tuple(line(purchase) for purchase in plan.purchases)
    allowance = line(plan.start_allowance) if plan.start_allowance else None
    lines = [*stops, *([allowance] if allowance else [])]
    return Trip(
        distance_miles=length,
        stops=stops,
        start_allowance=allowance,
        gallons=sum((item.gallons for item in lines), start=Decimal(0)),
        fuel_cost=sum((item.cost for item in lines), start=Decimal("0.00")),
        timings_ms={
            "filter": (filtered - began) * 1000,
            "optimize": (optimized - filtered) * 1000,
        },
    )
