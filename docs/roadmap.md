# Roadmap

What is done, what is next, and what is still open. Updated at the end of every working
session. Decisions live in [the ADRs](adr/README.md). This file only tracks work.

## Open decisions

- [x] Persistence and runtime: PostgreSQL and the app in Docker Compose, uv inside the image ([ADR 0015](adr/0015-persistence-and-runtime.md)).
- [x] How geolocated points are verified: automated checks on all, manual review of flagged
      cases, manual audit of a random sample per tier ([ADR 0004](adr/0004-tiered-station-geolocation.md)).
- [x] Accept ADR 0004 as refined by the pilot: exit tier, intersection tier only without a
      shared stretch, city fallback ([ADR 0004](adr/0004-tiered-station-geolocation.md)).
- [x] OSM data source for the full extraction: a local Geofabrik extract (accepted),
      not Overpass ([ADR 0004](adr/0004-tiered-station-geolocation.md)).
- [x] Release automation: semantic-release and Conventional Commits ([ADR 0016](adr/0016-release-automation.md)).
- [ ] Public deployment: provider, cost cap, rate limiting. Deferred to the end.

## Milestones

### M0. Foundations
- [x] `.gitignore`
- [x] ADR process and first decisions recorded
- [x] Dataset profile (`docs/dataset.md`)
- [x] Git repository initialized, private remote `pjg09/optimal-fuel-stops` connected (no commits yet)
- [ ] Project skeleton: Dockerfile, Compose with PostgreSQL, `pyproject.toml` and `uv.lock`,
      Makefile, non-root user (ADR 0015)
- [x] Release workflow, commit message check (hook and workflow), pinned tooling in `release/` (ADR 0016)
- [x] CI workflow `ci`: commit messages, actionlint, shellcheck, ruff, all in pinned containers,
      plus a weekly scheduled run (ADR 0014, ADR 0015)
- [ ] First commit, then annotated tag `v0.0.1` on it and push both (ADR 0016)
- [ ] Verify `ci` and the release workflow end to end on GitHub after the first push (ADR 0016)
- [ ] Add the test suite to `ci` once the Django project exists (ADR 0014)
- [ ] Dependabot for Docker, GitHub Actions, Python dependencies and npm in `release/`, weekly,
      ignoring `conventional-changelog-conventionalcommits` 10.x (ADR 0015, ADR 0016). The lint
      images in `ci.yml` (`docker run`) are not covered and are checked by hand

### M1. Station data
- [x] Geolocation pilot on 100 random stations, hit rate per tier ([report](geolocation-pilot.md))
- [x] Price list copied to `data/` (SHA-256 `c704371f141ded9c54df6c32d488a0ba2ceb589f88c936c967daa5330e0cd241`)
- [ ] Station import command (normalization rules of ADR 0003)
- [ ] Geolocation command (tiers of ADR 0004) and committed output
- [ ] Verification layer 1: automated checks on every station (ADR 0004)
- [ ] Verification layer 2: manual review of every flagged station (ADR 0004)
- [ ] Verification layer 3: manual audit of about 50 random stations per tier, accuracy with
      confidence interval in the README (ADR 0004)

### M2. Core
- [ ] Place gazetteer and input parsing (ADR 0006)
- [ ] Routing provider interface, OSRM adapter (ADR 0005)
- [ ] Corridor filter and linear referencing (ADR 0009, ADR 0010)
- [ ] Refuelling algorithm with property-based tests (ADR 0007, ADR 0008)
- [ ] Greedy baseline and comparison

### M3. API
- [ ] `GET /api/v1/route` with GeoJSON (ADR 0012)
- [ ] `GET /api/v1/route/map` with Leaflet (ADR 0012)
- [ ] Error mapping (ADR 0011)
- [ ] OpenAPI schema and Swagger UI (ADR 0002)
- [ ] Route cache and timings (ADR 0013)

### M4. Quality and delivery
- [ ] CI running the full suite (ADR 0014)
- [ ] Benchmark script and results in README
- [ ] ORS `driving-hgv` adapter (ADR 0005)
- [ ] README with key decisions table
- [ ] Postman collection
- [ ] Public deployment (if decided)
- [ ] Final freshness pass on every pinned version (ADR 0015)

## Facts to verify before they are published

- [ ] DRF and drf-spectacular support for Django 6.1 (ADR 0002)
- [ ] ORS free quota and `driving-hgv` availability (ADR 0005)
- [ ] Gazetteer file, licence and size (ADR 0006)
- [ ] Literature reference for the fixed-route algorithm (ADR 0007)
- [ ] Dependabot support for `uv.lock` (ADR 0015)
- [ ] Wheels for every dependency on Python 3.15, else use 3.14 (ADR 0015)
- [x] Size of the Geofabrik US extract: 12.3 GB on 2026-12-10 (ADR 0004)
- [ ] osmium availability in a container (ADR 0004)
- [ ] ODbL attribution text for OSM-derived data in the README (ADR 0004)
