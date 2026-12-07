FROM python:3.12-slim-trixie

# The official image is rebuilt only periodically, so it lags Debian's security updates.
RUN apt-get update \
    && DEBIAN_FRONTEND=noninteractive apt-get upgrade -y \
    && rm -rf /var/lib/apt/lists/*

COPY --from=ghcr.io/astral-sh/uv:latest /uv /bin/uv

WORKDIR /app

COPY pyproject.toml uv.lock ./

RUN uv sync --frozen --no-dev

# Bake the embedding model into the image so that containers start without downloading it.
# Keep the default in step with EMBEDDING_MODEL in apod_search/config.py.
ARG EMBEDDING_MODEL=BAAI/bge-small-en-v1.5
ENV FASTEMBED_CACHE_PATH=/opt/fastembed
# The non-root runtime user only reads the cache; some cache files are written owner-only.
RUN .venv/bin/python -c "import os; from fastembed import TextEmbedding; TextEmbedding(model_name=os.environ['EMBEDDING_MODEL'])" \
    && chmod -R a+rX "$FASTEMBED_CACHE_PATH"

# Amazon RDS CA bundle: POSTGRES_SSLROOTCERT points here to verify the database's certificate.
ADD --chmod=644 https://truststore.pki.rds.amazonaws.com/global/global-bundle.pem /opt/rds-global-bundle.pem

COPY . .

ENV PATH="/app/.venv/bin:$PATH"

RUN useradd --create-home --uid 10001 app
USER app

EXPOSE 8000

# start-period covers loading the baked-in model in the lifespan handler.
HEALTHCHECK --interval=30s --timeout=5s --start-period=120s --retries=3 \
    CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://localhost:8000/health', timeout=4)"]

ENTRYPOINT ["./entrypoint.sh"]
