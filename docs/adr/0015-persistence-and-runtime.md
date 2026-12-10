# 0015. Persistence and runtime environment

- Status: Accepted, amended by [0020](0020-project-layout-and-runtime.md) (where version checks are recorded)
- Date: 2026-12-10

## Context

The data is static and small: 6,626 stations and a place gazetteer, loaded into memory at
startup ([0010](0010-in-memory-spatial-filtering.md)). The only data written at request time is
the route cache ([0013](0013-caching-and-latency-measurement.md)). A reviewer must be able to
run the project with as little setup as possible, and CI must run the same environment that
development does.

Versions checked on 2026-12-10: Python 3.15.3 is the newest stable release (endoflife.date),
Django 6.1.4 declares support for Python 3.12 to 3.15 (PyPI classifiers), PostgreSQL 19.0 is the
newest major. Whether every other dependency ships wheels for Python 3.15 was not checked.

## Options considered

1. **SQLite, run locally with uv and `pyproject.toml`.** No database service. Needs Python 3.12+
   on the reviewer's machine. Each server process keeps its own cache. Development, CI and the
   reviewer can each end up with a different Python and different system libraries.
2. **PostgreSQL and the app in Docker Compose, dependencies locked with uv inside the image.**
   One command builds, migrates, loads the data and serves. Cache shared by all workers in the
   database. Same engine as a production Django deployment. Needs Docker, iteration inside
   containers is slower, and the IDE must be pointed at the container interpreter (or a local
   virtualenv used only for editor support).
3. **Option 2 plus Redis for the cache.** One more service for a cache the database can hold.

Docker and uv are not alternatives. The image fixes the operating system and Python. `uv.lock`
fixes every library, including transitive ones. Without a lock file, two builds of the same
image can install different libraries.

## Decision

Option 2.

- `docker compose up` is the single entry point. It builds the image, waits for the database,
  migrates, loads the committed station data and serves the API.
- PostgreSQL is the database and the cache backend (Django `DatabaseCache`). No Redis.
- `pyproject.toml` and `uv.lock` are the source of truth for dependencies. uv installs them
  inside the image from the lock file.
- A `Makefile` gives one command per task (`make up`, `make test`, `make lint`, `make bench`),
  each one running inside the containers.
- The app container runs as a non-root user whose UID matches the host user, so files created
  through the bind mount are not owned by root.
- CI builds the same image and runs the whole suite inside it.

### Keeping the runtime current

- Use the newest stable Python and PostgreSQL majors that every dependency supports. Checked
  when the skeleton is created and at every update, against endoflife.date and PyPI, with the
  date of the check recorded here.
- Pin exact versions everywhere: base image tags with patch version, the uv image, PostgreSQL,
  and Python packages through `uv.lock`. No `latest` tags.
- Dependabot opens weekly update pull requests for the Docker images, GitHub Actions and Python
  dependencies. CI must pass on each before it is merged.
- CI also runs on a weekly schedule, rebuilding the image from scratch, so a deprecated or
  broken base image shows up even when no code changed.
- Before delivery, a final pass confirms every pinned version is still the newest supported one.

## Consequences

- The reviewer, CI and development run exactly the same thing. The only prerequisite is Docker.
- No second path (SQLite without Docker) to maintain or leave untested.
- Rebuilding after a dependency change takes longer than a local `uv sync`.
- Pending: confirm Dependabot support for `uv.lock`, and wheel availability of every dependency
  on Python 3.15, before fixing the Python version. Neither verified yet.
