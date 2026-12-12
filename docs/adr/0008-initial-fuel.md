# 0008. Initial fuel in the tank

- Status: Accepted, amended by 0028
- Date: 2026-12-10

## Context

The brief does not say how much fuel the truck has at the start, and the answer changes both
the stops and the total.

## Options considered

1. **Full tank.** The usual reading. The first 500 miles are free, so any trip under 500 miles
   reports USD 0 and no stops, and the total understates what the trip costs.
2. **Empty tank, strictly.** Every gallon is bought on the route, so the total is the real cost
   of the trip. Fails whenever there is no station exactly at the origin.
3. **A `start_fuel_gallons` parameter, default 0, with an origin allowance.** The default
   charges the whole trip. To avoid failing at origins without a station, the truck is assumed
   to have just enough fuel to reach a station within the first N miles.

## Decision

Option 3. `start_fuel_gallons` accepts 0 to 50 and defaults to 0.

## Consequences

- Short trips show a real cost and at least one stop, which is what a dispatcher expects.
- A caller can model a truck that already has fuel.
- Pending, fixed during implementation and recorded here: the value of N and how the fuel used
  to reach the first station is counted in the total.
