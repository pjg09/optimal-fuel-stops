# 0031. Route cache, pace of calls and returned geometry

- Status: Accepted
- Date: 2026-12-11
- Amends: [0013](0013-caching-and-latency-measurement.md) (rounding precision, what is cached) and
  [0009](0009-route-corridor-and-linear-referencing.md) (simplification of the returned geometry)

## Context

[0013](0013-caching-and-latency-measurement.md) caches routes by rounded coordinates without fixing
the precision. The public OSRM server allows one request per second at most, and the server runs
two gunicorn workers, so a limit inside one process would let two calls through. The corridor uses
the full geometry ([0027](0027-corridor-parameters.md)), but the client only draws it. Measured on
2026-12-11:

- New York to Los Angeles has 35,368 points: 733 KB as GeoJSON coordinates. Simplified to 50 m it
  keeps 2,655 points (55 KB); to 25 m, 3,792 (78 KB). Simplifying it takes 71 ms with NumPy
  (240 ms in pure Python), dominated by the cost of each NumPy call, not by the points.
- Django 6.1's database cache stores expiry times in whole seconds, and `add` only replaces an
  entry that has expired.
- With the route already cached, a request for Dallas to Houston on the running server took 14 ms
  end to end; reading the cached route from PostgreSQL took 9 to 11 ms of it.
- The first request of a worker loads the Gazetteer (0.37 s), the contiguous US area and the
  station arrays ([0025](0025-place-resolution-rules.md), [0027](0027-corridor-parameters.md)).

## Options considered

**Pace of calls**

1. **A lock or timer inside each process.** Simple, but two workers make two calls per second.
2. **A one-second slot claimed in the shared cache** with its atomic `add`. Works across workers
   and servers that share the database.
3. **A dedicated table with a row lock.** Strict, but more code for a demo-scale load.

**Returned geometry**

1. **The full geometry.** Exact, 733 KB coast to coast.
2. **A copy simplified to 50 m per request.** Light, but 71 ms on every request.
3. **The same copy, computed once and cached with the route.** Light, and paid once per route, on
   the request that already waits about a second for the routing call.

## Decision

- **Cache key**: provider and start and finish rounded to 4 decimals (about 11 m). The provider is
  asked for exactly the rounded points, so the cached route is the route of the request. Entries
  last 7 days. Each entry holds the full geometry and the indices of its simplified copy.
- **Pace**: option 2. Before a call, a request claims a one-second slot in the shared cache, and
  waits up to 3 seconds for it; after that it answers 503 with `Retry-After: 1`. With expiry in
  whole seconds, two calls are always at least 1 second apart, and a slot frees between 1 and 2
  seconds after it was claimed, so a request that waits behind one call gets the next slot.
- **Returned geometry**: option 3, Douglas-Peucker at 50 m.
- **Warm-up**: a gunicorn `post_worker_init` hook loads the Gazetteer, the area and the station
  arrays before a worker takes its first request.
- **Map page**: Leaflet 1.9.4, the latest stable release on 2026-12-11 (2.0 is in beta), from
  unpkg with Subresource Integrity hashes computed from the files; tiles from OpenStreetMap with
  its attribution.

## Consequences

- A repeated request makes no external call and spends about 15 ms in the server; 10 of them
  read the route from PostgreSQL.
- When an expired slot is claimed by two requests at the same instant, both can update it and
  call the provider together. Rare at this load; a table with a row lock would close it.
- A start or finish within about 11 m of a previous one reuses its route.
- The map draws a line up to 50 m away from the road, invisible at the zooms a whole route needs.
- Leaflet and the tiles load from third parties in the viewer's browser, not from the API.
