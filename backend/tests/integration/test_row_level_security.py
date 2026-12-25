"""FEATURE_RLS against the real PostgreSQL: policies exist, a query without the tenant setting sees no rows,
and a tenant sees only its own rows. Requires migration 0002 (run by the api container before pytest)."""
import pytest
from app.db.session import get_engine
from sqlalchemy import text

pytestmark = pytest.mark.integration


async def _tenant_ids():
    async with get_engine().connect() as conn:
        rows = (await conn.execute(text("SELECT id::text, slug FROM tenants ORDER BY slug"))).all()
    return {slug: tid for tid, slug in rows}


async def _count_as_app_role(tenant_id: str | None, table: str = "risk_events") -> int:
    async with get_engine().connect() as conn:
        trans = await conn.begin()
        await conn.execute(text("SET LOCAL ROLE scgip_app"))
        if tenant_id is not None:
            await conn.execute(text("SELECT set_config('app.tenant_id', :t, true)"), {"t": tenant_id})
        count = (await conn.execute(text(f"SELECT count(*) FROM {table}"))).scalar_one()
        await trans.rollback()
    return int(count)


async def test_policies_are_enabled_on_tenant_tables():
    async with get_engine().connect() as conn:
        rls = dict((await conn.execute(text(
            "SELECT relname, relrowsecurity FROM pg_class WHERE relname IN ('risk_events','audit_events','graph_nodes')"
        ))).all())
        policies = (await conn.execute(text(
            "SELECT tablename FROM pg_policies WHERE policyname = 'tenant_isolation'"))).scalars().all()
    assert rls == {"risk_events": True, "audit_events": True, "graph_nodes": True}
    assert {"risk_events", "audit_events", "graph_nodes"} <= set(policies)


async def test_query_without_tenant_setting_returns_no_rows():
    assert await _count_as_app_role(None, "risk_events") == 0
    assert await _count_as_app_role(None, "graph_nodes") == 0


async def test_tenant_sees_only_its_own_rows():
    tenants = await _tenant_ids()
    acme, globex = tenants["acme-manufacturing"], tenants["globex-logistics"]
    async with get_engine().connect() as conn:
        expected = int((await conn.execute(text(
            "SELECT count(*) FROM risk_events WHERE tenant_id = CAST(:t AS uuid)"), {"t": acme})).scalar_one())
    assert expected > 0
    assert await _count_as_app_role(acme) == expected
    other = await _count_as_app_role(globex)
    async with get_engine().connect() as conn:
        globex_expected = int((await conn.execute(text(
            "SELECT count(*) FROM risk_events WHERE tenant_id = CAST(:t AS uuid)"), {"t": globex})).scalar_one())
    assert other == globex_expected


async def test_cross_tenant_update_affects_no_rows():
    """Under the acme tenant setting, rows of globex are invisible to UPDATE: zero rows change, no error."""
    tenants = await _tenant_ids()
    acme, globex = tenants["acme-manufacturing"], tenants["globex-logistics"]
    async with get_engine().connect() as conn:
        trans = await conn.begin()
        await conn.execute(text("SET LOCAL ROLE scgip_app"))
        await conn.execute(text("SELECT set_config('app.tenant_id', :t, true)"), {"t": acme})
        result = await conn.execute(text(
            "UPDATE risk_events SET title = title WHERE tenant_id = CAST(:g AS uuid)"), {"g": globex})
        await trans.rollback()
    assert result.rowcount == 0


async def test_api_reads_are_tenant_scoped_when_flag_on(client, monkeypatch):
    from tests.conftest import ACME, bearer, make_token
    token = await make_token(client, "analyst", ACME)
    monkeypatch.delenv("FEATURE_RLS", raising=False)
    off = (await client.get("/v1/risk-events?limit=100", headers=bearer(token))).json()["total"]
    monkeypatch.setenv("FEATURE_RLS", "on")
    on = (await client.get("/v1/risk-events?limit=100", headers=bearer(token))).json()["total"]
    assert on == off and off > 0
