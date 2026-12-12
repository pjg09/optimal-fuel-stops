# 0013. Caching and latency measurement

- Status: Accepted, amended by 0031
- Date: 2026-12-10

## Context

The brief says the API "should return results quickly, the quicker the better" and should not
call the routing API too much. The routing call dominates latency (about 1 s for a
coast-to-coast route on 2026-12-09). Without numbers, "fast" is only a claim.

## Options considered

1. **No cache, no measurement.** Every request pays the routing call. Speed cannot be shown.
2. **Cache route geometry by rounded coordinates, and measure every phase.** Repeated or nearby
   requests skip the external call. Timings are exposed per request and measured in bulk by a
   benchmark script.

## Decision

Option 2.

- Route responses are cached by provider and by start and finish rounded to a fixed precision.
  The cache backend follows [0015](0015-persistence-and-runtime.md).
- Each response carries a `Server-Timing` header and a `timings` block (resolve, route, filter,
  optimize, serialize) that separates the provider's time from ours.
- A benchmark script reports p50 and p95, cold and cached, on a fixed set of routes. Its
  results go in the README with the date and the machine they were measured on.

## Consequences

- A repeated request makes zero external calls.
- Speed is shown with numbers that anyone can reproduce.
- Rounding means two nearby inputs can share a cached route. The precision is chosen so the
  difference is negligible at corridor scale, and documented.
