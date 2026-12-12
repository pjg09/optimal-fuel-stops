# Roadmap

What is done, what is next, and what is still open. Updated at the end of every working
session. Decisions live in [the ADRs](adr/README.md). This file only tracks work.

Last updated: 2026-12-12.

## Open decisions

- [ ] Public deployment: provider, cost cap, rate limiting. Deferred to the end.

## Milestones

### M0. Foundations

Done:

- [x] `.gitignore`
- [x] ADR process and decisions 0001 to 0021 recorded
- [x] Dataset profile and provenance (`docs/dataset.md`)
- [x] Private repository `pjg09/optimal-fuel-stops`, first commit tagged `v0.0.1` (ADR 0016)
- [x] `ci` workflow: commit messages, CI policy guard, actionlint, shellcheck, ruff, all in
      pinned containers, plus a weekly scheduled run (ADR 0014, ADR 0015, ADR 0017)
- [x] `release` workflow with semantic-release, pinned tooling in `release/` (ADR 0016)
- [x] Commit message check as a `commit-msg` hook and in `ci`, `style` type added (ADR 0016, ADR 0018)
- [x] `CONTRIBUTING.md`: commit format, splitting changes, tests and coverage
- [x] CI policy guard `scripts/check-ci-policy.sh`: release gating, single test command,
      coverage thresholds, ratchet and pragmas (ADR 0017, ADR 0019)
- [x] `ci` and `release` verified on GitHub on the path that releases nothing (2026-12-10)

Project skeleton (ADR 0015, ADR 0020):

- [x] Dockerfile (Python 3.15.3, uv 0.13.14, non-root user with the host UID), Compose with
      PostgreSQL 19.0, `pyproject.toml` and `uv.lock`
- [x] Django 6.1 project (`config/`, `api/`, `planner/`) with DRF, drf-spectacular and a health
      endpoint, served by gunicorn
- [x] `Makefile` as the only source of commands and tool images (`up`, `test`, `lint`, `format`,
      `policy`, `lock`, `shell`, `hooks`)
- [x] `make test`: suite under branch coverage, `COVERAGE_MIN` 90 overall and `COVERAGE_CORE_MIN`
      100 on `planner/*`, gate proven to fail on an untested branch (ADR 0017, ADR 0019)
- [x] `ci` jobs call `make` targets, plus a `test` job with the coverage table in the job summary
- [x] Dependabot configured for uv, Docker, Compose, GitHub Actions and npm in `release/`.
      It ignores Python minor upgrades, PostgreSQL majors, semantic-release 26 and the preset
      10.x (ADR 0015, ADR 0016). Its first two pull requests (#1 Python 3.16 alpha, #2
      semantic-release 26) were closed for those reasons
- [x] Commands and layout in `CLAUDE.md` and the README, versions in `docs/runtime-versions.md`
- [x] `test` job verified on GitHub (2026-12-10)
- [x] First release `v0.1.0` (health endpoint). The automatic run failed pushing a git note,
      after the tag and the `CHANGELOG.md` commit; the GitHub release and the note were completed
      by hand (2026-12-10)
- [x] Release `v0.2.0` (stations with their locations) ran end to end with no manual step,
      git note included: the `v0.1.0` failure did not repeat (2026-12-11)
- [x] `release-check` job: real releases against a local remote with the pinned tooling (ADR 0021)
- [ ] Confirm Dependabot reads `compose.yaml` and `uv.lock` (it already read the Dockerfile and
      `release/package.json`)

### M1. Station data

- [x] Geolocation pilot on 100 random stations, hit rate per tier ([report](geolocation-pilot.md))
- [x] Price list committed in `data/` (SHA-256 `c704371f141ded9c54df6c32d488a0ba2ceb589f88c936c967daa5330e0cd241`)
- [x] Station import command: normalization rules of ADR 0003, table rebuilt on every start
      (ADR 0022)
- [x] Geofabrik US extract `us-260101` filtered locally with osmium 1.18 in a container,
      `make osm-extract` (ADR 0004, ADR 0023)
- [x] Geolocation command `make locate-stations` and committed output with `location_precision`:
      3,342 exit, 763 intersection, 2,521 city ([report](geolocation.md))
- [x] Stations table loads the committed locations on every start (all 6,626 stations)
- [x] Verification layer 1: automated checks on every station, 871 flagged (ADR 0004)
- [x] Brand evidence settles disagreeing tiers and shared stretches (ADR 0024)
- [x] Verification layer 2, reduced: the 22 stations without a city point resolved by agent
      review in `data/geolocation/overrides.csv`; no manual review of the rest (ADR 0024)
- [x] Verification layer 3 replaced by fuel station evidence in the README, no manual audit
      (ADR 0024)

### M2. Core

- [x] Place gazetteer and input parsing, contiguous US area from the OSM snapshot (ADR 0006,
      ADR 0025)
