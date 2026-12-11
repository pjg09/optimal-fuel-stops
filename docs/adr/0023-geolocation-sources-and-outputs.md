# 0023. Geolocation sources, outputs and review records

- Status: Accepted, amended by [0024](0024-brand-evidence-and-review-scope.md)
- Date: 2026-12-10
- Amends: [0004](0004-tiered-station-geolocation.md) (sources of the full run, review records)

## Context

[0004](0004-tiered-station-geolocation.md) decided the tiers (exit, intersection, city) and that
the full run reads a Geofabrik extract processed locally. It left open what the full run needs
besides OSM roads, and the pilot answered those with Nominatim:

- **City points.** The city tier itself, and the centre around which the other tiers search.
- **The state check** of verification layer 1.
- **Which snapshot.** The extract changes every day, and the committed output must be rebuildable.
- **How manual review is recorded**, so that a re-run does not lose it.

Facts checked on 2026-12-10:

- Nominatim for the full run would be about 3,800 searches and 6,600 reverse lookups: about three
  hours at one request per second, for a bulk job.
- Geofabrik keeps its US extracts for a limited time: daily snapshots for about a week
  (`us-261204` to `us-261210` listed), monthly ones for about four months (`us-260901` to
  `us-261201`), and the January 1 snapshots since 2021 (`us-210101` to `us-260101`).
  `us-260101.osm.pbf` is 11,603,200,163 bytes, MD5 `2bfeed96bef251ed2ab02817300c8f1f`.
- Debian trixie ships `osmium-tool` 1.18.0-1. Its `export` writes one GeoJSON feature per line,
  with every closed way as both a line and an area.
- The 2026 Census Gazetteer of places (public domain, 32,363 places, UTF-8) matches 3,561 of
  the 3,808 city and state pairs of the price list to a single place. 241 are not in it under
  that name (unincorporated communities, consolidated cities such as Augusta, GA) and 6 are
  ambiguous (Waukesha, WI is both a city and a village).
- The Gazetteer of county subdivisions has no LSAD column, and mixes townships and New England
  towns with census county divisions, numbered districts and barrios.

## Options considered

**City points**

1. **Nominatim, as in the pilot.** Simple. Three hours of bulk queries, and a rebuild depends on
   a live service.
2. **Census Gazetteer of places, then OSM place nodes inside the state.** Offline. The Gazetteer
   is the file [0006](0006-origin-and-destination-resolution.md) needs anyway for "City, ST"
   input. OSM covers the names the Gazetteer lacks. Costs name matching and a state test.
3. **Option 2, then county subdivisions that are municipalities.** Places townships and New
   England towns that neither source has (Montague, NJ; Canton, MI; Bensalem, PA). Their point is
   the middle of the whole township, so they go last.

**State check**

1. **Nominatim reverse lookups.** About two hours of bulk queries.
2. **State boundaries from the same OSM extract** (`admin_level=4`, `ISO3166-2=US-XX`) and a
   point-in-region test. Offline, same source as the points it checks.
3. **Census cartographic boundary files.** Shapefiles: a new dependency or another converter.

**Snapshot**

1. **The newest daily snapshot.** Freshest. Gone from Geofabrik within a week.
2. **The newest monthly snapshot.** Nine days old today, gone in about four months.
3. **The January 1 snapshot.** Kept for years, so the output can be rebuilt exactly. Its data is
   eleven months old; exits and route numbers rarely change in that time.

## Decision

City points option 3, state check option 2, snapshot option 3.

- **Extraction.** `make osm-extract` downloads `us-260101`, checks its MD5, and filters it with
  osmium 1.18.0-1 in a Debian container into six layers (states, places, junctions, motorways,
  roads, fuel stations), one GeoJSON feature per line, in `data/raw/osm/` (ignored by git). The
  snapshot name and MD5 live in the `Makefile`.
- **City points.** The 2026 Gazetteer files of places and of county subdivisions are committed
  unmodified in `data/gazetteer/` (SHA-256 `af678e2d990827c89ee39b98c82de6e90b693c7361ff0e559ae3076670dd2863`
  and `9d528b39b70a27075c863b1572f27eadaf24484d5435fac17fc3b4cdd36434c2`). A city is the single
  Gazetteer place with its name in its state, incorporated places before census designated
  places. Otherwise, the single best-ranked OSM place node with that name inside the state
  (city, town, village, suburb, hamlet, quarter, neighbourhood, locality, in that order).
  Otherwise, the single county subdivision with that name whose name ends in township, town,
  borough, city, village or plantation. Names match ignoring case, accents, punctuation and
  spaces, with ST, FT, MT, N, S, E and W read as SAINT, FORT, MOUNT, NORTH, SOUTH, EAST and WEST.
- **Which point a station gets.** Exit, then intersection, then city. A tier's point is dropped
  and the station flagged when it falls outside the state, when the intersection roads share a
  stretch, or when both tiers found points more than 1.5 km apart. Other checks only flag: more
  than 25 km from the city, no OSM fuel station within 1.5 km of an exit or intersection point,
  a different exit letter, or another exit with the same number near the city. Problems of the
  intersection are not flagged when the station gets its exit point. Two layer 1
  checks of 0004 hold by construction: the exit tier only accepts junctions on the named highway,
  and every tier searches within a fixed radius of the city.
- **Code.** Plain Python modules in `stations/geolocation/` (address parser, geometry, places,
  tiers, decisions, evidence, OSM layers, the run), all in the 100% branch coverage core. The
  `locate_stations` command (`make locate-stations`) only reads and writes files.
- **Outputs, committed.** `data/station_locations.csv` (OPIS ID, latitude, longitude,
  `location_precision`), which `import_stations` joins on every start. In `data/geolocation/`:
  `stations.csv` (every tier's result and the evidence, per station), `review.csv` (the flagged
  stations), `audit_sample.csv` (50 random stations per precise tier, fixed seed) and
  `summary.json`.
- **Review records, hand-written and read back by the command.** `overrides.csv` holds layer 2:
  per reviewed station, its precision, new coordinates or none to keep the computed point, and a
  reason. `audit.csv` holds layer 3: a verdict, correct or wrong, per sampled station. The command
  turns the verdicts into an accuracy and a 95% Wilson interval per tier in `summary.json`.
- **A station without a city point is left out** of `station_locations.csv` and of the stations
  table, and listed for review, until an override gives it coordinates.
- **Parser.** The pilot's parser, with one change: "I- 90" (a dash and spaces) is read as I-90.
  20 addresses gain a road, none loses one.

## Consequences

- The whole build is offline after one 11.6 GB download, and can be rebuilt exactly for as long
  as Geofabrik keeps its January 1 snapshots.
- The station data is eleven months older than the newest extract.
- Review by a person is data in the repository, applied on every rebuild.
- OSM data (the committed coordinates are derived from it) requires ODbL attribution in the
  README.
- Measured on the full run of 2026-12-10 ([report](../geolocation.md)): 3,305 stations at their
  exit, 665 at an intersection, 2,634 at their city and 22 without a city point. The 57 exits of
  the pilot are found again within 300 m. `locate-stations` takes 11 minutes on one core.
- Exit and intersection disagree in 84 of the 944 stations where both apply without a shared
  stretch (8.9%; 0 of 11 in the pilot). Those stations stay at their city until reviewed.
- Pending: the review and audit of layers 2 and 3.
