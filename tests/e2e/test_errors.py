"""Error contract: every error is application/problem+json with a stable ``code`` (RFC 9457)."""

from collections.abc import AsyncIterator, Sequence
from uuid import uuid4

import pytest
from httpx import ASGITransport, AsyncClient, Response

from apod_search.service_layer.errors import EmbeddingUnavailableError
from tests.e2e.conftest import Seed, picture


def assert_problem(r: Response, status: int, code: str) -> dict[str, object]:
    assert r.status_code == status, r.text
    assert r.headers["content-type"] == "application/problem+json"
    body = r.json()
    assert body["status"] == status
    assert body["code"] == code
    assert body["type"] == "about:blank"
    assert isinstance(body["title"], str)
    return body


class FailingEmbedder:
    model_name = "failing"
    dimension = 384

    def __init__(self, error: Exception) -> None:
        self.error = error

    async def embed_documents(self, texts: Sequence[str]) -> list[list[float]]:
        raise self.error

    async def embed_query(self, text: str) -> list[float]:
        raise self.error


@pytest.fixture
async def raw_client() -> AsyncIterator[AsyncClient]:
    """Like ``client`` but returns the 500 response instead of re-raising the app's exception."""
    from apod_search.entrypoints.app import app

    transport = ASGITransport(app=app, raise_app_exceptions=False)
    try:
        async with AsyncClient(transport=transport, base_url="http://test") as c:
            yield c
    finally:
        app.dependency_overrides.clear()


async def test_validation_error_lists_field_violations(client: AsyncClient) -> None:
    r = await client.get("/v1/pictures:search", params={"query": "secret input", "pageSize": -1})
    body = assert_problem(r, 422, "validation_error")
    errors = body["errors"]
    assert isinstance(errors, list) and errors
    assert errors[0]["loc"] == ["query", "pageSize"]
    assert "secret input" not in r.text
    assert set(errors[0]) == {"loc", "msg", "type"}, "the input is not echoed back"


async def test_missing_picture(client: AsyncClient) -> None:
    picture_id = uuid4()
    body = assert_problem(await client.get(f"/v1/pictures/{picture_id}"), 404, "picture_not_found")
    assert body["detail"] == f"picture {picture_id} does not exist"


async def test_unknown_path(client: AsyncClient) -> None:
    assert_problem(await client.get("/no-such-path"), 404, "not_found")


async def test_method_not_allowed(client: AsyncClient) -> None:
    assert_problem(await client.put("/v1/pictures:search"), 405, "method_not_allowed")


async def test_storage_unavailable(client: AsyncClient) -> None:
    from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

    from apod_search.adapters.unit_of_work import SqlAlchemyUnitOfWork
    from apod_search.entrypoints.app import app
    from apod_search.entrypoints.dependencies import get_unit_of_work

    # Port 1 is reserved and never listens, so the connection is refused immediately.
    engine = create_async_engine("postgresql+asyncpg://apod:apod@127.0.0.1:1/none")
    app.dependency_overrides[get_unit_of_work] = lambda: SqlAlchemyUnitOfWork(
        async_sessionmaker(bind=engine)
    )
    try:
        r = await client.get("/v1/pictures")
    finally:
        await engine.dispose()
    assert_problem(r, 503, "storage_unavailable")
    assert r.headers["retry-after"] == "5"


async def test_embedding_unavailable(client: AsyncClient) -> None:
    from apod_search.entrypoints.app import app
    from apod_search.entrypoints.dependencies import get_embedder

    app.dependency_overrides[get_embedder] = lambda: FailingEmbedder(
        EmbeddingUnavailableError("embedding failed")
    )
    r = await client.get("/v1/pictures:search", params={"query": "galaxy"})
    assert_problem(r, 503, "embedding_unavailable")
    assert r.headers["retry-after"] == "5"


async def test_unexpected_error_reveals_nothing(raw_client: AsyncClient) -> None:
    from apod_search.entrypoints.app import app
    from apod_search.entrypoints.dependencies import get_embedder

    app.dependency_overrides[get_embedder] = lambda: FailingEmbedder(RuntimeError("secret"))
    r = await raw_client.get("/v1/pictures:search", params={"query": "galaxy"})
    body = assert_problem(r, 500, "internal_error")
    assert "secret" not in r.text
    assert "detail" not in body


async def test_openapi_documents_problem_details(client: AsyncClient) -> None:
    spec = (await client.get("/openapi.json")).json()
    responses = spec["paths"]["/v1/pictures/{picture_id}"]["get"]["responses"]
    assert {"404", "422", "503"} <= set(responses)
    schema = responses["404"]["content"]["application/problem+json"]["schema"]
    assert schema == {"$ref": "#/components/schemas/ProblemDetails"}


@pytest.mark.parametrize("token", ["not-base64!", "e30", "eyJiZWZvcmUiOiJ4In0"])
async def test_malformed_page_token(client: AsyncClient, token: str) -> None:
    r = await client.get("/v1/pictures", params={"pageToken": token})
    assert_problem(r, 400, "invalid_page_token")


async def test_page_token_of_another_query(client: AsyncClient, seed: Seed) -> None:
    await seed([picture(f"2025-03-0{d}", f"doc {d}") for d in (1, 2, 3)])
    first = await client.get("/v1/pictures:search", params={"query": "a", "pageSize": 1})
    token = first.json()["nextPageToken"]
    r = await client.get(
        "/v1/pictures:search", params={"query": "b", "pageSize": 1, "pageToken": token}
    )
    assert_problem(r, 400, "invalid_page_token")
