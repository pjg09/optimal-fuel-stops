# Optimal Fuel Stops

A Django API that takes a start and a finish location in the contiguous US and returns the route,
the cost-optimal places to refuel along it for a truck with a 500 mile range at 10 miles per
gallon, and the total fuel cost.

> Work in progress. The plan and its status are in [docs/roadmap.md](docs/roadmap.md), and every
> design decision is recorded in [docs/adr](docs/adr/README.md).

## Quick start

The only requirement is Docker (with Compose).

```bash
make up
```

Then open the API docs at <http://localhost:8000/api/v1/docs>, or ask for a route:

```bash
curl "http://localhost:8000/api/v1/route?start=Chicago,%20IL&finish=Dallas,%20TX"
```

and see it on a map at <http://localhost:8000/api/v1/route/map?start=Chicago,%20IL&finish=Dallas,%20TX>.
`start` and `finish` take `City, ST` or `lat,lon`; `start_fuel_gallons` (default 0) and
`stop_cost` (USD per stop, default 18) are optional
([ADR 0030](docs/adr/0030-route-response-contract.md)).

## Commands

| Command | What it does |
|---|---|
| `make up` | Build and start the API and its PostgreSQL database |
| `make test` | Run the whole test suite with coverage thresholds |
| `make lint` | Lint Python, shell scripts and workflows |
| `make format` | Format Python code |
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
- **Place names**: the 2026 US Census Gazetteer of places, public domain.
- **City points**: the 2026 [US Census Gazetteer](https://www.census.gov/geographies/reference-files/time-series/geo/gazetteer-files.html)
  of places and of county subdivisions, public domain, and OpenStreetMap place nodes for the
  cities the Gazetteer does not list.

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
