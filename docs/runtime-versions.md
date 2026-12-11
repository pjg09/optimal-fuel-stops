# Runtime versions

Every pinned version and the date it was last confirmed as the newest stable release that every
dependency supports ([ADR 0015](adr/0015-persistence-and-runtime.md),
[ADR 0020](adr/0020-project-layout-and-runtime.md)). Update this table on every freshness pass
and whenever a version changes.

| Component | Version | Pinned in | Checked |
|---|---|---|---|
| Python | 3.15.3 (`python:3.15.3-slim-trixie`) | `Dockerfile` | 2026-12-10 |
| uv | 0.13.14 | `Dockerfile`, `Makefile` | 2026-12-10 |
| PostgreSQL | 19.0 (`postgres:19.0-trixie`) | `compose.yaml` | 2026-12-10 |
| Django | 6.1.4 | `uv.lock` | 2026-12-10 |
| Django REST Framework | 3.18.3 | `uv.lock` | 2026-12-10 |
| drf-spectacular | 0.30.0 (declares Django 6.0, tested on 6.1) | `uv.lock` | 2026-12-10 |
| gunicorn | 27.0.1 | `uv.lock` | 2026-12-10 |
| psycopg | 3.3.10 | `uv.lock` | 2026-12-10 |
| NumPy | 2.5.5 (wheels for CPython 3.15) | `uv.lock` | 2026-12-11 |
| pytest / pytest-django | 9.2.0 / 4.14.0 (declares Django 6.0, tested on 6.1) | `uv.lock` | 2026-12-10 |
| coverage / hypothesis | 7.18.0 / 6.170.40 | `uv.lock` | 2026-12-10 |
| ruff | 0.17.7 | `Makefile` | 2026-12-10 |
| shellcheck | 0.12.0 | `Makefile` | 2026-12-10 |
| actionlint | 1.7.12 | `Makefile` | 2026-12-10 |
| osmium-tool | 1.18.0-1 (Debian trixie package) | `Makefile` (`OSMIUM_VERSION`) | 2026-12-10 |
| Debian (osmium tool image) | `debian:trixie-20261123-slim` | `Makefile` (`OSMIUM_BASE_IMAGE`) | 2026-12-10 |
| Node (release tooling) | 26.15.0 | `release.yml` (setup-node) and `Makefile` (`NODE_IMAGE`): change both together | 2026-12-10 |
| semantic-release | 25.0.9 (26.x depends on beta plugins) | `release/package-lock.json` | 2026-12-10 |
| actions/checkout | 7.0.1 (SHA pinned) | workflows | 2026-12-10 |
| actions/setup-node | 7.2.0 (SHA pinned) | `release.yml` | 2026-12-10 |
