"""GET /v1/pictures and GET /v1/pictures/{picture_id} (AIP-132 List, AIP-131 Get)."""

from uuid import uuid4

import pytest
from httpx import AsyncClient

from tests.e2e.conftest import Seed, as_json, picture

EXPECTED_KEYS = {"id", "title", "explanation", "imageUrl", "publishedOn"}


async def test_list_pages_newest_first_until_the_token_is_empty(
    client: AsyncClient, seed: Seed
) -> None:
    await seed([picture(f"2025-04-0{d}", f"day {d}") for d in (1, 3, 2, 5, 4)])

    first = (await client.get("/v1/pictures", params={"pageSize": 2})).json()
    assert set(first) == {"pictures", "nextPageToken"}
    assert set(first["pictures"][0]) == EXPECTED_KEYS
    days = [p["publishedOn"] for p in first["pictures"]]
    token = first["nextPageToken"]
    while token:
        page = (await client.get("/v1/pictures", params={"pageSize": 2, "pageToken": token})).json()
        days += [p["publishedOn"] for p in page["pictures"]]
        token = page["nextPageToken"]

    assert days == [f"2025-04-0{d}" for d in (5, 4, 3, 2, 1)]


async def test_list_page_size_defaults_and_is_capped(client: AsyncClient, seed: Seed) -> None:
    await seed(
        [picture(f"2025-0{m}-{d:02d}", f"{m}/{d}") for m in (1, 2, 3, 4) for d in range(1, 29)]
    )
    assert len((await client.get("/v1/pictures")).json()["pictures"]) == 20
    assert len((await client.get("/v1/pictures", params={"pageSize": 0})).json()["pictures"]) == 20
    capped = (await client.get("/v1/pictures", params={"pageSize": 1000})).json()
    assert len(capped["pictures"]) == 100
    assert capped["nextPageToken"]


async def test_last_page_has_an_empty_token(client: AsyncClient, seed: Seed) -> None:
    await seed([picture("2025-04-01", "only")])
    body = (await client.get("/v1/pictures", params={"pageSize": 1})).json()
    assert body["nextPageToken"] == ""


async def test_negative_page_size_is_422(client: AsyncClient) -> None:
    assert (await client.get("/v1/pictures", params={"pageSize": -1})).status_code == 422


async def test_get_by_id(client: AsyncClient, seed: Seed) -> None:
    (stored,) = await seed([picture("2025-05-01", "Nebula")])
    r = await client.get(f"/v1/pictures/{stored.id}")
    assert r.status_code == 200
    assert r.json() == as_json(stored)
    assert (await client.get(f"/v1/pictures/{uuid4()}")).status_code == 404
    assert (await client.get("/v1/pictures/not-a-uuid")).status_code == 422


@pytest.mark.parametrize("method", ["POST", "PUT", "DELETE"])
async def test_pictures_cannot_be_changed_over_http(client: AsyncClient, method: str) -> None:
    assert (await client.request(method, "/v1/pictures")).status_code == 405
    assert (await client.request(method, f"/v1/pictures/{uuid4()}")).status_code == 405
