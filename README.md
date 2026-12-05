# NASA APOD Semantic Search

[![CI](https://github.com/mev-null/vector-search/actions/workflows/ci.yml/badge.svg)](https://github.com/mev-null/vector-search/actions/workflows/ci.yml)
![Python 3.12+](https://img.shields.io/badge/Python-3.12%2B-blue.svg)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

Search NASA's [Astronomy Picture of the Day](https://apod.nasa.gov/apod/astropix.html) archive
in plain language — *"a spiral galaxy seen face-on"*, *"aurora over a frozen lake"* — and get
the pictures whose descriptions mean that, not just the ones that contain those words.

FastAPI · SQLAlchemy 2.0 · PostgreSQL + pgvector (exact cosine search) · fastembed (ONNX, no GPU, no API key) · Alembic · Docker Compose

```bash
curl -s -G localhost:8000/v1/pictures:search \
  --data-urlencode 'query=a spiral galaxy seen face-on' -d pageSize=3 | jq
```
```json
{
  "results": [
    {
      "picture": {
        "id": "0192a9c4-3e6b-7d1a-9f1e-2b0c8e5a7d21",
        "title": "NGC 1232: A Grand Design Spiral Galaxy",
        "explanation": "Galaxies are fascinating not only for what is visible, but for what is invisible ...",
        "imageUrl": "https://apod.nasa.gov/apod/image/2501/NGC1232_VLT_960.jpg",
        "publishedOn": "2025-01-14"
      },
      "score": 0.71
    }
  ],
  "nextPageToken": "eyJxdWVyeSI6Ii4uLiIsIm9mZnNldCI6M30"
}
```

## How it works

```mermaid
flowchart LR
    subgraph ingest["Ingest (python -m apod_search.entrypoints.cli)"]
        NASA["NASA APOD Basic JSON API<br/>date_from … date_to, 25 per page"] -->|images only| IMP["import_pictures"]
    end
    subgraph api["FastAPI (apod_search/)"]
        IMP --> EMB["fastembed<br/>bge-small-en-v1.5 · 384-d · L2-normalised"]
        Q["GET /v1/pictures:search?query"] --> EMB
        EMB -->|upsert on published_on| PG[("PostgreSQL 16 + pgvector<br/>astronomy_pictures(embedding vector(384))<br/>exact cosine search")]
        EMB -->|"ORDER BY embedding <=> q LIMIT n"| PG
        PG --> RES["{results: [{picture, score}], nextPageToken}"]
    end
```

1. **Ingest** — the ingest command pages through the APOD Basic JSON API for a date range, keeps
   `media_type == "image"`, turns each HTML `explanation` into plain text, embeds the title followed by it, and upserts on `published_on` (APOD publishes one picture per day, so the
   publication date is the natural key; re-running the ingest never duplicates).
2. **Query** — embed the query with the *same* model instance (one `Embedder` dependency for both
   paths, so read and write can never drift), prefixed with BGE's query instruction, then `ORDER BY embedding <=> :q` — exact cosine
   distance over every row. `score = 1 − distance`.
3. **Schema** — SQLAlchemy 2.0 declarative models, Alembic migrations, `CREATE EXTENSION vector` in the baseline.
   Migrations run automatically when the container starts.

## Quick start

Requirements: Docker with the compose plugin. No GPU, no API key for searching.

```bash
cp .env.example .env                 # defaults work out of the box
docker compose up -d --build         # db (pgvector), migrate (one-off), app, web (frontend)
curl -s localhost:8000/health        # {"status":"ok","db":"ok"}

# Ingest the last 30 days of pictures in a one-off container (no NASA API key needed)
docker compose run --rm ingest --days 30

open http://localhost:8080/          # search page (React frontend, served by nginx)
open http://localhost:8000/docs      # interactive API docs (Swagger UI)
```

The same with the Makefile: `make up`, then `make load` (`make load DAYS=7` for another range).

To backfill years of pictures pass `--start 2015-01-01 --end 2015-12-31`. The ingest reads
NASA's APOD Basic JSON API (`science.nasa.gov/wp-json/wp/v2/apod-basic`, documented in the
[APOD Feed And API User Guide](https://api.nasa.gov/assets/files/apod/APOD-APIs-and-RSS-info.pdf)),
which replaced `api.nasa.gov/planetary/apod` in 2026 and needs no API key.

## API

The API follows Google's [API Improvement Proposals](https://google.aip.dev/): standard Get and
List methods ([AIP-131](https://google.aip.dev/131), [AIP-132](https://google.aip.dev/132)), a
`:search` custom method ([AIP-136](https://google.aip.dev/136)), token pagination
([AIP-158](https://google.aip.dev/158)) and lowerCamelCase JSON.

| Method | Path | Query | Returns |
|---|---|---|---|
| `GET` | `/v1/pictures/{picture_id}` | – | the picture, or `404` |
| `GET` | `/v1/pictures` | `pageSize`, `pageToken` | `{pictures, nextPageToken}`, newest `publishedOn` first |
| `GET` | `/v1/pictures:search` | `query`, `pageSize`, `pageToken` | `{results: [{picture, score}], nextPageToken}`, highest `score` first |
| `GET` | `/health` | – | `{"status":"ok","db":"ok"}`, `503` if the DB is unreachable |

`pageSize` defaults to 20 (also for `0`) and is capped at 100. Pass the response's
`nextPageToken` as `pageToken` for the next page; it is empty on the last page. Treat the token as
opaque: its format may change.

The HTTP API is public and read-only. Pictures are stored only by the ingest command, which runs
as a one-off container next to the database; nothing can change them over HTTP. Invalid input is
a `422` with field errors, never a `500`.

Every error is `application/problem+json` ([RFC 9457](https://www.rfc-editor.org/rfc/rfc9457)) with a
stable `code` to branch on: `validation_error`, `invalid_page_token`, `picture_not_found`, `not_found`,
`method_not_allowed`, `bad_request`, `storage_unavailable` / `embedding_unavailable` (`503` with
`Retry-After`) and `internal_error`. `/docs` lists the errors of each route.

## Development

Requirements: Python 3.12+, [uv](https://docs.astral.sh/uv/), Docker, make. `make` alone lists
every target.

```bash
uv sync --directory backend --group dev   # dev dependencies (the Python project is backend/)
make dev                             # app with ./backend/apod_search mounted and uvicorn --reload (+ db)
make logs                            # follow the app logs
make test                            # contract suite (starts the db; creates apod_test on first run)
make test-all                        # also the slow test: downloads the real model (~70 MB), checks 384-d
make fmt                             # ruff format + auto-fix; `make lint` only checks
make check                           # what CI runs: lint (ruff, pyright, import-linter), alembic upgrade + check, tests
make revision m="describe change"    # autogenerate a migration, then review it
make migrate                         # apply migrations to the local database
make psql                            # psql inside the db container
```

### Frontend

`frontend/` is a React + TypeScript app (Vite), separate from the API: built into static files
and served by nginx, which forwards `/v1/` to the API, so the page calls the API on its own origin.
On AWS the same split is S3 + CloudFront with `/v1/*` routed to the ALB.

Its API types are generated, never written by hand:
[openapi-typescript](https://openapi-ts.dev/) turns `frontend/openapi.json` into
`src/api/schema.d.ts`, and [openapi-fetch](https://openapi-ts.dev/openapi-fetch/) is the typed
client. After changing the API, run `make openapi` to refresh `openapi.json`; CI fails while it is
stale, and `npm run typecheck` shows where the frontend no longer fits.

```bash
make openapi                         # write the API's OpenAPI document to frontend/openapi.json
cd frontend && npm ci
npm run dev                          # Vite on :5173, /v1 proxied to the API on :8000 (API_PROXY_TARGET)
npm run build                        # generate types, type-check, build to dist/
```

`make dev` copies `docker-compose.override.yml.example` to `docker-compose.override.yml`
(gitignored) on first use; edit the copy for personal settings. Host-side Alembic commands
connect through `HOST_DATABASE_URL` (default `postgresql://apod:apod@localhost:5432/apod`),
because `DATABASE_URL` in `.env` names the compose host `db`. Migration file names and
`Create Date` are rendered in UTC (`timezone = UTC` in `backend/apod_search/alembic.ini`).

Tests talk to a real PostgreSQL (`TEST_DATABASE_URL`, default
`postgresql://apod:apod@localhost:5432/apod_test`) but never load the embedding model: the
`get_embedder` dependency is swapped for a deterministic fake, so the suite is fast and offline.
CI runs the same steps against a `pgvector/pgvector:pg16` service container and also builds the
Docker image.

```
.
├── backend/               the API's Python project (uv): pyproject.toml, uv.lock
│   ├── apod_search/
│   │   ├── main.py            re-exports the app (uvicorn target apod_search.main:app)
│   │   ├── config.py          pydantic-settings: DB URLs, EMBEDDING_*, NASA_APOD_URL
│   │   ├── domain/            entities and business rules: plain dataclasses, standard library only
│   │   ├── service_layer/     services.py (get/list/search/upsert/import use cases), ports.py
│   │   │                      (PictureRepository, UnitOfWork, Embedder, PictureSource as Protocols), errors.py
│   │   ├── adapters/          orm.py (AstronomyPictureRecord), repository.py (upsert, cosine search),
│   │   │                      unit_of_work.py, database.py (engine), embeddings.py (fastembed),
│   │   │                      apod_client.py (NASA APOD: paged range query, HTML → text, retries)
│   │   ├── entrypoints/       app.py (FastAPI app, lifespan: model warm-up + dimension check),
│   │   │                      dependencies.py (composition root, API key), errors.py (Problem Details),
│   │   │                      schemas.py (Pydantic v2), routers/ (search, pictures, health),
│   │   │                      cli.py (ingest command)
│   │   └── migrations/        Alembic (baseline creates the extension and table)
│   ├── tests/             unit/ (no database); integration/ = adapters on real Postgres; e2e/ = HTTP contract suite (httpx ASGI client, real Postgres, fake embedder)
│   ├── Dockerfile         python:3.12-slim + uv, non-root
│   └── entrypoint.sh      uvicorn (migrations are not run here)
├── frontend/              React + TypeScript (Vite); openapi.json → generated types; Dockerfile + nginx.conf
├── docker-compose.yml     db (pgvector), migrate (one-off `alembic upgrade head`), app,
│                          web (frontend), ingest (one-off, `tools` profile)
├── docker-compose.override.yml.example   dev: source bind mount + uvicorn --reload
├── Makefile               developer shortcuts (`make` lists them)
└── .env.example           every variable, with defaults that work
```

## Design notes

- **Why fastembed** — the original build used `sentence-transformers` (PyTorch, >1 GB image);
  fastembed runs `BAAI/bge-small-en-v1.5` on ONNX Runtime in ~70 MB with no API key,
  which keeps "anyone can `docker compose up`" true.
- **Embedding metadata** — vectors of different models are not comparable even at the same
  dimension, and searching them gives wrong results without any error. The `embedding_metadata`
  row records the model, dimension and searchable-text version the stored vectors were made with.
  The API refuses to start, and the ingest to store, when they differ from the configured model
  or when the vector column has another dimension. After changing `EMBEDDING_MODEL` (same
  dimension), run `make reembed`: it embeds every stored picture again in one transaction, from
  the stored text, without calling NASA. Another dimension needs a migration first.
- **Exact search, no vector index** — embeddings are L2-normalised on write and the query orders by
  `<=>` (`cosine_distance`) over every row. APOD adds one picture a day (about 11,000 in all), and
  an exact scan of 11,000 rows takes about 12 ms. An HNSW index returns at most `hnsw.ef_search`
  (40 by default) rows per query, which would cut pages of up to 100 results short.
- **Embedding concurrency** — the model already spreads one call over the CPU cores, so calls
  running side by side only compete for them. At most `EMBEDDING_CONCURRENCY` (default 2) calls run
  the model at once per process; the rest wait. Measured locally with 64 concurrent searches
  (4 vCPU): 58 req/s and p95 1.3 s without a limit, 83 req/s and p95 0.9 s with 2. The best value
  depends on the CPU, so measure again where it runs.
- **Upsert on `published_on`** — ingest is idempotent and atomic (one transaction per batch), so a
  half-failed load never leaves partial rows.
- **Migrations as a separate step** — a one-off `migrate` container runs `alembic upgrade head`
  and the app starts only after it succeeds, so several app replicas never migrate concurrently
  (on ECS: a one-off task before the deployment). CI runs `alembic check` so the models and the
  migrations cannot drift.

## License

MIT — see [LICENSE](LICENSE). Images and text returned by the API belong to their respective
owners and are served from NASA APOD; see [APOD image permissions](https://apod.nasa.gov/apod/lib/about_apod.html#srapply).
