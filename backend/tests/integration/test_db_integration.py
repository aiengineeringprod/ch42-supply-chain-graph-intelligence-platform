"""Integration tests against the real PostgreSQL 16 + pgvector container: schema, bounded recursive CTE traversal,
validity intervals, pgvector similarity, tenant-scoped repositories, append-only audit and idempotency constraints."""
import uuid
from datetime import UTC, datetime

import pytest
from app.core.policy import Principal
from app.db.repositories import GraphRepo
from app.db.session import get_sessionmaker
from app.domain.schemas import ImpactIn
from app.services import analysis_service
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from tests.conftest import ACME, bearer, make_token

pytestmark = pytest.mark.integration
ACME_ID = uuid.UUID("11111111-1111-4111-8111-111111111111")
GLOBEX_ID = uuid.UUID("22222222-2222-4222-8222-222222222222")


async def test_pgvector_extension_and_hnsw_indexes_exist():
    async with get_sessionmaker()() as s:
        assert await s.scalar(text("SELECT extname FROM pg_extension WHERE extname='vector'")) == "vector"
        idx = (await s.execute(text("SELECT indexname FROM pg_indexes WHERE indexname IN "
                                    "('ix_graph_nodes_embedding','ix_documents_embedding')"))).scalars().all()
        assert len(idx) == 2


async def test_audit_table_is_append_only_at_the_database():
    async with get_sessionmaker()() as s:
        row = (await s.execute(text("SELECT id FROM audit_events LIMIT 1"))).first()
        assert row is not None
        with pytest.raises(Exception, match="append-only"):
            await s.execute(text("UPDATE audit_events SET outcome='tampered' WHERE id=:i"), {"i": row.id})
        await s.rollback()


async def test_traversal_is_bounded_and_respects_validity_interval():
    async with get_sessionmaker()() as s:
        repo = GraphRepo(s, ACME_ID)
        snap = await repo.latest_snapshot()
        origin = await repo.node_by_key("supplier", "SUP-005")
        now = datetime.now(UTC)
        rows = await repo.traverse(snap.id, origin.id, downstream=True, max_depth=5, as_of=now, max_rows=500)
        keys = {str(r["node_id"]) for r in rows}
        cmp101 = await repo.node_by_key("component", "CMP-101")
        assert str(cmp101.id) not in keys  # SUP-005 -> CMP-101 link expired on 2026-03-01
        assert all(r["depth"] <= 5 for r in rows)
        assert all(len(set(r["path"])) == len(r["path"]) for r in rows)  # cycle safe
        capped = await repo.traverse(snap.id, origin.id, downstream=True, max_depth=5, as_of=now, max_rows=1)
        assert len(capped) == 1


async def test_traversal_excludes_inferred_alternatives_from_impact():
    async with get_sessionmaker()() as s:
        repo = GraphRepo(s, ACME_ID)
        snap = await repo.latest_snapshot()
        alt = await repo.node_by_key("supplier", "SUP-002")
        rows = await repo.traverse(snap.id, alt.id, downstream=True, max_depth=6, as_of=datetime.now(UTC), max_rows=100)
        assert rows == []  # SUP-002 is only an ALTERNATIVE_SUPPLIER


async def test_pgvector_similarity_orders_by_cosine_distance():
    from app.embeddings import embed
    async with get_sessionmaker()() as s:
        repo = GraphRepo(s, ACME_ID)
        hits = await repo.search_nodes(embed("Aurora Castings"), "supplier", 3)
        assert hits and hits[0][0].external_key == "SUP-001"
        assert hits[0][1] >= hits[-1][1]


async def test_repositories_never_return_other_tenant_rows():
    async with get_sessionmaker()() as s:
        globex_repo = GraphRepo(s, GLOBEX_ID)
        assert await globex_repo.node_by_key("supplier", "SUP-001") is None
        acme_repo = GraphRepo(s, ACME_ID)
        assert await acme_repo.node_by_key("supplier", "SUP-G01") is None


async def test_idempotency_key_is_unique_per_tenant_and_scope():
    async with get_sessionmaker()() as s:
        from app.db.repositories import ProcurementRepo
        repo = ProcurementRepo(s, GLOBEX_ID)
        key = f"it-{uuid.uuid4().hex}"
        await repo.add_idempotency_key("scope:test", key, "h")
        await s.flush()
        with pytest.raises(IntegrityError):
            await repo.add_idempotency_key("scope:test", key, "h2")
            await s.flush()
        await s.rollback()


async def test_snapshot_versions_and_diff_are_reproducible(client):
    token = await make_token(client, "analyst", ACME)
    snaps = (await client.get("/v1/graph/snapshots?limit=5", headers=bearer(token))).json()
    assert snaps["total"] >= 1 and snaps["items"][0]["version"] >= 1
    if len(snaps["items"]) >= 2:
        a, b = snaps["items"][1]["id"], snaps["items"][0]["id"]
        diff = (await client.get(f"/v1/graph/snapshots/{a}/diff/{b}", headers=bearer(token))).json()
        assert set(diff) == {"from_version", "to_version", "added", "removed", "changed"}


async def test_impact_service_persists_assessment_with_explainable_paths():
    async with get_sessionmaker()() as s:
        principal = Principal(subject="it@test.example", tenant_id=str(ACME_ID), roles=frozenset({"analyst"}))
        repo = GraphRepo(s, ACME_ID)
        origin = await repo.node_by_key("supplier", "SUP-001")
        assessment, result = await analysis_service.run_impact(s, principal, ImpactIn(origin_node_id=origin.id), "it")
        await s.commit()
        assert result.affected_products == ["PRD-DRV"] and result.paths
        assert all(p.steps and p.steps[0].key == "SUP-001" for p in result.paths)
        assert assessment.id is not None


async def test_async_ingestion_populates_pgvector_documents(client):
    token = await make_token(client, "analyst", ACME)
    run = await client.post("/v1/ingestion/runs", headers=bearer(token))
    assert run.status_code == 201 and run.json()["status"] == "succeeded"
    hits = (await client.get("/v1/documents/search?q=port%20alpha%20typhoon", headers=bearer(token))).json()["hits"]
    assert hits and any("Port Alpha" in h["content"] or "typhoon" in h["content"].lower() for h in hits)
