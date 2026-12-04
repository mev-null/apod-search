#!/bin/sh
# Apply migrations, then hand PID 1 to uvicorn. Extra arguments (e.g. --reload from
# docker-compose.override.yml) are passed through to uvicorn.
set -e
alembic -c apod_search/alembic.ini upgrade head
exec uvicorn apod_search.main:app --host 0.0.0.0 --port 8000 "$@"
