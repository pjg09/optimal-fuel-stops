# CLAUDE.md

Guidance for Claude Code in this repository.

## Project

A Django API that takes a start and a finish location in the contiguous US and returns the
route, the cost-optimal fuel stops along it (500 mile range, 10 mpg) and the total fuel cost,
using a provided list of truck stop prices. The routing API is called at most once per request.

## Where things are

- `docs/adr/` holds every design decision. Read the relevant ADRs before changing behaviour.
- `docs/roadmap.md` tracks what is done, next and open. Update it at the end of a session.
- `docs/dataset.md` documents the price list, with verified counts.
- `docs/geolocation.md` reports how stations were located, with the figures of the last run.
- `CONTRIBUTING.md` defines how to commit. Read it before every commit.
- `docs/runtime-versions.md` lists every pinned version with the date it was checked.

## Layout (ADR 0020)

- `config/`: Django settings (from environment variables), root URLs, WSGI and ASGI entry points,
  and the gunicorn hook that loads each worker's data before its first request (ADR 0031).
- `api/`: the HTTP layer only. `views.py` and `serializers.py` for `/api/v1/route` and its map page
  (`templates/`), `errors.py` for the error bodies, `planning.py` to call the steps in order and
  time them (ADR 0030). No business logic.
- `planner/`: the core logic in plain Python, no Django imports. 100% branch coverage. The
  corridor filter and linear referencing in NumPy (`corridor.py`, ADR 0009, ADR 0010, ADR 0027),
  the simplified geometry of the response (`simplify.py`), the assembled trip (`trip.py`),
  the refuelling plans (`refuelling.py`: the optimum with a cost per stop, the free-stop rule that
  checks it, and the greedy baseline) and their cost in exact decimals (`money.py`) (ADR 0007,
  ADR 0008, ADR 0028, ADR 0029).
- `stations/`: the station model and the `import_stations` command that runs on every start
  (ADR 0022). In plain Python and part of the 100% core: the normalization rules of ADR 0003
  (`normalization.py`), the reader of the committed locations (`locations.py`) and the
  geolocation of ADR 0004 and ADR 0023 (`geolocation/`), run offline by `locate_stations`.
  `arrays.py` builds the NumPy arrays of the corridor from the table, once per process.
- `places/`: resolution of start and finish locations (ADR 0006, ADR 0025). In plain Python and
  part of the 100% core: `parsing.py`, `gazetteer.py`, `territory.py` and `resolution.py`. The
  Gazetteer and the area are loaded once per process by `loading.py`. `export_states` writes the
  area offline.
- `data/`: the price list, the Census Gazetteer, the committed station locations, the area of
  the contiguous US and the geolocation review files. `data/raw/` holds downloads and is
  ignored by git.
- `tests/`: mirrors the packages it tests. pytest discovers everything under it.
- `routing/`: the routing provider interface and the OSRM adapter (ADR 0005, ADR 0026). The
  polyline decoder (`polyline.py`) is part of the 100% core. `cache.py` caches routes in
  PostgreSQL and paces calls to one per second across workers (ADR 0031). `record_routes` is the
  only command that calls OSRM on purpose, to record the fixtures in `tests/fixtures/osrm/`.
- `scripts/`: the CI checks, the OSM extraction run by `make osm-extract`, and the
  geolocation pilot (kept as evidence, not rerun).
- `release/`: pinned Node tooling for semantic-release. Not part of the application.

## Commands

Every task is a `make` target and runs in a container. CI calls the same targets.

| Command | What it does |
|---|---|
| `make up` | Build and start the API (`http://localhost:8000/api/v1/docs`) and PostgreSQL |
| `make test` | Whole suite with coverage thresholds (the release gate) |
| `make lint` | ruff, shellcheck and actionlint |
| `make format` | ruff format (commit the result as a separate `style` commit) |
| `make policy` | CI and coverage policy guard |
| `make release-check` | Real releases against a local remote with the pinned release tooling |
| `make lock` | Update `uv.lock` after editing dependencies in `pyproject.toml` |
| `make shell` | Bash in a new app container (`python manage.py ...` from there) |
| `make osm-extract` | Download the pinned OpenStreetMap extract (11.6 GB, once) and export its layers |
| `make locate-stations` | Locate every station and rewrite the committed outputs (about 11 min) |
| `make export-states` | Rewrite `data/contiguous_states.geojson` from the OSM extract (seconds) |
| `make record-routes` | Call the public OSRM server once per route and rewrite the fixtures |
| `make smoke` | One live OSRM call compared with the recording; not in `make test`, never gating |
| `make benchmark` | Measure the server of `make up` cold and cached, rewrite `docs/benchmark.md` |
| `make mutation` | Mutation testing of the optimizer with mutmut; on demand, never gating |
| `make hooks` | Enable the commit message hook in a fresh clone |

