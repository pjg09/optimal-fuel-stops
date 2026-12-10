# 0020. Project layout and runtime versions

- Status: Accepted
- Date: 2026-12-10
- Amends: [0015](0015-persistence-and-runtime.md) (where version checks are recorded)

## Context

[0015](0015-persistence-and-runtime.md) decided Docker Compose, PostgreSQL and uv, and asked for
the newest stable Python and PostgreSQL that every dependency supports. [0002](0002-django-and-django-rest-framework.md)
left pending whether DRF and drf-spectacular support Django 6.1. The skeleton has to fix the
versions, the layout of the code and how the server runs.

Checked on 2026-12-10 (PyPI, Docker Hub, GitHub releases):

- Python 3.15.3 is the newest stable release. Every compiled dependency publishes wheels for it
  (`psycopg-binary`, `PyYAML`, `rpds-py`, `hypothesis`, `coverage`), so there is no reason to
  fall back to 3.14.
- DRF 3.18.3 declares support for Django 6.1. drf-spectacular 0.30.0 and pytest-django 4.14.0
  declare support only up to Django 6.0.
- PostgreSQL 19.0 (`postgres:19.0-trixie`) and uv 0.13.14 are the newest releases.

## Options considered

**Layout**

1. **One Django app for everything.** Few files. Business rules end up mixed with views and
   models, and testing the algorithm needs Django.
2. **An HTTP app, domain Django apps created with their features, and a plain Python package for
   the core logic.** `api/` holds views and serializers only. `planner/` holds the refuelling,
   corridor and money logic with no Django imports, so it is tested fast and in isolation, and it
   maps directly to the 100% coverage core of [0019](0019-test-coverage-policy.md). Apps such as
   `stations/`, `places/` and `routing/` are added when their milestone starts.

**Server**

1. **Django's `runserver`.** Auto-reload, but not meant for production, and latency measured on
   it says little about a real deployment.
2. **gunicorn**, with `--reload` set only in the local Compose file. Production-like, so the
   benchmarks of [0013](0013-caching-and-latency-measurement.md) measure the real server.

## Decision

Layout option 2 and gunicorn, with:

- **Versions:** Python 3.15.3, PostgreSQL 19.0, uv 0.13.14, Django 6.1.4, DRF 3.18.3,
  drf-spectacular 0.30.0, gunicorn 27.0.1, psycopg 3.3.10. Ranges in `pyproject.toml`, exact
  versions in `uv.lock`.
- **Django 6.1 support is proven by tests, not by declarations.** `tests/api/test_schema.py`
  generates the OpenAPI schema and renders the docs page, and the whole suite runs under
  pytest-django. They pass on Django 6.1.4, and they will fail if an update breaks either tool.
- **A minimal Django:** a public JSON API with no admin, users or sessions. JSON renderer only,
  OpenAPI docs at `/api/v1/docs`. Settings come from environment variables.
- **The `Makefile` is the only source of commands and of tool image versions.** CI jobs call its
  targets, so local and CI runs are the same command (extends [0017](0017-ci-gates-every-release.md)
  from tests to every check).
- **Version checks are recorded in [`docs/runtime-versions.md`](../runtime-versions.md)**, with
  the date, instead of in ADR 0015, which cannot be edited once accepted.

Verified on 2026-12-10: `make test` builds the image, starts PostgreSQL and passes 4 tests with
100% branch coverage. A module with an untested branch made it fail ("total of 81 is less than
fail-under=90"). `docker compose up` served `/api/v1/health`, `/api/v1/schema` and
`/api/v1/docs` as a non-root user.

## Consequences

- The core can be developed and tested without a database or a web server.
- Each new Django app is a deliberate step, recorded in the roadmap.
- Two tools run on a Django version they have not declared. The tests catch a break, but a fix
  might mean pinning Django to an earlier minor version.
- The IDE does not see the dependencies, which live in the container. Point it at the container
  interpreter, or keep a local environment for editor support only.
