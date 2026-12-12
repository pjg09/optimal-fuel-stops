# 0030. Route request and response contract

- Status: Accepted
- Date: 2026-12-11
- Amends: [0012](0012-api-contract-and-map-output.md) (field names, left pending) and
  [0011](0011-unreachable-segments-and-errors.md) (the error body)

## Context

[0012](0012-api-contract-and-map-output.md) fixed the endpoints and what the response carries, and
left the field names for when the serializers were written. [0011](0011-unreachable-segments-and-errors.md)
fixed the status codes but not the body of an error. Since then [0028](0028-refuelling-model-details.md)
added the start allowance and [0029](0029-cost-per-stop.md) a cost per stop, which the request
must be able to set. The demo is recorded with Postman, so the body is read by a person as much as
by a program.

## Options considered

**Shape of the body**

1. **A GeoJSON FeatureCollection as the whole body**, the figures in its properties. Standard, but
   the summary ends up after thousands of coordinates.
2. **A plain object: places, summary, start allowance, stops, then the map as a GeoJSON
   FeatureCollection, the timings and the routing source.** What a person reads comes first; a map
   library still gets standard GeoJSON from one key.

**Errors**

1. **DRF's default bodies.** Different shapes for validation errors and for the rest.
2. **One shape for every error**: `{"error": {"code", "message", ...details}}`, with a stable code
   per cause.

## Decision

Option 2 for both.

- **Request**: `start` and `finish` (`City, ST` or `lat,lon`, at most 100 characters),
  `start_fuel_gallons` (0 to 50, default 0) and `stop_cost` (USD, 0 to 1,000, default 18). Both
  numbers are decimals, so `nan` and `inf` are rejected.
- **Response**: `start` and `finish` (`query`, `name`, `lat`, `lon`); `summary` (`distance_miles`,
  `duration_hours`, `fuel_cost_usd`, `gallons`, `stops`, `start_fuel_gallons`, `stop_cost_usd`);
  `start_allowance` (a line, or null); `stops` (`number`, `mile`, `gallons`, `price_per_gallon`,
  `cost_usd`, `station` with its OPIS ID, name, address, city, state, `lat`, `lon` and
  `location_precision`); `map`; `timings_ms`; `routing` (`provider`, `cached`).
- **Rounding**: money is a string with two decimals, and the total is the sum of the rounded lines
  ([0028](0028-refuelling-model-details.md)). Prices keep the decimals of the price list. Miles
  have one decimal, gallons two, coordinates five (about 1 m). The distance is the length of the
  geometry, as the positions of the stations ([0027](0027-corridor-parameters.md)).
- **Map**: features for the route (a LineString), the start, the finish and each stop, with a
  `kind` property, and coordinates as [longitude, latitude] as GeoJSON requires.
- **Errors**: `invalid_parameters` (with `fields`), `invalid_location`, `outside_contiguous_us`,
  `unknown_place`, `ambiguous_place` (with `candidates`) give 400; `no_feasible_plan` (with
  `gap`) and `no_route` give 422; `routing_unavailable` 502, `routing_busy` 503 (with
  `Retry-After: 1`), `routing_timeout` 504.
- The map page takes the same parameters, draws the same body with Leaflet, and shows an error
  with the same status and code.

## Consequences

- A person reads the answer at the top of the body in Postman; a client gets everything in one
  call, and the OpenAPI schema is generated from the same serializers that render the body.
- The stop cost is a weight for choosing the plan, reported but never added to the fuel cost.
- Gallons and prices shown are rounded, so gallons times price can differ from a line's cost by a
  cent. The cost is the exact one.
