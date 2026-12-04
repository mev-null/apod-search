"""GET /v1/pictures:search (AIP-136 custom method) — ranking and paging contract.

Pictures are embedded from their title and explanation; with the deterministic FakeEmbedder an exact
text match has cosine distance 0 (score 1.0) and unrelated texts sit near 0.
"""

import pytest
from httpx import AsyncClient

from tests.e2e.conftest import Seed, picture

SEARCH = "/v1/pictures:search"
DOCS = [
    picture("2025-01-01", "Galaxy", "A spiral galaxy seen face-on with bright blue arms"),
    picture("2025-01-02", "Aurora", "Green aurora curtains over a frozen lake in Iceland"),
    picture("2025-01-03", "Saturn", "Saturn's rings photographed in infrared by Cassini"),
]
PICTURE_KEYS = {"id", "title", "explanation", "imageUrl", "publishedOn"}


@pytest.fixture
async def seeded(client: AsyncClient, seed: Seed) -> AsyncClient:
    await seed(DOCS)
    return client


async def test_exact_match_ranks_first_with_score_one(seeded: AsyncClient) -> None:
    r = await seeded.get(SEARCH, params={"query": DOCS[1].searchable_text})
    assert r.status_code == 200, r.text
    body = r.json()
    assert set(body) == {"results", "nextPageToken"}
    results = body["results"]
    assert len(results) == 3
    assert set(results[0]) == {"picture", "score"}
    assert set(results[0]["picture"]) == PICTURE_KEYS
    assert results[0]["picture"]["title"] == "Aurora"
    assert results[0]["score"] == pytest.approx(1.0, abs=1e-4)
    assert all(res["score"] < 0.5 for res in results[1:])
    scores = [res["score"] for res in results]
    assert scores == sorted(scores, reverse=True), "results are ordered by similarity"
    assert body["nextPageToken"] == ""


async def test_pages_continue_the_ranking(seeded: AsyncClient) -> None:
    query = DOCS[0].explanation
    everything = (await seeded.get(SEARCH, params={"query": query})).json()["results"]
    first = (await seeded.get(SEARCH, params={"query": query, "pageSize": 2})).json()
    second = (
        await seeded.get(
            SEARCH, params={"query": query, "pageSize": 2, "pageToken": first["nextPageToken"]}
        )
    ).json()
    paged = first["results"] + second["results"]
    assert [r["picture"]["id"] for r in paged] == [r["picture"]["id"] for r in everything]
    assert second["nextPageToken"] == ""


async def test_default_page_size_is_twenty(client: AsyncClient, seed: Seed) -> None:
    await seed([picture(f"2025-02-{d:02d}", f"doc {d}") for d in range(1, 26)])
    body = (await client.get(SEARCH, params={"query": "anything"})).json()
    assert len(body["results"]) == 20
    assert body["nextPageToken"]


@pytest.mark.parametrize(
    "params",
    [{"query": "x", "pageSize": -1}, {"query": ""}, {"pageSize": 5}],
    ids=["negative-page-size", "empty-query", "missing-query"],
)
async def test_invalid_search_is_422(client: AsyncClient, params: dict) -> None:
    assert (await client.get(SEARCH, params=params)).status_code == 422


async def test_search_on_empty_table_returns_no_results(client: AsyncClient) -> None:
    r = await client.get(SEARCH, params={"query": "spiral galaxy"})
    assert r.status_code == 200
    assert r.json() == {"results": [], "nextPageToken": ""}


async def test_results_at_or_below_the_minimum_score_are_left_out(seeded: AsyncClient) -> None:
    from apod_search.entrypoints.app import app
    from apod_search.entrypoints.dependencies import get_search_min_score

    app.dependency_overrides[get_search_min_score] = lambda: 0.5
    r = await seeded.get(SEARCH, params={"query": DOCS[1].searchable_text, "pageSize": 1})
    assert r.status_code == 200, r.text
    body = r.json()
    assert [hit["picture"]["title"] for hit in body["results"]] == ["Aurora"]
    assert body["nextPageToken"] == ""


async def test_query_longer_than_the_limit_is_rejected(client: AsyncClient) -> None:
    from apod_search.entrypoints.routers.pictures import MAX_QUERY_LENGTH

    r = await client.get(SEARCH, params={"query": "a" * (MAX_QUERY_LENGTH + 1)})
    assert r.status_code == 422
