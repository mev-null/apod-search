"""GET /pictures and GET /pictures/{picture_id}: the public read contract."""

from uuid import uuid4

import pytest
from httpx import AsyncClient

from tests.e2e.conftest import Seed, as_json, picture

EXPECTED_KEYS = {"id", "title", "explanation", "image_url", "published_on"}


async def test_list_is_paginated_newest_first(client: AsyncClient, seed: Seed) -> None:
    await seed([picture("2025-04-01", "a"), picture("2025-04-03", "c"), picture("2025-04-02", "b")])
    page1 = (await client.get("/pictures", params={"limit": 2})).json()
    page2 = (await client.get("/pictures", params={"limit": 2, "offset": 2})).json()
    assert set(page1[0]) == EXPECTED_KEYS
    assert [r["published_on"] for r in page1] == ["2025-04-03", "2025-04-02"]
    assert [r["published_on"] for r in page2] == ["2025-04-01"]


@pytest.mark.parametrize("params", [{"limit": 0}, {"limit": 101}, {"offset": -1}])
async def test_list_validates_pagination(client: AsyncClient, params: dict) -> None:
    assert (await client.get("/pictures", params=params)).status_code == 422


async def test_get_by_id(client: AsyncClient, seed: Seed) -> None:
    (stored,) = await seed([picture("2025-05-01", "Nebula")])
    r = await client.get(f"/pictures/{stored.id}")
    assert r.status_code == 200
    assert r.json() == as_json(stored)
    assert (await client.get(f"/pictures/{uuid4()}")).status_code == 404
    assert (await client.get("/pictures/not-a-uuid")).status_code == 422


@pytest.mark.parametrize("method", ["POST", "PUT", "DELETE"])
async def test_pictures_cannot_be_changed_over_http(client: AsyncClient, method: str) -> None:
    assert (await client.request(method, "/pictures")).status_code == 405
    assert (await client.request(method, f"/pictures/{uuid4()}")).status_code == 405
