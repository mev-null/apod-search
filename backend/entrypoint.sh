#!/bin/sh
# Start the API server as PID 1. Migrations are not run here: they run once, before the app
# starts, as a separate one-off container (the `migrate` service in docker-compose.yml).
# Extra arguments (e.g. --reload from docker-compose.override.yml) are passed through to uvicorn.
set -e
exec uvicorn apod_search.main:app --host 0.0.0.0 --port 8000 "$@"
