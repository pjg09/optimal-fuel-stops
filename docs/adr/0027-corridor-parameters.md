# 0027. Corridor parameters and station arrays

- Status: Accepted
- Date: 2026-12-11
- Amends: [0009](0009-route-corridor-and-linear-referencing.md) (simplification, final widths)
  and [0010](0010-in-memory-spatial-filtering.md) (when the arrays are loaded)

## Context

[0009](0009-route-corridor-and-linear-referencing.md) projects stations onto a simplified copy of
the route and leaves the tolerance and the widths to be measured.
[0010](0010-in-memory-spatial-filtering.md) keeps the stations in NumPy arrays "loaded at
startup", with a 50 ms budget for the filter. Measured on 2026-12-11 with the three recorded
routes of [0026](0026-osrm-adapter.md) and the committed station locations, filtering in chunks of
consecutive segments, each against the stations inside its widened bounding box:

- On the full coast-to-coast geometry (35,368 points), with no simplification, the filter takes
  23 ms with chunks of 128 segments and 18 ms with chunks of 256 (median of seven runs).
- Distance from the route of the stations within 2 miles (exit, intersection) or 10 miles (city)
  of New York to Los Angeles:

  | Precision | Median | 90th percentile | Largest |
  |---|---|---|---|
  | exit | 14 m | 108 m | 3,152 m |
  | intersection | 31 m | 1,479 m | 1,596 m |
  | city | 4,866 m | 13,289 m | 15,840 m |

- Stations in the corridor by width, for the three routes:

  | Widths in miles (exit, intersection, city) | New York to Los Angeles | Chicago to Dallas | Dallas to Houston |
  |---|---|---|---|
  | 1, 2, 5 | 227, 9, 90 | 106, 6, 19 | 17, 1, 4 |
  | 1, 2, 10 | 227, 9, 131 | 106, 6, 30 | 17, 1, 6 |
  | 2, 2, 10 | 237, 9, 131 | 109, 6, 30 | 19, 1, 6 |

  The longest stretch without a station is 238 miles (New York to Los Angeles).
- [The geolocation report](../geolocation.md): precise points are a median 3.8 km from their city
  point, 11.2 km at the 90th percentile.
- `AppConfig.ready()` also runs for `migrate` and `import_stations`, before the station table
  exists or is filled.

## Options considered

**Simplification**

1. **Project onto a simplified copy, as 0009 says.** Fewer segments, plus a simplification step
   per request and an error up to its tolerance.
2. **Project onto the full geometry.** Exact positions and no extra step, if it stays in budget.

**Widths**

1. **The values of 0009** (2, 2 and 10 miles).
2. **Exit 1 mile, intersection 2, city 10.** Exit points lie on the highway (108 m at the 90th
   percentile). The ten exit stations between 1 and 2 miles from New York to Los Angeles are
   exits of other Interstates (I-95, I-81, I-77, I-94, I-35), 1.8 to 3.2 km away, which need a
   detour the model does not charge.

**Loading the arrays**

1. **At startup**, in `AppConfig.ready()`. Breaks `migrate` and `import_stations`.
2. **On first use, once per process.** The first request of each worker pays the load.

## Decision

- **No simplification** for the corridor: the full geometry, in chunks of 256 segments.
  Simplifying the geometry returned to the client ([0012](0012-api-contract-and-map-output.md))
  is a separate step.
- **Widths**: exit 1 mile, intersection 2 miles, city 10 miles.
- **Units**: metres inside the geometry. A station's position is the haversine length of the
  route up to its projection, and the route length is the haversine length of the whole
  geometry, not the distance OSRM reports (they differ by under 0.2% on the recorded routes), so
  positions and length come from one measure. Conversion to miles happens at the planner's
  boundary, with 1 mile = 1,609.344 m.
- **Loading**: on first use, once per process, from the station table.
- A station is projected onto its closest segment. On an exact tie, the earlier part of the
  route wins.

## Consequences

- Positions are exact up to the projection of each segment, and the filter fits the budget
  of 0010 with room to spare.
- The detour not charged is at most about 2 miles for exit stations, 4 for intersections and 20
  for city stations (there and back). City stations are flagged in the response.
- The first request of each worker is slower. Warming the arrays when a worker starts is left to
  M3, with the timings of [0013](0013-caching-and-latency-measurement.md).
- A route that passes the same place twice still projects a station onto the closer pass
  (0009).
