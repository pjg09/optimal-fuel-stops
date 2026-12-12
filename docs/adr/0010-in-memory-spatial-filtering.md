# 0010. In-memory spatial filtering

- Status: Accepted, amended by 0027
- Date: 2026-12-10

## Context

Each request must find, among 6,626 stations, those within the corridor of a route with
thousands of segments. The dataset is small, static and read-only at request time. The setup
must stay easy on a reviewer's machine.

## Options considered

1. **PostGIS through GeoDjango.** Spatial indexes and SQL. Requires PostGIS plus GDAL and GEOS
   in every environment. Heavy for a few thousand static points.
2. **Vectorized NumPy.** Bounding box prefilter, then point to segment distances in arrays.
   One dependency, simple code. Speed must be measured.
3. **Shapely STRtree.** R-tree over the stations, fast nearest queries. One more dependency.
4. **Hand-written grid index.** No dependency, more code to maintain and test.

## Decision

Option 2: stations live in NumPy arrays loaded at startup. If the filter takes more than about
50 ms on a coast-to-coast route, switch to option 3.

## Consequences

- No spatial database, no GDAL.
- The 50 ms threshold is a target to verify with the benchmark of [0013](0013-caching-and-latency-measurement.md).
- Distances on a sphere are approximated per segment. Adequate at corridor scale, documented.
