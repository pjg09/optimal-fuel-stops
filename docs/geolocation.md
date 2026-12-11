# Station geolocation

The full run behind `data/station_locations.csv`, decided in
[ADR 0004](adr/0004-tiered-station-geolocation.md) and
[ADR 0023](adr/0023-geolocation-sources-and-outputs.md), with the brand evidence rule of
[ADR 0024](adr/0024-brand-evidence-and-review-scope.md), after the [pilot](geolocation-pilot.md)
on 100 stations. First run on 2026-12-10, current figures from the run of 2026-12-11.

## How to rebuild it

```bash
make osm-extract      # download us-260101 (11.6 GB) once, check its MD5, export six layers
make locate-stations  # locate every station and write the outputs below
```

No network calls besides the download. On the author's machine (16 cores, one used) the
extraction took about 3 minutes after the download, and `locate-stations` 11 minutes: 42 s to
read the layers and the rest to run the tiers.

| Input | Where |
|---|---|
| Price list | `data/fuel-prices-for-be-assessment.csv` |
| Census Gazetteer 2026, places and county subdivisions | `data/gazetteer/` |
| OpenStreetMap, Geofabrik snapshot `us-260101` | `data/raw/osm/` (not committed) |
| Reviewed stations | `data/geolocation/overrides.csv` |

| Output | What it holds |
|---|---|
| `data/station_locations.csv` | Latitude, longitude and `location_precision` per station. `import_stations` loads it on every start. |
| `data/geolocation/stations.csv` | Every tier's result, the city point, the fuel station evidence and the flags, per station. |
| `data/geolocation/review.csv` | The stations flagged by layer 1. |
| `data/geolocation/summary.json` | The counts below and the fuel station evidence per tier. |

## Results

### Where each station ended up

| `location_precision` | Stations | Share |
|---|---|---|
| `exit` | 3,342 | 50.4% |
| `intersection` | 763 | 11.5% |
| `city` | 2,521 | 38.0% |

Every station has a point: the 22 without a city point were resolved by review (layer 2).

### City points

| Source | Stations |
|---|---|
| Census Gazetteer, places | 6,245 |
| OSM place nodes | 347 |
| Census Gazetteer, county subdivisions | 12 |
| Ambiguous (several equally ranked places with the name in the state) | 16 |
| Not found | 6 |

### Hit rate of each tier

| Tier | Eligible | Found a point | Rate | Pilot |
|---|---|---|---|---|
| Exit | 3,693 | 3,400 | 92.1% | 89.1% |
| Intersection | 2,627 | 2,163 | 82.3% | 75.0% |

Eligible means the address names what the tier needs and the city has a point. 551 of the 2,163
intersections are roads that share a stretch, which are not used.

Why the exit tier failed: 156 addresses have no junction with that number within 40 km, and 137
have one, but on another highway. Why the intersection tier failed: one of the two roads was not
found near the city (358), or both were found and never meet (106).

### Agreement with the pilot

The pilot located the same 100 stations with live Overpass queries and its own copy of the code.
All 57 of its exit points are exit points here, within 300 m. 10 of its 13 intersection points are
intersections here, within 300 m. The other 3 now fall back to the city because their roads share a
stretch, as the pilot recommended. Its 30 city points are city points here too.

### Independent evidence

OSM fuel stations are not used to place anything. They say how plausible a point is.

| Computed precise points | Any fuel station within 1.5 km | Same brand within 1.5 km |
|---|---|---|
| Exit (3,328) | 3,192 (95.9%) | 1,445 (43.4%) |
| Intersection (759) | 674 (88.8%) | 327 (43.1%) |

The 22 reviewed stations are not counted: their evidence was measured before review.

A missing brand match is weak evidence: OSM often leaves fuel stations unnamed or tags another
brand name (see the pilot). Precise points are a median 3.8 km from their city point, 11.2 km at the
90th percentile, 39.6 km at most.

## Verification

### Layer 1: automated checks

| Flag | Stations | Effect |
|---|---|---|
| `shared_stretch` | 317 | The intersection is dropped unless a fuel station of the brand confirms it: 88 kept, 229 at their city |
| `tiers_disagree` | 88 | Exit and intersection more than 1.5 km apart: the point the brand confirms is kept (27 exit, 8 intersection), otherwise both are dropped (53 at their city) |
| `brand_confirms_exit`, `brand_confirms_intersection` | 27, 98 | Records the two rules above |
| `exit_outside_state` | 11 | The exit is dropped |
| `intersection_outside_state` | 7 | The intersection is dropped |
| `city_ambiguous`, `city_not_found` | 16, 6 | No computed point: resolved by review |
| `no_fuel_nearby` | 221 | Flag only |
| `other_exits_with_number` | 126 | Flag only: the exit closest to the city was used |
| `exit_suffix_differs` | 90 | Flag only: "EXIT 39A" located at junction 39B |
| `far_from_city` | 38 | Flag only: more than 25 km from the city point |

871 stations carry at least one flag. Problems of the intersection are not flagged when the station
gets its exit point, because they do not change its point.

**Exit and intersection disagree more than in the pilot.** Where both tiers found a point and the
roads do not share a stretch, they disagree in 84 of 944 stations (8.9%); the pilot saw 0 of 11.
4 more disagreements come from shared-stretch intersections that the brand confirms, 88 in all.
The evidence leans towards the exit: of the 88, a fuel station of the brand is within 1.5 km of
the exit point only in 27, of the intersection point only in 8, of both in 6, of neither in 47.
Typical cause: the road after "&" describes the area, not the crossing at that exit
("I-10 & I-8, EXIT 203" in Eloy, AZ: I-8 meets I-10 at another exit). Not strong enough to always pick the exit, so
[ADR 0024](adr/0024-brand-evidence-and-review-scope.md) keeps whichever point a fuel station of the
brand confirms, and leaves the others at their city.

### Layer 2: review of flagged stations

Not done by a person ([ADR 0024](adr/0024-brand-evidence-and-review-scope.md)). The 22 stations
without a city point were resolved by Claude in `data/geolocation/overrides.csv`, each with its
reason ("agent review"): a candidate place counts only when it is the one on the road of the
address, or when every candidate gives the same point. 14 went to their exit, 4 to an
intersection and 4 to a city point. The other flagged stations keep their computed point.

### Layer 3: audit of a random sample

Not done ([ADR 0024](adr/0024-brand-evidence-and-review-scope.md)). There is no measured accuracy
with a confidence interval. The fuel station evidence above is what the project reports instead,
as evidence of plausibility.

## Limits

- The OSM data is the January 1, 2026 snapshot, kept for reproducibility (ADR 0023).
- City points of large cities are the Census internal point, which can be several kilometres
  from the centre: 9.5 km in Orlando and 16.3 km in New Orleans from the pilot's Nominatim
  centroids. Those stations carry the city precision and its wider corridor.
- Mile marker (16) and turnpike addresses ("NJTP, EXIT 8A") are not parsed. They get the city
  tier, except the one reviewed turnpike station without a city point.
