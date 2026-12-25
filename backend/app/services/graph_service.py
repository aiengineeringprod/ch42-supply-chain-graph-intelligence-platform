"""Graph import, snapshot views, versioned diffs and analyst corrections (all tenant-scoped and audited)."""
from __future__ import annotations

import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.graph_construction_agent import validate_edges
from app.core.errors import Unprocessable
from app.core.policy import Principal
from app.core.telemetry import GRAPH_NODES
from app.db import models as m
from app.db.repositories import GraphRepo, RiskRepo
from app.domain.schemas import EdgeCorrectionIn, GraphImportIn, GraphImportOut
from app.embeddings import embed
from app.services.audit import record
from app.services.common import canonical_hash, require


def _ref(kind_key: str) -> tuple[str, str]:
    kind, _, key = kind_key.partition(":")
    return kind, key


async def import_graph(session: AsyncSession, principal: Principal, payload: GraphImportIn, correlation_id: str) -> GraphImportOut:
    tenant = uuid.UUID(principal.tenant_id)
    repo = GraphRepo(session, tenant)
    node_keys = {f"{n.kind}:{n.key}" for n in payload.nodes}
    validation = validate_edges(node_keys, [e.model_dump() for e in payload.edges])
    evidence = await RiskRepo(session, tenant).add_evidence(
        kind=payload.provenance.source_kind, ref=payload.provenance.source_ref,
        content_hash=canonical_hash(payload.model_dump(mode="json")), event_time=payload.provenance.event_time)
    previous = await repo.latest_snapshot()
    snap = await repo.add_snapshot(payload.source_name)
    if previous is not None:
        await repo.copy_edges(previous.id, snap.id)
    nodes = {}
    for n in payload.nodes:
        vec = embed(f"{n.name} {n.kind}")
        nodes[f"{n.kind}:{n.key}"] = await repo.upsert_node(n.kind, n.key, n.name, n.attributes, vec)
    for idx in validation.accepted_indices:
        e = payload.edges[idx]
        src, dst = nodes[e.source], nodes[e.target]
        existing = (await session.execute(select(m.GraphEdge).where(
            m.GraphEdge.tenant_id == tenant, m.GraphEdge.snapshot_id == snap.id, m.GraphEdge.src_id == src.id,
            m.GraphEdge.dst_id == dst.id, m.GraphEdge.edge_type == e.type))).scalar_one_or_none()
        if existing is None:
            await repo.add_edge(snap.id, src.id, dst.id, e.type, e.status, e.confidence, e.valid_from, e.valid_to, evidence.id)
        else:
            existing.status, existing.confidence = e.status, e.confidence
            existing.valid_from, existing.valid_to, existing.source_id = e.valid_from, e.valid_to, evidence.id
    edge_count = await repo.count_edges(snap.id)
    await repo.set_snapshot_counts(snap.id, len(nodes), edge_count)
    GRAPH_NODES.set(len(nodes))
    await record(session, principal, tenant_id=tenant, action="graph.import", resource_type="graph_snapshot",
                 resource_id=snap.id, decision="allow", outcome="succeeded", correlation_id=correlation_id,
                 details={"version": snap.version, "rejected": len(validation.rejected), "source": payload.source_name})
    return GraphImportOut(snapshot_id=snap.id, version=snap.version, node_count=len(nodes), edge_count=edge_count,
                          rejected=[i.detail for i in validation.rejected])


async def snapshot_graph(session: AsyncSession, principal: Principal, snapshot_id: uuid.UUID) -> dict:
    tenant = uuid.UUID(principal.tenant_id)
    repo = GraphRepo(session, tenant)
    snap = require(await repo.get_snapshot(snapshot_id), "snapshot")
    edges = await repo.edges_for_snapshot(snap.id)
    ids = list({e.src_id for e in edges} | {e.dst_id for e in edges})
    nodes = await repo.nodes_by_ids(ids)
    return {
        "snapshot": {"id": str(snap.id), "version": snap.version, "source_name": snap.source_name,
                     "node_count": snap.node_count, "edge_count": snap.edge_count, "created_at": snap.created_at.isoformat()},
        "nodes": [{"id": str(n.id), "kind": n.kind, "key": n.external_key, "name": n.name} for n in nodes.values()],
        "edges": [{"id": str(e.id), "source": str(e.src_id), "target": str(e.dst_id), "type": e.edge_type,
                   "status": e.status, "confidence": e.confidence, "valid_from": e.valid_from.isoformat(),
                   "valid_to": e.valid_to.isoformat() if e.valid_to else None} for e in edges],
    }