## Runtime (ADR 0015, ADR 0020)

- Everything runs in Docker Compose: the app and PostgreSQL. `docker compose up` is the single
  entry point, and `make` targets wrap every task. Do not add a second way to run the project.
- Dependencies live in `pyproject.toml` and `uv.lock`. Change them, run `make lock`, and commit
  both files together.
- Pin exact versions: base images with patch version, the uv image, PostgreSQL, Python packages
  through the lock file, tool images in the `Makefile`. Never use `latest` tags.
- Use the newest stable Python and PostgreSQL that every dependency supports. When touching the
  runtime, re-check against endoflife.date and PyPI and record the date in
  `docs/runtime-versions.md`.
- A deprecated, end-of-life or outdated runtime component is a bug: fix it or raise it, do not
  work around it.

## Rules

- **Language.** Everything in the repository is in English: code, comments, docstrings, docs,
  ADRs, commit messages. The only exception is the author's private, git-ignored notes.
- **Decisions before code.** A non-obvious behaviour needs an ADR. New ADRs start as `Proposed`.
  Only the author accepts them. Accepted ADRs are never edited, they are superseded.
- **Verify, then claim.** Do not say something works without running it. Show failing output
  as it is. Facts written in docs (versions, limits, counts) carry the date they were checked.
- **The author must be able to explain every line.** Prefer plain, readable code over clever
  code. No dependency without a reason recorded somewhere.
- **No network in tests.** Routing responses are recorded fixtures (`make record-routes`), and
  `tests/conftest.py` makes any socket connection fail.
- **CI gates every release and runs exactly the local tests (ADR 0017).** `make test` is the
  only way to run the suite, locally and in the `test` job of `ci`. Every new test must run under
  `make test`, and pytest must discover it without editing the workflow. Never select or skip
  tests in CI (`-k`, `-m`, `--deselect`, checks on `CI` or `GITHUB_ACTIONS`), never call `pytest`
  from the workflow, never let a gating step fail (`continue-on-error`, `|| true`). Any check that
  must block a release is a job in `ci.yml`, not a separate workflow. A red `ci` means no
  release. `scripts/check-ci-policy.sh` enforces this in CI; run it before pushing changes to
  workflows, the `Makefile` or tests. The only exception is the live routing smoke test, which
  is not part of `make test` and does not gate releases.
- **Coverage (ADR 0019).** Branch coverage: 100% on the core (refuelling algorithm, corridor and
  linear referencing, address parsing and geolocation tiers, money calculations), 90% overall,
  enforced inside `make test`. Thresholds never go down. A new core module joins
  `COVERAGE_CORE_PATHS` in the commit that creates it. `# pragma: no cover` only with a reason on
  the same line. Details in `CONTRIBUTING.md`.
- **External services are used politely.** The public OSRM server: at most one request per
  second, an identifying User-Agent, results cached. OpenStreetMap data comes only from the
  pinned Geofabrik snapshot (`make osm-extract`). Bulk data work happens offline in management
  commands, never inside a request.
- **Generated data is reproducible.** Any committed dataset produced by a script must be
  rebuildable by a command in this repository.
- **Station data.** Never edit generated files in `data/` by hand (`station_locations.csv`,
  `contiguous_states.geojson`, `data/geolocation/*` except `overrides.csv`). Change the code or
  `overrides.csv` and run `make locate-stations` (or `make export-states` for the area). An
  override written by Claude says "agent review" in its reason. Nothing may claim a manual
  review or a measured accuracy of locations (ADR 0024).
- **Original work.** Do not copy code or structure from other public solutions to this
  exercise.
- **Git.** Do not commit, push or create remotes unless asked.
- **Read `CONTRIBUTING.md` before every commit.** It is the single source of truth for commit
  messages (types, scopes, description, lengths, breaking changes, forbidden trailers). Read it
  in full before writing the first commit of a session, and check the message against it before
  each commit. A malformed message is silently ignored by semantic-release (ADR 0016). No AI
  attribution of any kind, and never `--no-verify`. `scripts/check-commit-message.sh` enforces
  the format as a `commit-msg` hook (`git config core.hooksPath .githooks`) and in CI.
- **Releases are automatic.** Never create tags, GitHub releases or edit `CHANGELOG.md` by hand.
  After a release, `main` gets a `chore(release)` commit: pull before pushing again.