- [x] Routing provider interface, OSRM adapter, recorded fixtures (ADR 0005, ADR 0026)
- [x] Corridor filter and linear referencing on the full geometry, 18 ms coast to coast
      (ADR 0009, ADR 0010, ADR 0027)
- [x] Refuelling algorithm, checked against an exhaustive search on every run (ADR 0007, ADR 0008,
      ADR 0028)
- [x] Greedy baseline and comparison on the recorded routes: 1.1% to 9.0% cheaper (ADR 0028)
- [x] A cost per stop, USD 18 by default, minimised exactly: no stop under 2 gallons on the
      recorded routes (ADR 0029)
- [ ] Each core module added to `COVERAGE_CORE_PATHS` in the commit that creates it (ADR 0019)

### M3. API

- [x] `GET /api/v1/route` with GeoJSON, contract of ADR 0030 (ADR 0012)
- [x] `GET /api/v1/route/map` with Leaflet 1.9.4 (ADR 0012, ADR 0031)
- [x] Error mapping, one error body (ADR 0011, ADR 0030)
- [x] OpenAPI schema and Swagger UI for the route endpoint (ADR 0002)
- [x] Route cache, one call per second across workers, timings and `Server-Timing`, worker
      warm-up (ADR 0013, ADR 0031)

### M4. Quality and delivery

- [x] Smoke test against the live routing server: `make smoke` and the manual `smoke` workflow,
      not part of `make test`, not gating releases (ADR 0014, ADR 0017)
- [x] Mutation testing of the optimizer: `make mutation` and the manual `mutation` workflow,
      430 of 451 mutants killed, 1 timed out, 20 equivalent ([report](mutation.md)) (ADR 0019)
- [x] Benchmark: `make benchmark`, results in the README and [docs/benchmark.md](benchmark.md)
      (ADR 0013)
- [ ] ORS `driving-hgv` adapter: deferred, the service is migrating and its sign-up did not load
      on 2026-12-12 (ADR 0005, ADR 0032)
- [x] README with key decisions table, results and known limits
- [x] Postman collection in `postman/`
- [ ] Public deployment (if decided)
- [x] Freshness pass on every pinned version on 2026-12-11: only hypothesis moved (ADR 0015)
- [x] Release `1.0.0` on 2026-12-12: a commit whose `BREAKING CHANGE:` footer declares the API
      contract of ADR 0030 stable (ADR 0016)
- [x] Repository made public on 2026-12-12, after checking that nothing private is tracked
- [x] Map page checked in a browser on 2026-12-12: OpenStreetMap tiles needed a Referer, fixed

## Facts to verify before they are published

- [x] DRF and drf-spectacular support for Django 6.1: DRF declares it, drf-spectacular is proven
      by tests (ADR 0020)
- [ ] ORS free quota and `driving-hgv` availability: 2,000 directions a day on the plans page,
      truck profile not confirmed (ADR 0032)
- [x] Gazetteer file, licence and size: 2026 Census Gazetteer of places, public domain, 1.2 MB
      zipped, committed in `data/gazetteer/` (ADR 0006, ADR 0023)
- [x] Literature reference for the fixed-route algorithm: Khuller, Malekian and Mestre, ESA 2007
      (ADR 0028)
- [ ] Dependabot updates `uv.lock` and `compose.yaml` (both ecosystems are supported, the files
      they read are not confirmed) (ADR 0015)
- [x] Wheels for every dependency on Python 3.15: all published (ADR 0020)
- [x] Size of the Geofabrik US extract: 12.3 GB on 2026-12-10 (ADR 0004)
- [x] osmium availability in a container: `osmium-tool` 1.18.0-1 in Debian trixie (ADR 0023)
- [x] mutmut 3.10.0 declares and runs on Python 3.15 (ADR 0019)

## Known gaps

- No measured accuracy of the station locations: no person reviewed the flagged stations or
  audited a sample (ADR 0024). The README reports fuel station evidence instead.
- Exit and intersection tiers disagree in 8.9% of the stations where both apply (0 of 11 in the
  pilot). 53 of them, and 229 shared-stretch stations, stay at their city ([report](geolocation.md)).
- `make locate-stations` takes 11 minutes on one core. Acceptable for an offline step, not
  optimised further.
- The coverage ratchet does not notice a module removed from `COVERAGE_CORE_PATHS`: the
  threshold stays at 100% while the core shrinks. Code review has to catch it (ADR 0019).
- `v0.0.1` is a tag without a GitHub release page.
- The price list has 8 stations in California: a route into the state can end with a long stretch
  without one (the last 238 miles of New York to Los Angeles).
- The default cost per stop assumes a stop takes a quarter of an hour; no source gives the time
  of a fuel stop. With it, New York to Los Angeles spends USD 2.27 more on fuel than the greedy
  plan to make 6 fewer stops (ADR 0029).
- drf-spectacular and pytest-django do not declare support for Django 6.1. The tests prove they
  work today. A break would show up in CI (ADR 0020).
