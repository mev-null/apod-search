# APOD Search

A semantic search engine for NASA's [Astronomy Picture of the Day](https://apod.nasa.gov/apod/astropix.html) (APOD) archive.

Discover astronomical images through natural language queries using text embeddings and vector similarity search.

## Features

- Natural language search over astronomical image descriptions.
- Semantic retrieval using FastEmbed and pgvector.
- REST API with pagination and an OpenAPI specification.
- Automated ingestion of NASA APOD entries.
- Containerized local development with Docker Compose.
- AWS infrastructure managed with Terraform.

## Quick Start

Requires Docker with the Compose plugin.

Clone the repository, initialize the environment, and start the application.

```bash
git clone https://github.com/mev-null/apod-search.git
cd apod-search
cp .env.example .env                       # defaults work out of the box
docker compose up -d --build               # build and start db, migrate, api, web
docker compose run --rm ingest --days 30   # ingest the last 30 days of APOD
```

Access the application at http://localhost:8080 and the API documentation at http://localhost:8000/docs.

## Technology Stack

| Component | Technology |
|---|---|
| Frontend | React, TypeScript, Vite |
| Backend | Python, FastAPI, SQLAlchemy |
| Database | PostgreSQL, pgvector |
| Embeddings | FastEmbed, BAAI/bge-small-en-v1.5 |
| Infrastructure | AWS, Terraform |
| CI | GitHub Actions |

## Architecture

### Search Pipeline

APOD image titles and descriptions are converted into 384-dimensional embeddings and stored in PostgreSQL. Search queries are encoded using the same embedding model, and relevant images are retrieved using exact cosine similarity search.

### Backend Architecture

The backend follows a layered architecture that separates domain logic, application use cases, infrastructure adapters, and entrypoints.

Dependency constraints are enforced through Import Linter.

### AWS Infrastructure

![AWS architecture](docs/architecture/aws-architecture.svg)

The infrastructure is provisioned with Terraform and uses CloudFront, S3, ECS Fargate, and RDS PostgreSQL.

## API

| Method | Endpoint | Description |
|---|---|---|
| GET | /v1/pictures | List pictures |
| GET | /v1/pictures/:id | Retrieve a picture |
| GET | /v1/pictures:search | Semantic search |
| GET | /health | Health check |

## Development

Development tasks are managed through the Makefile. Run `make help` for available commands.

## License

MIT. See [LICENSE](LICENSE).

Images and descriptions remain subject to their respective owners' rights.
