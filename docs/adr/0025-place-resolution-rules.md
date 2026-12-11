# 0025. Place resolution rules

- Status: Proposed
- Date: 2026-12-11
- Amends: [0006](0006-origin-and-destination-resolution.md) (how a place and a point are checked)

## Context

[0006](0006-origin-and-destination-resolution.md) accepts `City, ST`, resolved against the Census
Gazetteer, and `lat,lon`, and requires both to fall inside the contiguous United States. It does
not say how either check works. Facts checked on 2026-12-11 against the committed
`2026_Gaz_place_national.txt` and the OSM snapshot `us-260101`:

- The station geolocation reads only incorporated places and census designated places
  ([0023](0023-geolocation-sources-and-outputs.md)) and relies on OSM place nodes for the rest.
  OSM is not available at request time. Read that way, the Gazetteer has no `Nashville, TN`,
  `Indianapolis, IN` or `Lexington, KY`: they are consolidated governments
  ("Nashville-Davidson metropolitan government (balance)") with other LSAD codes. 20 rows in the
  contiguous US have such codes. 16 of them are the only row for a city people name.
- 93 pairs of state and name key have several places of the same rank, for example
  `Lakeview, AL` (Lakeview and Lake View, both towns).
- A latitude and longitude box around the contiguous US contains Toronto, Montreal, Vancouver
  and Tijuana.
- The OSM state boundaries of the snapshot (the layer `make osm-extract` already exports for the
  geolocation) cover the 48 states and DC. Simplified with Douglas-Peucker, they take 2.4 MB at
  a 20 m tolerance, 0.9 MB at 100 m and 0.5 MB at 250 m.

## Options considered

**Consolidated cities**

1. **Leave them out.** No code. Several of the largest cities in the South and Midwest return
   400.
2. **A table that maps each consolidated row to the name people use** ("Nashville"), in code,
   checked against the file when it loads. A handful of explicit entries to maintain.

**Ambiguous names**

1. **Pick one** (the larger, the first). Convenient, wrong without saying so.
2. **Prefer the place whose name is written exactly as the input, otherwise answer 400 with the
   candidates and their coordinates**, so the caller can retry with `lat,lon`.

**Inside the contiguous US**

1. **A latitude and longitude box.** No data. Accepts points in Canada and Mexico near the border.
2. **The Census cartographic boundary file.** Official, but a new download in shapefile or KML.
3. **The OSM state boundaries of the pinned snapshot, simplified to 100 m and committed** as
   GeoJSON, rebuilt by a command. No new source. Simplifying each state on its own leaves slivers
   up to about 200 m wide along borders between states.

## Decision

- **Consolidated cities**: option 2. The table lives in `places/gazetteer.py`. Loading fails if
  one of its rows is missing from the file. The station geolocation is not changed.
- **Ambiguous names**: option 2.
- **Contiguous US**: option 3. `make export-states` writes `data/contiguous_states.geojson` from
  the snapshot. A point is accepted when it, or one of eight points 250 m around it, lies inside
  one of the 49 areas, so the slivers between states do not reject a point near a state line.

Names are compared by the key of [0023](0023-geolocation-sources-and-outputs.md) (case, accents,
punctuation, `St.` read as `Saint`). Incorporated places win over census designated places of the
same name, as in the geolocation.

## Consequences

- Measured on 2026-12-11: the file has 49 areas, 43,938 vertices and 0.93 MB. Toronto, downtown
  Windsor, Montreal, Vancouver, Tijuana and Ciudad Juárez are rejected; Detroit, San Ysidro, El
  Paso, Blaine, Key West and points on the Texarkana and Kansas City state lines are accepted.
  Each worker loads the Gazetteer in about 0.37 s and the area in 0.04 s, once, on its first
  request.
- `Nashville, TN` and the other consolidated cities resolve. A future Gazetteer that renames one
  of them stops the server at startup instead of returning 400 quietly.
- A point within about 250 m outside the border or the coast is accepted. On the Detroit River
  that reaches the Windsor waterfront. Documented, and a route from there still finds only US
  stations.
- Points on very small islands that the simplification drops are rejected.
- The territory file is a generated dataset: it is never edited by hand, only rebuilt.
