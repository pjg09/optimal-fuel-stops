# Geolocation pilot

Run on 2026-12-10 to decide [ADR 0004](adr/0004-tiered-station-geolocation.md): can stations be
located at their highway exit or road intersection, instead of at their city centre?

- Code: [`scripts/geolocation_pilot.py`](../scripts/geolocation_pilot.py) (standard library only, run in
  the pinned `python:3.15.3-slim` image).
- Per-station results: [`data/pilot/geolocation_pilot.csv`](../data/pilot/geolocation_pilot.csv), with an
  OpenStreetMap link for every located point.
- Aggregates: [`data/pilot/geolocation_pilot_summary.json`](../data/pilot/geolocation_pilot_summary.json).

## Method

**Sample.** 100 stations drawn at random (seed `20261210`) from the 6,626 US stations, after the
normalization of [ADR 0003](adr/0003-station-dataset-normalization.md).

**Tiers**, tried in order for each station:

1. **Exit.** Parse the highway and exit number (`I-44, EXIT 283`). Look for OSM
   `highway=motorway_junction` nodes with that number within 40 km of the city centroid, keep those
   on a motorway or trunk way whose `ref` names the same highway, and take the mean of the closest
   group (both carriageways of one exit).
2. **Intersection.** For addresses joining roads with `&` (`US-411 & SR-20`), fetch the OSM ways of
   both roads within 20 km of the centroid and find where their geometries meet (within 100 m),
   taking the meeting point closest to the centroid.
3. **City.** The city centroid from Nominatim (structured search, city and state).

**Independent evidence**, none of which is used to choose the point:

- **State.** Nominatim reverse geocoding of every located point.
- **Agreement.** For addresses with both an exit and a crossing road (`I-44, EXIT 283 & US-69`),
  the exit tier and the intersection tier are computed separately and compared.
- **Brand.** OSM fuel stations within 3 km whose name, brand or operator matches the price list
  name. "Confirmed" means a same-brand station within 1.5 km of the located point.

**External calls.** Nominatim: 100 searches and 69 reverse lookups, one per second. Overpass
(main instance): 7 successful batched queries for the whole sample. The instance was overloaded
during the run: it queued single queries for one to two minutes and returned HTTP 502 or 504 to 17
attempts across three runs, which the script retried. Every response is cached, so a re-run makes no
network calls.

## Results

### Hit rate per tier

| Tier | Eligible | Located | Rate | 95% CI (Wilson) |
|---|---|---|---|---|
| Exit | 64 | 57 | 89.1% | 79.1% to 94.6% |
| Intersection | 40 | 30 | 75.0% | 59.8% to 85.8% |

Final tier of the 100 stations: **57 exit, 13 intersection, 30 city**.

### Are the located points right?

| Check | Exit tier (57) | Intersection tier (13) |
|---|---|---|
| Point in the right state | 57 | 13 |
| Any fuel station within 1.5 km | 56 | 13 |
| Same-brand fuel station within 1.5 km | 30 | 6 |

Brand confirmation is a lower bound, not an error rate. In the unconfirmed cases the station is
usually there but tagged differently in OSM: unnamed fuel stations (`LOVES TRAVEL STOP #323` has
four unnamed ones within 330 m of its exit), a different brand name (`CIRCLE K` in Newport, Maine
has an `Irving` station 519 m from its exit, possibly the same site under a former brand), or a
name that is probably a fuel card network rather than a storefront brand (`QUICK FUEL`). The last
two readings were not verified. One exit point has
no fuel station within 3 km (`FLYING J TRAVEL PLAZA #1372`, I-40 exit 28, Yucca AZ), and is the
only case that looks wrong from the evidence.

**Agreement between tiers.** 17 stations were located by both the exit and the intersection
tier. When the two crossing roads do not share a stretch, all 11 agree within 155 m. When they do
share a stretch (one OSM way carries both, as in `I-15 & US-93` through Las Vegas), the
intersection tier is unreliable: 2 of 6 were off by 4.9 km and 33.1 km.

### How far is the real station from the city centre?

For the 36 stations confirmed by brand, the distance between the same-brand fuel station and the
city centroid is: **median 4.4 km, 90th percentile 16.9 km, maximum 32.9 km**. A city-centroid-only
approach would need a corridor of about 10 miles to include 90% of stations that are really on the
route, and would let in stations that are not.

### Why the exit tier failed (7 of 64)

| Station address | City | Cause |
|---|---|---|
| `I-95, EXIT 39A & US-1` | Madras, OR | Address error: I-95 does not run through Oregon |
| `I-81, EXIT 205` | King George, VA | Address and city disagree: I-81 does not pass near King George |
| `I-510, EXIT 240` | New Orleans, LA | Exits 240A and 240B exist 6.5 to 7.9 km away, but on I-10. Rejected for being on another highway |
| `US-41, EXIT 44/SR-281` | Madisonville, KY | No junction numbered 44 within 40 km. Possibly an outdated exit number (not verified) |
| `I-4, EXIT 96` | Orlando, FL | No junction numbered 96 within 40 km. Possibly an outdated exit number (not verified) |
| `I-27/US-87, EXIT 2` | Lubbock, TX | No junction numbered 2 within 40 km (cause not investigated) |
| `I-27/US-87, EXIT 49B & US-70` | Plainview, TX | No junction found. Located by the intersection tier instead |

At least three failures come from the price list itself (an impossible highway, a city far from
its highway, an exit number on the wrong highway), not from the method.
Rejecting them is the right behaviour: they fall back to the city tier and are flagged.

### City tier (30 stations)

18 have an address naming a single road (`US-6`, `SR-202`), which gives nothing to intersect. The
other 12 are exit or intersection addresses the tiers could not resolve, plus one mile marker and
one unparseable address.

## What this means for ADR 0004

1. **The exit tier works.** 89% hit rate, every point in the right state, 56 of 57 next to a fuel
   station, and exact agreement with the independent intersection computation. Stations located this
   way are on the route for routing purposes.
2. **The intersection tier works only without a shared stretch.** 9 of its 30 hits involved roads
   sharing a stretch. Those must not be trusted: they should fall back to the city tier and be
   flagged for manual review.
3. **The city tier remains for about 30% of stations**, with a real error of several kilometres. It
   needs the wider corridor of [ADR 0009](adr/0009-route-corridor-and-linear-referencing.md) and a
   visible precision flag.
4. **Overpass is not a viable source for the full run.** The full extraction is about 66 times the
   pilot's volume, and the main instance failed 17 attempts for 7 batched queries. Processing a
   Geofabrik extract locally avoids rate limits and usage policy questions, and makes the build
   reproducible offline.

## Extrapolation (estimate)

Applying the pilot rates to the full population (3,703 exit-format addresses, 2,625 with roads on
both sides of `&`): roughly 3,300 stations (half the dataset) at their exit, 700 to 900 more at an
intersection, and the rest at their city centroid. The exact figures come from the full run, with
the audit described in ADR 0004.

## Limits of this pilot

- 100 stations: the intervals above are wide, especially for the intersection tier.
- Brand matching relies on OSM tagging, which is incomplete for fuel stations.
- Correctness of unconfirmed points was inferred from evidence, not checked by hand. The manual
  audit belongs to the full run (verification layer 3 of ADR 0004).
