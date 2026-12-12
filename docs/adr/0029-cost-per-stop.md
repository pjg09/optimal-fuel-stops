# 0029. A cost per stop

- Status: Accepted
- Date: 2026-12-11
- Amends: [0007](0007-optimal-refuelling-algorithm.md) (no per-stop cost, the algorithm) and
  [0028](0028-refuelling-model-details.md) (the comparison with the greedy plan)

## Context

[0007](0007-optimal-refuelling-algorithm.md) minimises fuel cost alone and lists small top-ups as a
known limit. [0028](0028-refuelling-model-details.md) measured them on the three recorded routes:
10 of the 30 stops of the optimal plans buy under 2 gallons, down to 0.12 gallons, to reach a
station a few cents cheaper a mile or a few miles on. New York to Los Angeles takes 17 stops where
the greedy plan takes 13; Chicago to Dallas 10 where it takes 3. No fleet stops a truck for a
tenth of a gallon: a stop costs time.

Checked on 2026-12-11: ATRI, "An Analysis of the Operational Costs of Trucking: 2025 Update"
(July 2025), Table 9, gives the average marginal cost of a truck in 2024 as USD 90.89 per hour
with fuel and USD 71.57 without, converted from per-mile costs at an average 40.20 miles per hour.
Its 2026 update (2025 data, USD 1.854 per mile without fuel) is only available through a
registration form, and was not read. Neither says how long a fuel stop takes.

## Options considered

1. **No cost per stop** (0007 as it is). The minimum of the model, with the tiny top-ups.
2. **A minimum purchase**: merge purchases under a few gallons into the previous stop. Simple, but
   no longer an optimum of anything, and the threshold is arbitrary.
3. **A maximum number of stops** (the bounded case of Khuller, Malekian and Mestre). The right cap
   depends on the length of the route.
4. **A cost per stop added to the fuel cost, minimised exactly.** The plan trades fuel for fewer
   stops only when a stop costs more than it saves. Needs a different algorithm.

## Decision

Option 4.

- **Default**: USD 18 per stop, a quarter of an hour (an assumption, not a measurement) at USD
  71.57 per hour. The API will accept a `stop_cost` parameter ([0012](0012-api-contract-and-map-output.md));
  0 gives the pure fuel minimum of 0007.
- **Algorithm** (`optimal_plan`): for a given set of stops, the rule of 0007 is optimal, and every
  one of its purchases either fills the tank or buys just enough to reach the next stop. So on
  arriving at a stop the tank reaches either the stop itself (empty), the horizon of the start, or
  the horizon of a full tank bought at an earlier station. Dynamic programming over these exact
  states, from the last station back, with suffix minima over the stations in reach: O(n·m log m)
  for n positions and m stations within a tank. At one position only the cheapest station is kept.
- **Checks**: the rule of 0007 stays as `free_stops_plan`, and the tests compare it with
  `optimal_plan` at a stop cost of 0. An exhaustive search with a stop cost checks `optimal_plan`
  on 1,000 small routes per run, and a property checks that a dearer stop never adds stops nor
  saves fuel.
- **What the response reports**: the fuel cost (money) and the number of stops. The stop cost is a
  weight for choosing the plan, not money spent, and is not added to the total.

## Consequences

- Measured on 2026-12-11 on the recorded routes, starting empty (fuel cost, stops):

  | Route | Greedy | Stop cost 0 | 5 | 10 to 20 | 40 |
  |---|---|---|---|---|---|
  | New York, NY to Los Angeles, CA | 862.24, 13 | 852.82, 22 | 859.03, 8 | 864.51, 7 | 864.51, 7 |
  | Chicago, IL to Dallas, TX | 311.97, 3 | 283.85, 12 | 285.96, 4 | 293.61, 3 | 315.65, 2 |
  | Dallas, TX to Houston, TX | 71.03, 1 | 66.10, 3 | 71.03, 1 | 71.03, 1 | 71.03, 1 |

  From 10 to 20 dollars no stop buys under 2 gallons. With the default, Chicago to Dallas saves
  USD 18.36 (5.9%) on fuel with as many stops as the greedy plan, and New York to Los Angeles
  makes 6 fewer stops for USD 2.27 more fuel. The comparison with the greedy plan has to show both
  figures, never the fuel cost alone.
- Planning takes 20 ms on New York to Los Angeles (median of seven runs), against 0.5 ms for the
  rule of 0007: still small next to the routing call.
- Ten hand-made faults in the dynamic programming each make a test fail.
- The algorithm is harder to explain than the rule of 0007, which is why the rule stays in the code
  as its reference.
- The quarter of an hour is an assumption. The default can change without touching the algorithm.
