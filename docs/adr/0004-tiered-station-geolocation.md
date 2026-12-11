# 0004. Tiered station geolocation

- Status: Accepted, amended by [0023](0023-geolocation-sources-and-outputs.md) and [0024](0024-brand-evidence-and-review-scope.md)
- Date: 2026-12-10

## Context

The price list has no coordinates. Address formats of the 6,626 US stations, classified by the
parser in `scripts/geolocation_pilot.py`:

| Address format | Stations | Share |
|---|---|---|
| Highway plus exit number (`I-44, EXIT 283 & US-69`) | 3,703 | 55.9% |
| Roads joined by `&`, no exit (`US-411 & SR-20`) | 1,172 | 17.7% |
| A single road, or concurrent names of one road (`US-281`, `US-9/SR-9`) | 1,685 | 25.4% |
| Mile marker | 16 | 0.2% |
| Other | 50 | 0.8% |

Free geocoders do not resolve "I-44, EXIT 283". City plus state does resolve, but places every
station of a city on one point: 6,626 stations collapse onto 3,808 city centroids. The pilot
measured how far that is from reality: for 36 stations confirmed by a same-brand fuel station in
OSM, the real station is a median 4.4 km from its city centroid, 16.9 km at the 90th percentile,
32.9 km at most.

OpenStreetMap tags motorway exits as `highway=motorway_junction` nodes with the exit number in
`ref`, attached to motorway ways whose `ref` names the highway (`I 44`).

## Options considered

1. **City centroid only (Nominatim).** One query per city and state pair, about an hour at the
   1 request per second policy. Errors of several kilometres, as measured above.
2. **Tiered geolocation.** (a) Exit tier: parse highway and exit number, find the matching junction
   on that highway near the city centroid in OSM. (b) Intersection tier: the point where both named
   roads meet near the city. (c) City centroid as fallback. Each station stores which tier located
   it (`location_precision`). Costs an address parser, OSM matching logic and a validation step.
3. **Commercial geocoders (Google, Mapbox).** Need a key, and their terms restrict storing
   results.
4. **US Census Geocoder.** Free, but needs street addresses with house numbers, which the list
   does not have.
5. **Match brands against OSM fuel stations (`amenity=fuel`).** Ambiguous where a city has several
   stations of the same chain, and OSM tagging of fuel brands is incomplete (the pilot found many
   unnamed fuel stations). Useful as evidence, not as a tier.

## Pilot

100 random stations, 2026-12-10. Full report: [geolocation pilot](../geolocation-pilot.md).

| Tier | Eligible | Located | Rate (95% CI) |
|---|---|---|---|
| Exit | 64 | 57 | 89.1% (79.1% to 94.6%) |
| Intersection | 40 | 30 | 75.0% (59.8% to 85.8%) |

- Every located point fell in the right state. 56 of 57 exit points and all 13 intersection points
  used have a fuel station within 1.5 km.
- Where both tiers apply to the same station and the roads do not share a stretch, they agree
  within 155 m (11 of 11). Where the roads share a stretch, the intersection tier was off by 4.9 km
  and 33.1 km in 2 of 6 cases.
- At least three of the seven exit failures are errors in the price list (for example `I-95` in
  Madras, Oregon).
- The main Overpass instance was overloaded: 17 failed attempts for 7 batched queries.

## Decision (proposed)

Option 2, refined by the pilot:

- **Exit tier** as described.
- **Intersection tier only when the two roads do not share a stretch.** A shared stretch falls back
  to the city tier and is flagged for manual review.
- **City tier** for the rest, about 30% of stations, with the precision flag and the wider corridor
  of [0009](0009-route-corridor-and-linear-referencing.md).

It runs once offline as a Django management command. The output (coordinates plus
`location_precision` per station) is committed, and the command stays in the repository to rebuild
it.

### OSM data source

The full run is about 66 times the pilot's volume. Given the failure rate on the main Overpass
instance and its usage policy ("for use by the OSM community only"), the full run reads a
**Geofabrik extract of the US processed locally** in a container, not Overpass. No rate limits, no
policy question, reproducible offline. OSM data requires ODbL attribution in the README.

### Verification

Checking 6,626 stations by hand would take dozens of hours and be less reliable than automated
checks. Verification has three layers:

1. **Automated checks on every station.** The point lies inside its state. It is within a
   plausible distance of its city centroid. For the exit tier, the matched junction belongs to
   the highway named in the address. Exit and intersection tiers agree where both apply.
2. **Manual review of every station flagged by layer 1**, and of every shared-stretch case.
3. **Manual audit of a random sample per tier** (about 50 each), so the README can state the
   measured accuracy of each tier with a confidence interval.

City-centroid stations are not audited by hand: their precision is known and stated.

## Consequences

- About half of the stations are located at their exit and are effectively on the route, so the
  linear model of [0007](0007-optimal-refuelling-algorithm.md) holds for them with a negligible
  detour.
- Precision becomes a visible, per-station field instead of a hidden assumption.
- Accuracy per tier is measured, not assumed.
- The build needs a large download once: the Geofabrik US extract was 12.3 GB on 2026-12-10
  (snapshot `us-261209.osm.pbf`). A reviewer never runs it, because the output is committed.
- Pending: the tool to filter it (osmium) inside a container, not verified yet.
