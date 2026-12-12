# 0028. Refuelling model details

- Status: Accepted, amended by 0029
- Date: 2026-12-11
- Amends: [0007](0007-optimal-refuelling-algorithm.md) (complexity, tie rules, literature) and
  [0008](0008-initial-fuel.md) (the start allowance left pending)

## Context

[0007](0007-optimal-refuelling-algorithm.md) chose the exact algorithm for a fixed route and
[0008](0008-initial-fuel.md) a `start_fuel_gallons` parameter, default 0, with an allowance to
reach a station within the first N miles. Left open: N, how the fuel to reach that station is
counted, the units and rounding inside the algorithm, and what the greedy baseline is. Facts
checked on 2026-12-11:

- Several stations often share a position: the geolocation puts every station of one exit at the
  exit's junction ([0004](0004-tiered-station-geolocation.md)).
- Straight-line distance from each place of the Gazetteer (31,549) to the nearest station of the
  price list: median 9.2 miles, 90th percentile 32.4, 95th 65.3. For incorporated places
  (19,361): median 8.7, 95th percentile 37.7, and 96.5% within 50 miles. On the three recorded
  routes the first station of the corridor is at mile 9.0 (New York), 0.0 (Chicago) and 0.0
  (Dallas).
- The reference of 0007 exists: S. Khuller, A. Malekian and J. Mestre, "To Fill or Not to Fill:
  The Gas Station Problem", ESA 2007, pp. 534–545, DOI 10.1007/978-3-540-75520-3_48.
  A fixed route is the simplest case of the problem it studies.

- Measured on the three recorded routes ([0026](0026-osrm-adapter.md)) with the committed
  stations and prices, starting with an empty tank:

  | Route | Candidates | Optimum | Greedy | Saving | Stops (optimum, greedy) |
  |---|---|---|---|---|---|
  | New York, NY to Los Angeles, CA | 367 | USD 852.80 | USD 862.24 | 1.1% | 17, 13 |
  | Chicago, IL to Dallas, TX | 142 | USD 283.85 | USD 311.97 | 9.0% | 10, 3 |
  | Dallas, TX to Houston, TX | 24 | USD 66.10 | USD 71.03 | 6.9% | 3, 1 |

  With a full tank the savings fall to 0.2% (New York) and 0.2% (Chicago). Planning takes at most
  0.54 ms (New York, median of 20 runs). 10 of the 30 stops of the optimal plans buy less than 2
  gallons, down to 0.12 gallons, to reach a cheaper station a few miles on.

## Options considered

**The start allowance**

1. **Free.** The truck reaches the first station on fuel nobody pays for. Contradicts 0008,
   whose default charges the whole trip, and understates every total.
2. **Billed at the price of the station it reaches, with N = 50 miles.** 5 gallons, a tenth of
   the tank, and farther than the nearest station for 96.5% of incorporated places in a straight
   line. A start farther than that from the route's first station answers 422 and asks for the
   fuel in the tank.
3. **Billed, with no limit (N = a full tank).** Never fails at the start, but assumes up to 50
   gallons in a tank described as empty.

**Fuel inside the algorithm**

1. **Decimal everywhere.** Positions come from float geometry, so Decimal adds no precision, only
   conversions.
2. **Float miles of range for positions and fuel, Decimal for prices and money.** The tank holds
   500 miles; gallons are computed for the response only.

**Greedy baseline**

1. **Fill up whenever you stop, at the next station.** A strawman: no one plans that way.
2. **Stop at the cheapest station within reach, fill the tank, and buy just enough on the last
   stop.** The common heuristic, and a fair one: it never pays for fuel left at the destination.

## Decision

- **Allowance**: option 2. With less fuel than it takes to reach the first station along the
  route, the truck is assumed to have just enough, if that station is within 50 miles. Those
  miles are a separate line of the plan, billed at the cheapest station at that position.
- **Units**: float miles of range for positions and fuel. The tank is tracked as its horizon, the
  mile its fuel reaches: buying moves it, driving does not, so no rounding builds up and a
  station where nothing is bought never shows as a stop.
- **Money**: each line (allowance and purchases) is `Decimal(miles) / 10 × price`, rounded to
  cents half up; the total is the sum of the rounded lines, so a response always adds up.
- **Ties**: a station is cheaper only if strictly cheaper. Among the cheapest stations within
  reach, the farthest is chosen, for fewer stops. A cheaper station at the same position is
  taken at no cost.
- **Infeasible plans** (422, [0011](0011-unreachable-segments-and-errors.md)): the first stretch
  longer than a tank between the start, the stations and the destination, or a first station
  beyond both the start fuel and the allowance. The error carries the two miles.
- **Greedy baseline**: option 2, starting at the cheapest station within reach of the start fuel.
- **Complexity**: each stop scans the stations within one tank, O(n·m) for n candidates and m
  stations within a tank, instead of the O(n log n) of 0007. Simpler to read and to test, and
  measured below.

## Consequences

- The total is the minimum for the model, checked on every run against an exhaustive search over
  1,000 small routes (447 of them with purchases, measured once) and never above the greedy plan.
  Eleven hand-made faults in the algorithm (strict and loose comparisons, tie rules, the start,
  the gap check) each make a test fail.
- The start allowance closes what 0008 left pending. A truck that starts farther than 50 miles
  from the route's first station needs `start_fuel_gallons`.
- The tiny top-ups that 0007 accepted as a known limit are frequent on real routes. A per-stop
  cost would remove them, at the price of a different algorithm. Not decided here.
- Planning is not where the time goes: under a millisecond, against about 20 ms for the corridor
  and a second for the routing call.
