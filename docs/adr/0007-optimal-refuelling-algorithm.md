# 0007. Optimal refuelling algorithm

- Status: Accepted, amended by 0028 and 0029
- Date: 2026-12-10

## Context

Range is 500 miles at 10 miles per gallon, so the tank holds 50 gallons. Once candidate
stations are placed at a mile position along the route ([0009](0009-route-corridor-and-linear-referencing.md)),
the problem is: given positions and prices on a line, decide where to stop and how much to buy
so that the truck reaches the destination at minimum fuel cost.

Common greedy rules are not optimal. Example: start at a station priced USD 4.00, a station at
mile 100 priced USD 3.00, destination at mile 400. "Fill up whenever you stop" buys 40 gallons
at 4.00 (USD 160). Buying 10 gallons at 4.00 and 30 at 3.00 costs USD 130.

## Options considered

1. **Greedy heuristics** (fill up at the cheapest station in sight, or stop when nearly empty).
   Short to write, no optimality guarantee.
2. **Exact algorithm for a fixed route.** At each station: if a cheaper station is within one
   tank, buy only enough to reach the nearest such station. Otherwise fill the tank (or buy
   just enough to finish) and go to the cheapest station within reach. Optimal for this model
   by an exchange argument, O(n log n), easy to explain.
3. **Dynamic programming over stations and discretized fuel levels.** Can add detour cost, a
   per-stop penalty or a reserve. Slower in Python, optimal only up to the discretization, and
   harder to explain.

## Decision

Option 2, with no per-stop penalty and no reserve by default. Optimality is shown by tests,
not asserted: property-based tests compare it against brute force or dynamic programming on
small random instances, and a benchmark compares its cost against a greedy baseline on real
routes.

## Consequences

- The total is the true minimum for the model, and the tests prove it on every CI run.
- The model treats stations as points on the route. The detour to reach them is not charged.
  It is bounded by the corridor width in [0009](0009-route-corridor-and-linear-referencing.md).
- The optimum can include small top-ups (buy just enough to reach a cheaper station nearby).
  The response reports the number of stops, and the README lists this as a known limit.
- Pending: verify the literature reference (Khuller, Malekian and Mestre, "To fill or not to
  fill: the gas station problem") before citing it in the README.
