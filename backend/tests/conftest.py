"""Shared fixtures. Tests run against the real API app (ASGI) and, for integration tests, the real PostgreSQL+pgvector."""
from __future__ import annotations

import httpx
import pytest
from app.main import app

ACME = "acme-manufacturing"
GLOBEX = "globex-logistics"


@pytest.fixture
async def client():
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as c:
        yield c


@pytest.fixture(autouse=True)
async def _reset_engine():
    yield
    # asyncpg connections are bound to the loop that created them; dispose between tests.
    from app.db.session import get_engine
    await get_engine().dispose()


async def make_token(client: httpx.AsyncClient, role: str, tenant: str = ACME, subject: str | None = None) -> str:
    subject = subject or f"{role}-{tenant}@test.example"
    resp = await client.post("/v1/auth/dev-token", json={"subject": subject, "tenant": tenant, "role": role})
    assert resp.status_code == 200, resp.text
    return resp.json()["access_token"]


def bearer(token: str) -> dict:
    return {"authorization": f"Bearer {token}"}


async def node_ids(client: httpx.AsyncClient, token: str) -> dict[str, str]:
    """Map 'kind:key' to node id for the latest snapshot of the caller's tenant."""
    snaps = (await client.get("/v1/graph/snapshots?limit=1", headers=bearer(token))).json()["items"]
    graph = (await client.get(f"/v1/graph/snapshots/{snaps[0]['id']}", headers=bearer(token))).json()
    return {f"{n['kind']}:{n['key']}": n["id"] for n in graph["nodes"]}


async def risk_id_by_title(client: httpx.AsyncClient, token: str, fragment: str) -> str:
    items = (await client.get("/v1/risk-events?limit=100", headers=bearer(token))).json()["items"]
    return next(i["id"] for i in items if fragment in i["title"])
