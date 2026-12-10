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

## Contributing

Commit conventions and the testing rules are in [CONTRIBUTING.md](CONTRIBUTING.md).
