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

Then open the API docs at <http://localhost:8000/api/v1/docs>.

## Commands

| Command | What it does |
|---|---|
| `make up` | Build and start the API and its PostgreSQL database |
| `make test` | Run the whole test suite with coverage thresholds |
| `make lint` | Lint Python, shell scripts and workflows |
| `make format` | Format Python code |
| `make help` | List every target |

## Data sources

- **Fuel prices**: the price list provided with the assessment, committed unmodified in
  `data/` ([notes](docs/dataset.md)).
- **Station locations** are derived from [OpenStreetMap](https://www.openstreetmap.org/copyright)
  data, © OpenStreetMap contributors, available under the
  [Open Database License](https://opendatacommons.org/licenses/odbl/). Snapshot
  `us-260101` of the [Geofabrik](https://download.geofabrik.de/) extract of the US
  ([ADR 0023](docs/adr/0023-geolocation-sources-and-outputs.md)).
- **City points**: the 2026 [US Census Gazetteer](https://www.census.gov/geographies/reference-files/time-series/geo/gazetteer-files.html)
  of places, public domain.

## Contributing

Commit conventions and the testing rules are in [CONTRIBUTING.md](CONTRIBUTING.md).
