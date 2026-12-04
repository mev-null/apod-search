# NASA APOD Semantic Search

[![CI](https://github.com/mev-null/vector-search/actions/workflows/ci.yml/badge.svg)](https://github.com/mev-null/vector-search/actions/workflows/ci.yml)
![Python 3.12+](https://img.shields.io/badge/Python-3.12%2B-blue.svg)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

Search NASA's [Astronomy Picture of the Day](https://apod.nasa.gov/apod/astropix.html) archive
in plain language — *"a spiral galaxy seen face-on"*, *"aurora over a frozen lake"* — and get
the pictures whose descriptions mean that, not just the ones that contain those words.

FastAPI · SQLAlchemy 2.0 · PostgreSQL + pgvector (HNSW, cosine) · fastembed (ONNX, no GPU, no API key) · Alembic · Docker Compose

```bash
curl -s localhost:8000/search \
  -H 'content-type: application/json' \
  -d '{"query": "a spiral galaxy seen face-on", "limit": 3}' | jq
```
```json
[
  {
    "id": "0192a9c4-3e6b-7d1a-9f1e-2b0c8e5a7d21",
    "title": "NGC 1232: A Grand Design Spiral Galaxy",
    "explanation": "Galaxies are fascinating not only for what is visible, but for what is invisible ...",
    "image_url": "https://apod.nasa.gov/apod/image/2501/NGC1232_VLT_960.jpg",
    "published_on": "2025-01-14",
    "score": 0.71
  }
]
```

## How it works

```mermaid
flowchart LR
    subgraph ingest["Ingest (python -m apod_search.entrypoints.cli)"]
        NASA["NASA APOD Basic JSON API<br/>date_from … date_to, 25 per page"] -->|images only| IMP["import_pictures"]
    end
    subgraph api["FastAPI (apod_search/)"]
        POST["POST /pictures"] --> EMB
        IMP --> EMB["fastembed<br/>all-MiniLM-L6-v2 · 384-d · L2-normalised"]
        Q["POST /search {query, limit}"] --> EMB
        EMB -->|upsert on published_on| PG[("PostgreSQL 16 + pgvector<br/>astronomy_pictures(embedding vector(384))<br/>HNSW · vector_cosine_ops")]
        EMB -->|"ORDER BY embedding <=> q LIMIT n"| PG
        PG --> RES["[{title, image_url, published_on, explanation, score}]"]
    end
```

1. **Ingest** — the ingest command pages through the APOD Basic JSON API for a date range, keeps
   `media_type == "image"`, turns each HTML `explanation` into plain text, embeds it, and upserts on `published_on` (APOD publishes one picture per day, so the
   publication date is the natural key; re-running the ingest never duplicates). `POST /pictures` takes the same path for single pictures.
2. **Query** — embed the query with the *same* model instance (one `Embedder` dependency for both
   paths, so read and write can never drift), then `ORDER BY embedding <=> :q` — cosine distance
   served by an HNSW index. `score = 1 − distance`.
3. **Schema** — SQLAlchemy 2.0 declarative models, Alembic migrations, `CREATE EXTENSION vector` in the baseline.
   Migrations run automatically when the container starts.

## Quick start

Requirements: Docker with the compose plugin. No GPU, no API key for searching.

```bash
cp .env.example .env                 # defaults work out of the box, except:
# administrators' key for writes (required); fills only an empty API_KEY=, so re-running is a no-op
sed -i.bak "s/^API_KEY=\$/API_KEY=$(openssl rand -hex 32)/" .env && rm .env.bak
docker compose up -d --build         # db (pgvector), migrate (one-off), then app
curl -s localhost:8000/health        # {"status":"ok","db":"ok"}

# Ingest the last 30 days of pictures in a one-off container (no NASA API key needed)
docker compose run --rm ingest --days 30

open http://localhost:8000/docs      # interactive API docs (Swagger UI)
```

The same with the Makefile: `make up`, then `make load` (`make load DAYS=7` for another range).

To backfill years of pictures pass `--start 2015-01-01 --end 2015-12-31`. The ingest reads
NASA's APOD Basic JSON API (`science.nasa.gov/wp-json/wp/v2/apod-basic`, documented in the
[APOD Feed And API User Guide](https://api.nasa.gov/assets/files/apod/APOD-APIs-and-RSS-info.pdf)),
which replaced `api.nasa.gov/planetary/apod` in 2026 and needs no API key.

## API

| Method | Path | Body / params | Returns |
|---|---|---|---|
| `GET` | `/health` | – | `{"status":"ok","db":"ok"}`, `503` if the DB is unreachable |
| `POST` | `/search` | `{"query": str, "limit": 1‑100 = 10}` | results ordered by similarity, each with `score` |
| `POST` | `/pictures` | `[{title, explanation, image_url, published_on}]` | `201` created/updated rows — **upsert on `published_on`**, one transaction |
| `GET` | `/pictures` | `?limit=1‑100&offset=0` | rows, newest `published_on` first |
| `GET` | `/pictures/{picture_id}` | – | one row or `404` |
| `DELETE` | `/pictures/{picture_id}` | – | `204` or `404` |

Writes (`POST /pictures`, `DELETE /pictures/{picture_id}`) are for administrators: they require
the header `X-API-Key` matching `API_KEY`, otherwise `401`. The app refuses to start without
`API_KEY`. In Swagger UI use **Authorize**. Reads, `/search` and `/health` are public. Invalid input is a `422` with field errors,
never a `500`.

Every error is `application/problem+json` ([RFC 9457](https://www.rfc-editor.org/rfc/rfc9457)) with a
stable `code` to branch on: `validation_error`, `unauthorized`, `picture_not_found`, `not_found`,
`method_not_allowed`, `bad_request`, `storage_unavailable` / `embedding_unavailable` (`503` with
`Retry-After`) and `internal_error`. `/docs` lists the errors of each route.

## Development

Requirements: Python 3.12+, [uv](https://docs.astral.sh/uv/), Docker, make. `make` alone lists
every target.

```bash
uv sync --group dev                  # dev dependencies
make dev                             # app with ./apod_search mounted and uvicorn --reload (+ db)
make logs                            # follow the app logs
make test                            # contract suite (starts the db; creates apod_test on first run)
make test-all                        # also the slow test: downloads the real model (~90 MB), checks 384-d
make fmt                             # ruff format + auto-fix; `make lint` only checks
make check                           # what CI runs: lint (ruff, pyright, import-linter), alembic upgrade + check, tests
make revision m="describe change"    # autogenerate a migration, then review it
make migrate                         # apply migrations to the local database
make psql                            # psql inside the db container
```

`make dev` copies `docker-compose.override.yml.example` to `docker-compose.override.yml`
(gitignored) on first use; edit the copy for personal settings. Host-side Alembic commands
connect through `HOST_DATABASE_URL` (default `postgresql://apod:apod@localhost:5432/apod`),
because `DATABASE_URL` in `.env` names the compose host `db`. Migration file names and
`Create Date` are rendered in UTC (`timezone = UTC` in `apod_search/alembic.ini`).

Tests talk to a real PostgreSQL (`TEST_DATABASE_URL`, default
`postgresql://apod:apod@localhost:5432/apod_test`) but never load the embedding model: the
`get_embedder` dependency is swapped for a deterministic fake, so the suite is fast and offline.
CI runs the same steps against a `pgvector/pgvector:pg16` service container and also builds the
Docker image.

```
.
├── apod_search/
│   ├── main.py            re-exports the app (uvicorn target apod_search.main:app)
│   ├── config.py          pydantic-settings: DB URLs, API_KEY, EMBEDDING_*, NASA_APOD_URL
│   ├── domain/            entities and business rules: plain dataclasses, standard library only
│   ├── service_layer/     services.py (ingest/import/search/list/get/delete use cases), ports.py
│   │                      (PictureRepository, UnitOfWork, Embedder, PictureSource as Protocols), errors.py
│   ├── adapters/          orm.py (AstronomyPictureRecord), repository.py (upsert, cosine search),
│   │                      unit_of_work.py, database.py (engine), embeddings.py (fastembed),
│   │                      apod_client.py (NASA APOD: paged range query, HTML → text, retries)
│   ├── entrypoints/       app.py (FastAPI app, lifespan: model warm-up + dimension check),
│   │                      dependencies.py (composition root, API key), errors.py (Problem Details),
│   │                      schemas.py (Pydantic v2), routers/ (search, pictures, health),
│   │                      cli.py (ingest command)
│   └── migrations/        Alembic (baseline creates the extension, table and HNSW index)
├── tests/                 unit/ (no database); integration/ = adapters on real Postgres; e2e/ = HTTP contract suite (httpx ASGI client, real Postgres, fake embedder)
├── docker-compose.yml     db (pgvector), migrate (one-off `alembic upgrade head`), app,
│                          ingest (one-off, `tools` profile)
├── docker-compose.override.yml.example   dev: source bind mount + uvicorn --reload
├── Dockerfile             python:3.12-slim + uv, non-root
├── entrypoint.sh          uvicorn (migrations are not run here)
├── Makefile               developer shortcuts (`make` lists them)
└── .env.example           every variable, with defaults that work
```

## Design notes

- **Why fastembed** — the original build used `sentence-transformers` (PyTorch, >1 GB image);
  fastembed runs the same `all-MiniLM-L6-v2` weights on ONNX Runtime in ~90 MB with no API key,
  which keeps "anyone can `docker compose up`" true. The dimension (384) is asserted at start-up
  against the DB column so the model cannot be swapped without a migration.
- **Cosine + HNSW** — embeddings are L2-normalised on write, the query uses `<=>`
  (`cosine_distance`) and the index is built with `vector_cosine_ops`; operator and opclass must
  match or Postgres falls back to a sequential scan.
- **Upsert on `published_on`** — ingest is idempotent and atomic (one transaction per batch), so a
  half-failed load never leaves partial rows.
- **Migrations as a separate step** — a one-off `migrate` container runs `alembic upgrade head`
  and the app starts only after it succeeds, so several app replicas never migrate concurrently
  (on ECS: a one-off task before the deployment). CI runs `alembic check` so the models and the
  migrations cannot drift.

## License

MIT — see [LICENSE](LICENSE). Images and text returned by the API belong to their respective
owners and are served from NASA APOD; see [APOD image permissions](https://apod.nasa.gov/apod/lib/about_apod.html#srapply).
