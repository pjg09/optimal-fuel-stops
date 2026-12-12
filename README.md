# Optimal Fuel Stops

A Django API that takes a start and a finish location in the contiguous US and returns the route,
the cost-optimal places to refuel along it for a truck with a 500 mile range at 10 miles per
gallon, and the total fuel cost. It makes one call to a routing service per new route, and none
for a route it has seen.

Every design decision is recorded in [docs/adr](docs/adr/README.md); what is done and what is
open is in [docs/roadmap.md](docs/roadmap.md).

## Quick start

The only requirement is Docker (with Compose).

```bash
make up
```

Then ask for a route:

```bash
curl "http://localhost:8000/api/v1/route?start=Chicago,%20IL&finish=Dallas,%20TX"
```

or open it on a map: <http://localhost:8000/api/v1/route/map?start=Chicago,%20IL&finish=Dallas,%20TX>.
The OpenAPI docs are at <http://localhost:8000/api/v1/docs>, and a Postman collection with every
case is in [postman/](postman/optimal-fuel-stops.postman_collection.json).

| Parameter | Value |
|---|---|
| `start`, `finish` | `City, ST` (from the US Census Gazetteer) or `lat,lon`, inside the contiguous US |
| `start_fuel_gallons` | Fuel in the tank at the start, 0 to 50. Default 0: the whole trip is charged |
| `stop_cost` | USD a stop is worth avoiding, besides its fuel. Default 18; 0 gives the cheapest fuel whatever the stops |

The answer starts with a summary (distance, fuel cost, gallons, stops), then the stops in route
order with their station, gallons, price and cost, a GeoJSON map, and the time of each step
([ADR 0030](docs/adr/0030-route-response-contract.md)). Errors share one body,
`{"error": {"code", "message"}}`, with 400 for an input that cannot be used, 422 when no plan
exists, and 502, 503 or 504 when the routing service fails, is busy or is slow. This contract is
stable since version 1.0.0: a change to it needs a new major version.

## How it works

1. **Resolve** the start and finish locally: the Census Gazetteer for `City, ST`, and a committed
   outline of the contiguous states for `lat,lon` ([ADR 0006](docs/adr/0006-origin-and-destination-resolution.md),
   [ADR 0025](docs/adr/0025-place-resolution-rules.md)). No external call.
2. **Route** with the public OSRM server, once, or from the route cache in PostgreSQL. Calls are
   paced to one per second across all server workers ([ADR 0005](docs/adr/0005-routing-provider.md),
   [ADR 0026](docs/adr/0026-osrm-adapter.md), [ADR 0031](docs/adr/0031-route-cache-pace-and-geometry.md)).
3. **Find the stations along the route**: each of the 6,626 stations of the price list within
   1, 2 or 10 miles of the route, depending on how precisely it was located, gets its mile along
   the route, with NumPy on the full geometry ([ADR 0009](docs/adr/0009-route-corridor-and-linear-referencing.md),
   [ADR 0027](docs/adr/0027-corridor-parameters.md)).
4. **Plan the purchases** exactly: the least fuel cost plus a cost per stop, by dynamic
   programming over exact tank states ([ADR 0007](docs/adr/0007-optimal-refuelling-algorithm.md),
   [ADR 0028](docs/adr/0028-refuelling-model-details.md), [ADR 0029](docs/adr/0029-cost-per-stop.md)).

## Results

### Against the usual greedy plan

The greedy plan stops at the cheapest station within reach and fills the tank. Recorded routes,
empty tank at the start, fuel cost and stops ([ADR 0029](docs/adr/0029-cost-per-stop.md)):

| Route | Greedy | This API (stop cost 18) | Cheapest fuel (stop cost 0) |
|---|---|---|---|
| New York, NY to Los Angeles, CA | USD 862.24, 13 stops | USD 864.51, 7 stops | USD 852.82, 22 stops |
| Chicago, IL to Dallas, TX | USD 311.97, 3 stops | USD 293.61, 3 stops | USD 283.85, 12 stops |
| Dallas, TX to Houston, TX | USD 71.03, 1 stop | USD 71.03, 1 stop | USD 66.10, 3 stops |

With free stops the plan is the cheapest fuel possible, but buys as little as 0.12 gallons to
reach a station a few cents cheaper. With the default stop cost no stop on these routes buys under
2 gallons: it saves 5.9% on Chicago to Dallas with the same stops, and makes 6 fewer stops coast
to coast for USD 2.27 more fuel.

### Speed

Measured on 2026-12-12 by `make benchmark` ([full results](docs/benchmark.md)), on the server of
`make up`:

| | p50 | p95 |
|---|---|---|
| Cached route, 5 routes from 239 to 3,323 miles | 12 to 59 ms | 13 to 108 ms |
| New route (one call to OSRM) | 0.8 to 2.2 s, almost all of it the routing call | |

### Tests

- Every test runs with `make test`, the same command in CI, under branch coverage: 100% on the
  core (optimizer, corridor, place resolution, station data and geolocation, polyline decoding)
  and 99% overall ([ADR 0019](docs/adr/0019-test-coverage-policy.md)).
- The optimizer is checked on every run against an exhaustive search over 1,000 small random
  routes, and against the greedy plan.
- Mutation testing of the optimizer on 2026-12-11: of 451 mutants, 430 killed, 1 timed out and 20
  survived, all 20 equivalent ([report](docs/mutation.md)).
- No test reaches the network: routes are recorded OSRM answers. `make smoke` makes one live call
  and compares it with the recording.

## Key decisions