async def diff_snapshots(session: AsyncSession, principal: Principal, a: uuid.UUID, b: uuid.UUID) -> dict:
    tenant = uuid.UUID(principal.tenant_id)
    repo = GraphRepo(session, tenant)
    snap_a = require(await repo.get_snapshot(a), "snapshot")
    snap_b = require(await repo.get_snapshot(b), "snapshot")
    ea, eb = await repo.edges_for_snapshot(snap_a.id), await repo.edges_for_snapshot(snap_b.id)
    nodes = await repo.nodes_by_ids(list({e.src_id for e in ea + eb} | {e.dst_id for e in ea + eb}))

    def label(e):
        return f"{nodes[e.src_id].kind}:{nodes[e.src_id].external_key} -[{e.edge_type}]-> {nodes[e.dst_id].kind}:{nodes[e.dst_id].external_key}"
    ma = {label(e): e for e in ea}
    mb = {label(e): e for e in eb}
    added = sorted(k for k in mb if k not in ma)
    removed = sorted(k for k in ma if k not in mb)
    changed = sorted(k for k in ma if k in mb and (ma[k].confidence != mb[k].confidence or ma[k].status != mb[k].status))
    return {"from_version": snap_a.version, "to_version": snap_b.version, "added": added, "removed": removed, "changed": changed}


async def correct_edge(session: AsyncSession, principal: Principal, edge_id: uuid.UUID, payload: EdgeCorrectionIn,
                       correlation_id: str) -> dict:
    tenant = uuid.UUID(principal.tenant_id)
    repo = GraphRepo(session, tenant)
    edge = require(await repo.get_edge(edge_id), "edge")
    changes: dict = {}
    if payload.status is not None and payload.status != edge.status:
        changes["status"] = {"from": edge.status, "to": payload.status}
        edge.status = payload.status
    if payload.confidence is not None and payload.confidence != edge.confidence:
        changes["confidence"] = {"from": edge.confidence, "to": payload.confidence}
        edge.confidence = payload.confidence
    if not changes:
        raise Unprocessable("correction changes nothing")
    rev = await repo.add_edge_revision(edge.id, changes, payload.reason, principal.subject)
    await record(session, principal, tenant_id=tenant, action="graph.edge.correct", resource_type="graph_edge",
                 resource_id=edge.id, decision="allow", outcome="succeeded", correlation_id=correlation_id,
                 details={"revision": rev.revision, "changes": changes})
    return {"edge_id": str(edge.id), "revision": rev.revision, "changes": changes}


async def edge_history(session: AsyncSession, principal: Principal, edge_id: uuid.UUID) -> list[dict]:
    tenant = uuid.UUID(principal.tenant_id)
    repo = GraphRepo(session, tenant)
    require(await repo.get_edge(edge_id), "edge")
    revs = await repo.edge_revisions(edge_id)
    return [{"revision": r.revision, "changes": r.changes, "reason": r.reason, "actor": r.actor,
             "created_at": r.created_at.isoformat()} for r in revs]


async def confirm_entity(session: AsyncSession, principal: Principal, node_id: uuid.UUID, reason: str,
                         correlation_id: str) -> dict:
    tenant = uuid.UUID(principal.tenant_id)
    node = require(await GraphRepo(session, tenant).get_node(node_id), "node")
    session.add(m.EntityMatch(id=uuid.uuid4(), tenant_id=tenant, query_text=reason[:500], candidate_node_id=node.id,
                              confidence=1.0, match_status="confirmed", actor=principal.subject))
    await session.flush()
    await record(session, principal, tenant_id=tenant, action="entity.confirm", resource_type="graph_node",
                 resource_id=node.id, decision="allow", outcome="succeeded", correlation_id=correlation_id,
                 details={"reason": reason})
    return {"node_id": str(node.id), "key": node.external_key, "match_status": "confirmed"}


async def list_snapshots(session: AsyncSession, principal: Principal, limit: int, offset: int):
    tenant = uuid.UUID(principal.tenant_id)
    rows, total = await GraphRepo(session, tenant).list_snapshots(limit, offset)
    items = [{"id": str(s.id), "version": s.version, "source_name": s.source_name, "status": s.status,
              "node_count": s.node_count, "edge_count": s.edge_count, "created_at": s.created_at.isoformat()} for s in rows]
    return items, total


