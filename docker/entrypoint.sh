#!/usr/bin/env bash
# Prepares the database and loads the stations before the server starts (ADR 0015, ADR 0022).
# One-off commands (tests, shells) skip it.
set -euo pipefail

if [[ "${1:-}" == "gunicorn" ]]; then
  python manage.py migrate --no-input
  python manage.py createcachetable
  python manage.py import_stations
fi

exec "$@"