| Decision | Why | ADR |
|---|---|---|
| OSRM public server, behind a provider interface | No key needed to run the project; long routes work | [0005](docs/adr/0005-routing-provider.md) |
| Places resolved locally, never geocoded per request | One external call per request at most | [0006](docs/adr/0006-origin-and-destination-resolution.md) |
| Exact optimization, not a greedy rule | The greedy plan is not the cheapest (see above) | [0007](docs/adr/0007-optimal-refuelling-algorithm.md) |
| Empty tank by default, fuel to the first station charged | The total is the cost of the whole trip | [0008](docs/adr/0008-initial-fuel.md), [0028](docs/adr/0028-refuelling-model-details.md) |
| Corridor width by location precision | A city point can be miles from its station; an exit point cannot | [0009](docs/adr/0009-route-corridor-and-linear-referencing.md), [0027](docs/adr/0027-corridor-parameters.md) |
| NumPy in memory, no PostGIS | 6,626 static points; 18 ms coast to coast | [0010](docs/adr/0010-in-memory-spatial-filtering.md) |
| A gap longer than a tank is an error, not a partial plan | A client always knows whether a plan is valid | [0011](docs/adr/0011-unreachable-segments-and-errors.md) |
| Stations located offline from OpenStreetMap, by exit, crossing or city | The price list has addresses, not coordinates | [0004](docs/adr/0004-tiered-station-geolocation.md), [0023](docs/adr/0023-geolocation-sources-and-outputs.md), [0024](docs/adr/0024-brand-evidence-and-review-scope.md) |
| A cost per stop | No fleet stops a truck for a tenth of a gallon | [0029](docs/adr/0029-cost-per-stop.md) |
| Routes cached by rounded coordinates, calls paced across workers | Fast repeats, polite use of a free service | [0013](docs/adr/0013-caching-and-latency-measurement.md), [0031](docs/adr/0031-route-cache-pace-and-geometry.md) |

## Known limits

- **Car routing.** OSRM has no truck profile: weight, height and hazmat restrictions are ignored
  ([ADR 0005](docs/adr/0005-routing-provider.md)).
- **Detours are not charged.** A station counts as on the route if it is within its corridor; the
  drive to it and back is not added (at most about 2 miles for exits, 20 for city points).
- **Station locations** have no measured accuracy, only evidence of plausibility (below).
- **Coverage of the price list.** Canadian stations are excluded and California has 8: a route
  into California can end with a long stretch without a station, and a route through Ontario may
  have no plan.
- **The default stop cost** assumes a stop takes a quarter of an hour, at ATRI's 2024 operating
  cost of USD 71.57 per hour without fuel. No source gives the time of a fuel stop.

## Commands

| Command | What it does |
|---|---|
| `make up` | Build and start the API and its PostgreSQL database |
| `make test` | Run the whole test suite with coverage thresholds |
| `make lint` | Lint Python, shell scripts and workflows |
| `make format` | Format Python code |
| `make smoke` | One live call to OSRM, compared with the recording (not part of `make test`) |
| `make benchmark` | Measure the running server cold and cached, write `docs/benchmark.md` |
| `make mutation` | Mutation testing of the optimizer (about 90 seconds) |
| `make osm-extract` | Download the OpenStreetMap extract (11.6 GB, once) to rebuild the station data |
| `make locate-stations` | Rebuild the committed station locations from it (about 11 minutes) |
| `make export-states` | Rebuild the committed area of the contiguous US from it (seconds) |
| `make record-routes` | Re-record the OSRM responses the tests use (three calls to the public server) |
| `make help` | List every target |

## Data sources

- **Fuel prices**: the price list provided with the assessment, committed unmodified in
  `data/` ([notes](docs/dataset.md)).
- **Station locations** are derived from [OpenStreetMap](https://www.openstreetmap.org/copyright)
  data, © OpenStreetMap contributors, available under the
  [Open Database License](https://opendatacommons.org/licenses/odbl/). Snapshot
  `us-260101` of the [Geofabrik](https://download.geofabrik.de/) extract of the US
  ([ADR 0023](docs/adr/0023-geolocation-sources-and-outputs.md)). The area of the contiguous US
  that start and finish points are checked against comes from the same snapshot
  ([ADR 0025](docs/adr/0025-place-resolution-rules.md)).
- **Place names and city points**: the 2026 [US Census Gazetteer](https://www.census.gov/geographies/reference-files/time-series/geo/gazetteer-files.html)
  of places and of county subdivisions, public domain, and OpenStreetMap place nodes for the
  cities the Gazetteer does not list.
- **Routes**: the public [OSRM](https://project-osrm.org/) server, on OpenStreetMap data. The map
  page loads [Leaflet](https://leafletjs.com/) and OpenStreetMap tiles in the browser.

## How reliable are the station locations

The price list has no coordinates. Each station is placed at its highway exit, at the crossing of
the roads in its address, or at its city, and keeps that precision as a field
([report](docs/geolocation.md)).

| Precision | Stations | Any OSM fuel station within 1.5 km | Fuel station of the same brand within 1.5 km |
|---|---|---|---|
| Exit | 3,342 | 95.9% | 43.4% |
| Intersection | 763 | 88.8% | 43.1% |
| City | 2,521 | not measured | not measured |

Percentages are over the computed points, without the 22 stations resolved by review. These
figures are evidence that the points are plausible, not a measured accuracy: no person
audited a sample ([ADR 0024](docs/adr/0024-brand-evidence-and-review-scope.md)). OpenStreetMap
often leaves fuel stations unnamed, so a missing brand match says little.

## Contributing

Commit conventions and the testing rules are in [CONTRIBUTING.md](CONTRIBUTING.md).
