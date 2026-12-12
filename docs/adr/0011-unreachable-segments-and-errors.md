# 0011. Unreachable segments and error responses

- Status: Accepted, amended by 0026 and 0030
- Date: 2026-12-10

## Context

Some routes have a stretch longer than 500 miles without a candidate station, for example
where the route crosses Ontario (Canadian stations are excluded by
[0003](0003-station-dataset-normalization.md)) or a sparse region. The API must say something
useful instead of returning a wrong plan.

## Options considered

1. **Widen the corridor automatically until a station appears.** Hides the problem and makes
   results unpredictable.
2. **Return a partial plan with a warning.** Easy to misread as a valid plan.
3. **Return HTTP 422 naming the gap.** The body states between which miles no station is
   reachable.

## Decision

Option 3. Error mapping:

| Situation | Status |
|---|---|
| Malformed input, unknown place, point outside the contiguous US | 400 |
| No feasible plan (gap longer than the range) | 422 |
| Routing provider failed or timed out | 502 or 504 |

## Consequences

- The client always knows whether it got a valid plan.
- Routes through Canada may fail with 422 even though a real truck could refuel there.
  Documented.
