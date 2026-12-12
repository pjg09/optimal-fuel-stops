# 0009. Route corridor and linear referencing

- Status: Accepted, amended by 0027 and 0031
- Date: 2026-12-10

## Context

The algorithm ([0007](0007-optimal-refuelling-algorithm.md)) needs each candidate station as a
mile position along the route. Two questions follow: how close to the route a station must be
to count, and how to compute its mile. Station precision varies by tier
([0004](0004-tiered-station-geolocation.md)): an exit point is within metres of the highway, a
city centroid can be miles away. A coast-to-coast route geometry has tens of thousands of
points.

## Options considered

1. **One fixed corridor width for all stations.** Narrow excludes centroid-located stations
   that are really on the route. Wide includes exit-located stations the truck would never
   detour to.
2. **Corridor width per precision tier.** About 2 miles for exit and intersection tiers, about
   10 miles for city centroids, final values tuned with the pilot data. Centroid-located stops
   are flagged in the response.

For the mile position: project each candidate onto the route polyline and take the cumulative
distance at the projection point.

## Decision

Option 2, with projection onto a simplified copy of the route geometry that keeps cumulative
distances. The geometry returned to the client is simplified separately for size.

## Consequences

- The corridor matches how much we actually know about each station's location.
- The detour not charged by the algorithm is bounded by the corridor width of each tier.
- A route that passes the same place twice projects a station onto the nearest segment, which
  may be the wrong pass. Rare on long-haul trips, documented.
- Pending: simplification tolerance and final corridor widths, measured on real routes.
