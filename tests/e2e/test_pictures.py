"""POST/GET/DELETE /pictures — ingest contract (issues #8, #9, #10)."""

from uuid import uuid4

import pytest
from httpx import AsyncClient

from tests.e2e.conftest import picture

EXPECTED_KEYS = {"id", "title", "explanation", "image_url", "published_on"}


async def test_post_creates_rows(client: AsyncClient) -> None:
    r = await client.post(
        "/pictures", json=[picture("2025-01-01", "Aurora"), picture("2025-01-02", "Comet")]
    )
    assert r.status_code == 201, r.text
    body = r.json()
    assert len(body) == 2
    assert set(body[0]) == EXPECTED_KEYS
    assert {row["published_on"] for row in body} == {"2025-01-01", "2025-01-02"}


@pytest.mark.parametrize(
    "item",
    [
        {"title": "only a title"},
        {**picture("2025-01-01", "x"), "published_on": "2025-13-40"},
        {**picture("2025-01-01", "x"), "explanation": None},
        {**picture("2025-01-01", "x"), "image_url": ""},
    ],
    ids=["missing-fields", "bad-date", "null-explanation", "empty-image-url"],
)
async def test_post_invalid_input_is_422_not_500(client: AsyncClient, item: dict) -> None:
    r = await client.post("/pictures", json=[item])
    assert r.status_code == 422, r.text


async def test_upsert_on_published_on_is_idempotent(client: AsyncClient) -> None:
    first = await client.post("/pictures", json=[picture("2025-02-01", "Old title")])
    second = await client.post("/pictures", json=[picture("2025-02-01", "New title")])
    assert first.status_code == second.status_code == 201

    listing = await client.get("/pictures")
    rows = listing.json()
    assert len(rows) == 1, "re-posting the same date must update, not duplicate"
    assert rows[0]["title"] == "New title"
    assert rows[0]["id"] == first.json()[0]["id"], "upsert keeps the original id"


async def test_post_is_atomic(client: AsyncClient) -> None:
    """One bad item fails the whole batch — no partial ingest."""
    r = await client.post(
        "/pictures", json=[picture("2025-03-01", "good"), {"title": "bad item, missing the rest"}]
    )
    assert r.status_code == 422
    assert (await client.get("/pictures")).json() == []


async def test_list_is_paginated_newest_first(client: AsyncClient) -> None:
    await client.post(
        "/pictures",
        json=[picture("2025-04-01", "a"), picture("2025-04-03", "c"), picture("2025-04-02", "b")],
    )
    page1 = (await client.get("/pictures", params={"limit": 2})).json()
    page2 = (await client.get("/pictures", params={"limit": 2, "offset": 2})).json()
    assert [r["published_on"] for r in page1] == ["2025-04-03", "2025-04-02"]
    assert [r["published_on"] for r in page2] == ["2025-04-01"]


@pytest.mark.parametrize("params", [{"limit": 0}, {"limit": 101}, {"offset": -1}])
async def test_list_validates_pagination(client: AsyncClient, params: dict) -> None:
    assert (await client.get("/pictures", params=params)).status_code == 422


async def test_get_by_id(client: AsyncClient) -> None:
    created = (await client.post("/pictures", json=[picture("2025-05-01", "Nebula")])).json()[0]
    r = await client.get(f"/pictures/{created['id']}")
    assert r.status_code == 200
    assert r.json() == created
    assert (await client.get(f"/pictures/{uuid4()}")).status_code == 404
    assert (await client.get("/pictures/not-a-uuid")).status_code == 422


async def test_delete_by_id(client: AsyncClient) -> None:
    created = (await client.post("/pictures", json=[picture("2025-06-01", "Eclipse")])).json()[0]
    assert (await client.delete(f"/pictures/{created['id']}")).status_code == 204
    assert (await client.delete(f"/pictures/{created['id']}")).status_code == 404
    assert (await client.get(f"/pictures/{created['id']}")).status_code == 404


@pytest.mark.parametrize("headers", [{}, {"X-API-Key": "wrong-key"}])
async def test_writes_require_the_api_key_and_reads_stay_public(
    client: AsyncClient, anonymous_client: AsyncClient, headers: dict[str, str]
) -> None:
    row_id = (await client.post("/pictures", json=[picture("2025-07-01", "x")])).json()[0]["id"]
    new = [picture("2025-07-02", "y")]
    assert (await anonymous_client.post("/pictures", json=new, headers=headers)).status_code == 401
    r = await anonymous_client.delete(f"/pictures/{row_id}", headers=headers)
    assert r.status_code == 401
    assert (await anonymous_client.get("/pictures", headers=headers)).status_code == 200
    assert (await anonymous_client.get(f"/pictures/{row_id}", headers=headers)).status_code == 200


async def test_search_stays_public(anonymous_client: AsyncClient) -> None:
    r = await anonymous_client.post("/search", json={"query": "galaxy", "limit": 1})
    assert r.status_code == 200


async def test_without_a_configured_key_every_request_is_rejected(
    client: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    from apod_search.config import settings

    monkeypatch.setattr(settings, "API_KEY", None)
    r = await client.post("/pictures", json=[picture("2025-07-03", "z")])
    assert r.status_code == 401
