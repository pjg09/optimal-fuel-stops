#!/usr/bin/env bash
# Prepares the database before the server starts. One-off commands (tests, shells) skip it.
set -euo pipefail

if [[ "${1:-}" == "gunicorn" ]]; then
  python manage.py migrate --no-input
  python manage.py createcachetable
fi

exec "$@"
