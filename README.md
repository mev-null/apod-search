# NASA APOD Semantic Search

[![CI](https://github.com/mev-null/apod-search/actions/workflows/ci.yml/badge.svg)](https://github.com/mev-null/apod-search/actions/workflows/ci.yml)
![Python 3.12+](https://img.shields.io/badge/Python-3.12%2B-blue.svg)
![TypeScript 5.9](https://img.shields.io/badge/TypeScript-5.9-blue.svg)
![Terraform: AWS](https://img.shields.io/badge/Terraform-AWS-blue.svg)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

Search NASA's [Astronomy Picture of the Day](https://apod.nasa.gov/apod/astropix.html) archive
in plain language, such as *"a spiral galaxy seen face-on"*, and get the pictures whose
descriptions mean that, not only the ones that contain those words.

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
        "imageUrl": "https://apod.nasa.gov/apod/image/2501/NGC1232_VLT_960.jpg",
        "publishedOn": "2025-01-14"
      },
      "score": 0.71
    }
  ],
  "nextPageToken": "eyJxdWVyeSI6Ii4uLiIsIm9mZnNldCI6M30"
}
```

**Contents:** [Quick start](#quick-start) · [API](#api) · [Architecture](#architecture) ·
[Deployment on AWS](#deployment-on-aws) · [Development](#development) · [License](#license)

## Quick start

Requirements: Docker with the compose plugin.

```bash
cp .env.example .env                 # defaults work out of the box
docker compose up -d --build         # db, migrate, api, web
docker compose run --rm ingest --days 30

open http://localhost:8080/          # search page
open http://localhost:8000/docs      # API docs (Swagger UI)
```

| Task | Command |
|---|---|
| Start everything | `make up` |
| Ingest the last N days | `make load DAYS=7` |
| Ingest a date range | `docker compose run --rm ingest --start 2015-01-01 --end 2015-12-31` |

Ingest reads NASA's [APOD Basic JSON API](https://api.nasa.gov/assets/files/apod/APOD-APIs-and-RSS-info.pdf)
(`science.nasa.gov/wp-json/wp/v2/apod-basic`). That API needs no key.

## API

| Method | Path | Query | Returns |
|---|---|---|---|
| `GET` | `/v1/pictures/{picture_id}` | – | the picture, or `404` |
| `GET` | `/v1/pictures` | `pageSize`, `pageToken` | `{pictures, nextPageToken}`, newest first |
| `GET` | `/v1/pictures:search` | `query`, `pageSize`, `pageToken` | `{results: [{picture, score}], nextPageToken}`, best first |
| `GET` | `/health` | – | `{"status":"ok","db":"ok"}`, or `503` if the DB is unreachable |

- **Conventions.** The API follows Google's [AIPs](https://google.aip.dev/):
  [131](https://google.aip.dev/131) and [132](https://google.aip.dev/132) for the standard
  methods, [136](https://google.aip.dev/136) for `:search`, and [158](https://google.aip.dev/158)
  for pagination. JSON fields are lowerCamelCase.
- **Paging.** `pageSize` defaults to 20 and is capped at 100. To get the next page, pass
  `nextPageToken` as `pageToken`. The token is empty on the last page and is opaque.
- **Writes.** The HTTP API is read-only; only the ingest command stores pictures.
- **Errors.** Every error is `application/problem+json` ([RFC 9457](https://www.rfc-editor.org/rfc/rfc9457))
  with a stable `code`:

  | `code` | Status |
  |---|---|
  | `validation_error` | `422` |
  | `invalid_page_token` | `400` |
  | `picture_not_found`, `not_found` | `404` |
  | `method_not_allowed` | `405` |
  | `bad_request` | any other `4xx` |
  | `storage_unavailable`, `embedding_unavailable` | `503`, with `Retry-After` |
  | `internal_error` | `500` |

## Architecture

### Components

| Component | Technology | Role |
|---|---|---|
| `api` | FastAPI, SQLAlchemy 2.0 | Read-only HTTP API: get, list and search pictures |
| `ingest` | Python CLI, same image as `api` | Fetches pictures from NASA, embeds them, upserts them |
| `migrate` | Alembic, same image as `api` | Applies the migrations once, before `api` starts |
| `db` | PostgreSQL 16 + pgvector | Stores pictures and their 384-d vectors; exact cosine search |
| `web` | React + TypeScript (Vite) | Search page; static files that call `/v1/` on their own origin |
| Embedding model | fastembed, `bge-small-en-v1.5` (ONNX) | Runs on CPU, baked into the image, no API key |

### Search pipeline

```mermaid
flowchart LR
    NASA["NASA APOD API"] -->|images only| ING["ingest"]
    ING -->|title + explanation| EMB["fastembed<br/>384-d, L2-normalised"]
    Q["GET /v1/pictures:search"] -->|query| EMB
    EMB -->|"upsert on published_on"| PG[("PostgreSQL + pgvector")]
    EMB -->|"ORDER BY embedding <=> q"| PG
    PG --> RES["results with score = 1 − distance"]
```

- **Ingest** keeps image entries, turns the HTML explanation into plain text, and upserts on the
  publication date, so re-running it never creates duplicates.
- **Search** embeds the query with the same model instance, so stored and query vectors always
  match. It then ranks every row by exact cosine distance.

## Deployment on AWS

> **Status:** designed, and being built in stages with Terraform (`infra/`). Nothing is deployed
> yet.

![AWS architecture](docs/architecture/aws-architecture.svg)

| Layer | AWS service | Notes |
|---|---|---|
| Entry point | CloudFront | The only public endpoint; HTTPS on `*.cloudfront.net` |
| Frontend | S3 | Private bucket that only CloudFront can read (OAC) |
| Load balancer | Application Load Balancer | Internal; CloudFront reaches it through a VPC origin |
| Compute | ECS on Fargate (ARM64) | `api` service, one-off `migrate` task, daily `ingest` task |
| Database | RDS for PostgreSQL 16 | Private subnets, pgvector, TLS with certificate verification |
| Supporting | ECR, Secrets Manager, CloudWatch Logs, EventBridge Scheduler | Image, DB password, logs, daily schedule |

The region is `ap-northeast-1` (Tokyo). The diagram is drawn by
[`docs/architecture/aws.py`](docs/architecture/aws.py).

## Development

Requirements: Python 3.12+, [uv](https://docs.astral.sh/uv/), Docker, make. Run `make` alone to
list every target.

### Backend

```bash
uv sync --directory backend --group dev   # dev dependencies (the Python project is backend/)
make dev                             # api with source mounted and --reload (+ db)
make test                            # contract suite against a real Postgres, fake embedder
make test-all                        # also downloads the real model (~70 MB)
make fmt                             # ruff format + auto-fix; `make lint` only checks
make check                           # what CI runs: lint, alembic upgrade + check, tests
make revision m="describe change"    # autogenerate a migration, then review it
make migrate / make psql / make logs
```

| Setting | Default | Used by |
|---|---|---|
| `HOST_DATABASE_URL` | `postgresql://apod:apod@localhost:5432/apod` | Alembic on the host (`.env` names the compose host `db`) |
| `TEST_DATABASE_URL` | `postgresql://apod:apod@localhost:5432/apod_test` | the test suite |
| `docker-compose.override.yml` | copied from the `.example` by `make dev` | personal settings (gitignored) |

Tests never load the embedding model, so they run fast and offline. CI runs the same steps against
a `pgvector/pgvector:pg16` service and also builds the Docker image.

### Frontend

```bash
make openapi                         # refresh frontend/openapi.json after changing the API
cd frontend && npm ci
npm run dev                          # Vite on :5173, /v1 proxied to :8000 (API_PROXY_TARGET)
npm run build                        # generate types, type-check, build to dist/
```

API types are generated from `frontend/openapi.json` by [openapi-typescript](https://openapi-ts.dev/),
and [openapi-fetch](https://openapi-ts.dev/openapi-fetch/) is the typed client. CI fails while
`openapi.json` is stale.

### Changing the embedding model

Vectors from different models cannot be compared, even at the same dimension. The API refuses to
start, and the ingest refuses to store, when the configured model differs from the one recorded
in `embedding_metadata`. After changing `EMBEDDING_MODEL` with the same dimension, run
`make reembed` to embed every stored picture again from the stored text. A different dimension
needs a migration first.

### Project layout

```
.
├── backend/                 Python project (uv)
│   ├── apod_search/
│   │   ├── domain/              entities and business rules (standard library only)
│   │   ├── service_layer/       use cases and ports (Protocols)
│   │   ├── adapters/            ORM, repository, unit of work, fastembed, NASA client
│   │   ├── entrypoints/         FastAPI app, routers, schemas, errors, ingest CLI
│   │   └── migrations/          Alembic
│   ├── tests/                   unit/, integration/ (real Postgres), e2e/ (HTTP contract)
│   └── Dockerfile               python:3.12-slim + uv, non-root, model baked in
├── frontend/                React + TypeScript (Vite), Dockerfile + nginx.conf
├── infra/                   Terraform: global/, modules/, live/{stage,prod}/
├── docs/architecture/       AWS architecture diagram and the script that draws it
├── docker-compose.yml       db, migrate, api, web, ingest (`tools` profile)
├── Makefile                 developer shortcuts
└── .env.example             every variable, with working defaults
```

## License

MIT. See [LICENSE](LICENSE). Images and text returned by the API belong to their respective
owners and are served from NASA APOD; see [APOD image permissions](https://apod.nasa.gov/apod/lib/about_apod.html#srapply).
