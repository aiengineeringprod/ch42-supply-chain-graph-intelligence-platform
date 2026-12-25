"""Tenant-scoped repositories. Every query takes tenant_id; cross-tenant ids simply return None (-> 404)."""
from __future__ import annotations

import uuid
from datetime import UTC, datetime

from sqlalchemy import and_, func, select, text, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import models as m


def utcnow() -> datetime:
    return datetime.now(UTC)


class TenantRepo:
    def __init__(self, session: AsyncSession):
        self.s = session

    async def by_slug(self, slug: str) -> m.Tenant | None:
        return (await self.s.execute(select(m.Tenant).where(m.Tenant.slug == slug))).scalar_one_or_none()


class GraphRepo:
    def __init__(self, session: AsyncSession, tenant_id: uuid.UUID):
        self.s, self.t = session, tenant_id

    async def next_version(self) -> int:
        cur = await self.s.scalar(select(func.max(m.GraphSnapshot.version)).where(m.GraphSnapshot.tenant_id == self.t))
        return (cur or 0) + 1

    async def add_snapshot(self, source_name: str) -> m.GraphSnapshot:
        snap = m.GraphSnapshot(id=uuid.uuid4(), tenant_id=self.t, version=await self.next_version(), source_name=source_name)
        self.s.add(snap)
        await self.s.flush()
        return snap

    async def latest_snapshot(self) -> m.GraphSnapshot | None:
        return (await self.s.execute(
            select(m.GraphSnapshot).where(m.GraphSnapshot.tenant_id == self.t).order_by(m.GraphSnapshot.version.desc()).limit(1)
        )).scalar_one_or_none()

    async def get_snapshot(self, snapshot_id: uuid.UUID) -> m.GraphSnapshot | None:
        return (await self.s.execute(select(m.GraphSnapshot).where(
            m.GraphSnapshot.id == snapshot_id, m.GraphSnapshot.tenant_id == self.t))).scalar_one_or_none()

    async def list_snapshots(self, limit: int, offset: int) -> tuple[list[m.GraphSnapshot], int]:
        base = select(m.GraphSnapshot).where(m.GraphSnapshot.tenant_id == self.t)
        total = await self.s.scalar(select(func.count()).select_from(base.subquery()))
        rows = (await self.s.execute(base.order_by(m.GraphSnapshot.version.desc()).limit(limit).offset(offset))).scalars().all()
        return list(rows), int(total or 0)

    async def upsert_node(self, kind: str, key: str, name: str, attributes: dict, embedding: list[float]) -> m.GraphNode:
        node = (await self.s.execute(select(m.GraphNode).where(
            m.GraphNode.tenant_id == self.t, m.GraphNode.kind == kind, m.GraphNode.external_key == key))).scalar_one_or_none()
        if node is None:
            node = m.GraphNode(id=uuid.uuid4(), tenant_id=self.t, kind=kind, external_key=key, name=name,
                               attributes=attributes, embedding=embedding)
            self.s.add(node)
        else:
            node.name, node.attributes, node.embedding = name, attributes, embedding
        await self.s.flush()
        return node

    async def node_by_key(self, kind: str | None, key: str) -> m.GraphNode | None:
        cond = [m.GraphNode.tenant_id == self.t, m.GraphNode.external_key == key]
        if kind:
            cond.append(m.GraphNode.kind == kind)
        return (await self.s.execute(select(m.GraphNode).where(and_(*cond)))).scalars().first()

    async def get_node(self, node_id: uuid.UUID) -> m.GraphNode | None:
        return (await self.s.execute(select(m.GraphNode).where(
            m.GraphNode.id == node_id, m.GraphNode.tenant_id == self.t))).scalar_one_or_none()

    async def nodes_by_ids(self, ids: list[uuid.UUID]) -> dict[uuid.UUID, m.GraphNode]:
        if not ids:
            return {}
        rows = (await self.s.execute(select(m.GraphNode).where(
            m.GraphNode.tenant_id == self.t, m.GraphNode.id.in_(ids)))).scalars().all()
        return {n.id: n for n in rows}

    async def search_nodes(self, vector: list[float], kind: str | None, limit: int) -> list[tuple[m.GraphNode, float]]:
        dist = m.GraphNode.embedding.cosine_distance(vector).label("dist")
        cond = [m.GraphNode.tenant_id == self.t, m.GraphNode.embedding.is_not(None)]
        if kind:
            cond.append(m.GraphNode.kind == kind)
        rows = (await self.s.execute(select(m.GraphNode, dist).where(and_(*cond)).order_by(dist).limit(limit))).all()
        return [(node, 1.0 - float(d)) for node, d in rows]

    async def add_edge(self, snapshot_id: uuid.UUID, src: uuid.UUID, dst: uuid.UUID, edge_type: str, status: str,
                       confidence: float, valid_from: datetime, valid_to: datetime | None, source_id: uuid.UUID | None) -> m.GraphEdge:
        edge = m.GraphEdge(id=uuid.uuid4(), tenant_id=self.t, snapshot_id=snapshot_id, src_id=src, dst_id=dst,
                           edge_type=edge_type, status=status, confidence=confidence, valid_from=valid_from,
                           valid_to=valid_to, source_id=source_id)
        self.s.add(edge)
        await self.s.flush()
        return edge

    async def copy_edges(self, from_snapshot: uuid.UUID, to_snapshot: uuid.UUID) -> int:
        """Carry the previous graph forward so each snapshot is a complete, comparable version."""
        res = await self.s.execute(text("""
            INSERT INTO graph_edges (id, tenant_id, snapshot_id, src_id, dst_id, edge_type, status, confidence,
                                     valid_from, valid_to, source_id, created_at)
            SELECT gen_random_uuid(), tenant_id, :to_snap, src_id, dst_id, edge_type, status, confidence,
                   valid_from, valid_to, source_id, now()
            FROM graph_edges WHERE tenant_id = :t AND snapshot_id = :from_snap
            ON CONFLICT (snapshot_id, src_id, dst_id, edge_type) DO NOTHING
        """), {"t": self.t, "to_snap": to_snapshot, "from_snap": from_snapshot})
        return res.rowcount or 0

    async def count_edges(self, snapshot_id: uuid.UUID) -> int:
        return int(await self.s.scalar(select(func.count()).select_from(m.GraphEdge).where(
            m.GraphEdge.tenant_id == self.t, m.GraphEdge.snapshot_id == snapshot_id)) or 0)

    async def set_snapshot_counts(self, snapshot_id: uuid.UUID, nodes: int, edges: int) -> None:
        await self.s.execute(update(m.GraphSnapshot).where(m.GraphSnapshot.id == snapshot_id, m.GraphSnapshot.tenant_id == self.t)
                             .values(node_count=nodes, edge_count=edges))

    async def edges_for_snapshot(self, snapshot_id: uuid.UUID) -> list[m.GraphEdge]:
        return list((await self.s.execute(select(m.GraphEdge).where(
            m.GraphEdge.tenant_id == self.t, m.GraphEdge.snapshot_id == snapshot_id))).scalars().all())

    async def get_edge(self, edge_id: uuid.UUID) -> m.GraphEdge | None:
        return (await self.s.execute(select(m.GraphEdge).where(
            m.GraphEdge.id == edge_id, m.GraphEdge.tenant_id == self.t))).scalar_one_or_none()

    async def next_edge_revision(self, edge_id: uuid.UUID) -> int:
        cur = await self.s.scalar(select(func.max(m.GraphEdgeRevision.revision)).where(
            m.GraphEdgeRevision.edge_id == edge_id, m.GraphEdgeRevision.tenant_id == self.t))
        return (cur or 0) + 1

    async def add_edge_revision(self, edge_id: uuid.UUID, changes: dict, reason: str, actor: str) -> m.GraphEdgeRevision:
        rev = m.GraphEdgeRevision(id=uuid.uuid4(), tenant_id=self.t, edge_id=edge_id,
                                  revision=await self.next_edge_revision(edge_id), changes=changes, reason=reason, actor=actor)
        self.s.add(rev)
        await self.s.flush()
        return rev

    async def edge_revisions(self, edge_id: uuid.UUID) -> list[m.GraphEdgeRevision]:
        return list((await self.s.execute(select(m.GraphEdgeRevision).where(
            m.GraphEdgeRevision.tenant_id == self.t, m.GraphEdgeRevision.edge_id == edge_id)
            .order_by(m.GraphEdgeRevision.revision))).scalars().all())

    async def traverse(self, snapshot_id: uuid.UUID, origin: uuid.UUID, *, downstream: bool, max_depth: int,
                       as_of: datetime, max_rows: int) -> list[dict]:
        """Bounded recursive CTE over the adjacency table. Cycle-safe via path arrays; depth and rows capped."""
        if downstream:
            here, nxt = "src_id", "dst_id"
        else:
            here, nxt = "dst_id", "src_id"
        sql = text(f"""
            WITH RECURSIVE walk AS (
              SELECT e.{nxt} AS node_id, 1 AS depth,
                     ARRAY[e.{here}, e.{nxt}]::uuid[] AS path,
                     ARRAY[e.id]::uuid[] AS edge_path,
                     ARRAY[e.status]::text[] AS status_path,
                     e.confidence AS conf
              FROM graph_edges e
              WHERE e.tenant_id = :t AND e.snapshot_id = :snap AND e.{here} = :origin
                AND e.edge_type <> 'ALTERNATIVE_SUPPLIER'
                AND e.valid_from <= :as_of AND (e.valid_to IS NULL OR e.valid_to > :as_of)
              UNION ALL
              SELECT e.{nxt}, w.depth + 1, w.path || e.{nxt}, w.edge_path || e.id,
                     w.status_path || e.status, LEAST(w.conf, e.confidence)
              FROM walk w
              JOIN graph_edges e ON e.{here} = w.node_id AND e.snapshot_id = :snap AND e.tenant_id = :t
              WHERE w.depth < :max_depth
                AND e.edge_type <> 'ALTERNATIVE_SUPPLIER'
                AND e.valid_from <= :as_of AND (e.valid_to IS NULL OR e.valid_to > :as_of)
                AND NOT (e.{nxt} = ANY (w.path))
            )
            SELECT node_id, depth, path, edge_path, status_path, conf FROM walk LIMIT :max_rows
        """)
        rows = (await self.s.execute(sql, {"t": self.t, "snap": snapshot_id, "origin": origin, "as_of": as_of,
                                           "max_depth": max_depth, "max_rows": max_rows})).all()
        return [{"node_id": r.node_id, "depth": r.depth, "path": list(r.path), "edge_path": list(r.edge_path),
                 "status_path": list(r.status_path), "confidence": float(r.conf)} for r in rows]


class RiskRepo:
    def __init__(self, session: AsyncSession, tenant_id: uuid.UUID):
        self.s, self.t = session, tenant_id

    async def add_evidence(self, kind: str, ref: str, content_hash: str, event_time: datetime | None) -> m.EvidenceSource:
        ev = m.EvidenceSource(id=uuid.uuid4(), tenant_id=self.t, kind=kind, ref=ref, content_hash=content_hash, event_time=event_time)
        self.s.add(ev)
        await self.s.flush()
        return ev

    async def add_risk_event(self, **kwargs) -> m.RiskEvent:
        ev = m.RiskEvent(id=uuid.uuid4(), tenant_id=self.t, **kwargs)
        self.s.add(ev)
        await self.s.flush()
        return ev

    async def get_risk_event(self, risk_id: uuid.UUID) -> m.RiskEvent | None:
        return (await self.s.execute(select(m.RiskEvent).where(
            m.RiskEvent.id == risk_id, m.RiskEvent.tenant_id == self.t))).scalar_one_or_none()

    async def list_risk_events(self, limit: int, offset: int) -> tuple[list[m.RiskEvent], int]:
        base = select(m.RiskEvent).where(m.RiskEvent.tenant_id == self.t)
        total = await self.s.scalar(select(func.count()).select_from(base.subquery()))
        rows = (await self.s.execute(base.order_by(m.RiskEvent.ingested_at.desc()).limit(limit).offset(offset))).scalars().all()
        return list(rows), int(total or 0)

    async def add_link(self, risk_id: uuid.UUID, node_id: uuid.UUID, confidence: float) -> None:
        self.s.add(m.RiskEventLink(id=uuid.uuid4(), tenant_id=self.t, risk_event_id=risk_id, node_id=node_id,
                                   confidence=confidence, link_status="inferred"))
        await self.s.flush()

    async def links_for(self, risk_id: uuid.UUID) -> list[m.RiskEventLink]:
        return list((await self.s.execute(select(m.RiskEventLink).where(
            m.RiskEventLink.tenant_id == self.t, m.RiskEventLink.risk_event_id == risk_id))).scalars().all())


class DocumentRepo:
    def __init__(self, session: AsyncSession, tenant_id: uuid.UUID):
        self.s, self.t = session, tenant_id

    async def add_chunks(self, evidence_id: uuid.UUID, title: str, chunks: list[tuple[int, str, list[float]]]) -> int:
        for idx, content, vec in chunks:
            self.s.add(m.Document(id=uuid.uuid4(), tenant_id=self.t, evidence_id=evidence_id, title=title,
                                  chunk_index=idx, content=content, embedding=vec))
        await self.s.flush()
        return len(chunks)

    async def search(self, vector: list[float], limit: int) -> list[tuple[m.Document, float]]:
        dist = m.Document.embedding.cosine_distance(vector).label("dist")
        rows = (await self.s.execute(select(m.Document, dist).where(m.Document.tenant_id == self.t)
                                     .order_by(dist).limit(limit))).all()
        return [(d, 1.0 - float(x)) for d, x in rows]

    async def count(self) -> int:
        return int(await self.s.scalar(select(func.count()).select_from(m.Document).where(m.Document.tenant_id == self.t)) or 0)


class IngestionRepo:
    def __init__(self, session: AsyncSession, tenant_id: uuid.UUID):
        self.s, self.t = session, tenant_id

    async def start(self, source: str) -> m.IngestionRun:
        run = m.IngestionRun(id=uuid.uuid4(), tenant_id=self.t, source=source, status="running")
        self.s.add(run)
        await self.s.flush()
        return run

    async def list_runs(self, limit: int = 20) -> list[m.IngestionRun]:
        return list((await self.s.execute(select(m.IngestionRun).where(m.IngestionRun.tenant_id == self.t)
                                          .order_by(m.IngestionRun.started_at.desc()).limit(limit))).scalars().all())


class ProcurementRepo:
    def __init__(self, session: AsyncSession, tenant_id: uuid.UUID):
        self.s, self.t = session, tenant_id

    async def add_proposal(self, **kwargs) -> m.MitigationProposal:
        p = m.MitigationProposal(id=uuid.uuid4(), tenant_id=self.t, version=1, **kwargs)
        self.s.add(p)
        await self.s.flush()
        return p

    async def get_proposal(self, pid: uuid.UUID) -> m.MitigationProposal | None:
        return (await self.s.execute(select(m.MitigationProposal).where(
            m.MitigationProposal.id == pid, m.MitigationProposal.tenant_id == self.t))).scalar_one_or_none()

    async def list_proposals(self, limit: int, offset: int) -> tuple[list[m.MitigationProposal], int]:
        base = select(m.MitigationProposal).where(m.MitigationProposal.tenant_id == self.t)
        total = await self.s.scalar(select(func.count()).select_from(base.subquery()))
        rows = (await self.s.execute(base.order_by(m.MitigationProposal.created_at.desc()).limit(limit).offset(offset))).scalars().all()
        return list(rows), int(total or 0)

    async def set_status(self, proposal: m.MitigationProposal, status: str, external_ref: str | None = None) -> None:
        """Compare-and-set on version so concurrent writers cannot silently overwrite a state transition."""
        values = {"status": status, "version": m.MitigationProposal.version + 1, "updated_at": utcnow()}
        if external_ref is not None:
            values["external_ref"] = external_ref
        res = await self.s.execute(update(m.MitigationProposal).where(
            m.MitigationProposal.id == proposal.id, m.MitigationProposal.tenant_id == self.t,
            m.MitigationProposal.version == proposal.version).values(**values))
        if res.rowcount != 1:
            raise RuntimeError("proposal version conflict")
        await self.s.refresh(proposal)

    async def add_approval(self, **kwargs) -> m.Approval:
        a = m.Approval(id=uuid.uuid4(), tenant_id=self.t, **kwargs)
        self.s.add(a)
        await self.s.flush()
        return a

    async def get_approval(self, aid: uuid.UUID) -> m.Approval | None:
        return (await self.s.execute(select(m.Approval).where(m.Approval.id == aid, m.Approval.tenant_id == self.t))).scalar_one_or_none()

    async def list_approvals(self, limit: int = 100) -> list[m.Approval]:
        return list((await self.s.execute(select(m.Approval).where(m.Approval.tenant_id == self.t)
                                          .order_by(m.Approval.created_at.desc()).limit(limit))).scalars().all())

    async def consume_approval(self, approval_id: uuid.UUID) -> bool:
        """Single-use: atomic status flip. Returns False if another request already consumed it."""
        res = await self.s.execute(update(m.Approval).where(
            m.Approval.id == approval_id, m.Approval.tenant_id == self.t, m.Approval.status == "approved",
            m.Approval.expires_at > utcnow()).values(status="consumed", consumed_at=utcnow()))
        return res.rowcount == 1

    async def idempotency_get(self, scope: str, key: str) -> m.IdempotencyKey | None:
        return (await self.s.execute(select(m.IdempotencyKey).where(
            m.IdempotencyKey.tenant_id == self.t, m.IdempotencyKey.scope == scope, m.IdempotencyKey.key == key))).scalar_one_or_none()

    async def add_idempotency_key(self, scope: str, key: str, request_hash: str) -> m.IdempotencyKey:
        rec = m.IdempotencyKey(id=uuid.uuid4(), tenant_id=self.t, scope=scope, key=key, request_hash=request_hash)
        self.s.add(rec)
        await self.s.flush()
        return rec

    async def idempotency_for_scope(self, scope: str) -> m.IdempotencyKey | None:
        return (await self.s.execute(select(m.IdempotencyKey).where(
            m.IdempotencyKey.tenant_id == self.t, m.IdempotencyKey.scope == scope)
            .order_by(m.IdempotencyKey.created_at.desc()).limit(1))).scalar_one_or_none()

    async def erp_get(self, key: str) -> m.ErpSandboxRecord | None:
        return (await self.s.execute(select(m.ErpSandboxRecord).where(
            m.ErpSandboxRecord.idempotency_key == key, m.ErpSandboxRecord.tenant_id == self.t))).scalar_one_or_none()


class WorkflowRepo:
    def __init__(self, session: AsyncSession, tenant_id: uuid.UUID):
        self.s, self.t = session, tenant_id

    async def create_run(self, **kwargs) -> m.WorkflowRun:
        run = m.WorkflowRun(id=uuid.uuid4(), tenant_id=self.t, **kwargs)
        self.s.add(run)
        await self.s.flush()
        return run

    async def get_run(self, run_id: uuid.UUID) -> m.WorkflowRun | None:
        return (await self.s.execute(select(m.WorkflowRun).where(
            m.WorkflowRun.id == run_id, m.WorkflowRun.tenant_id == self.t))).scalar_one_or_none()

    async def list_runs(self, limit: int, offset: int) -> tuple[list[m.WorkflowRun], int]:
        base = select(m.WorkflowRun).where(m.WorkflowRun.tenant_id == self.t)
        total = await self.s.scalar(select(func.count()).select_from(base.subquery()))
        rows = (await self.s.execute(base.order_by(m.WorkflowRun.created_at.desc()).limit(limit).offset(offset))).scalars().all()
        return list(rows), int(total or 0)

    async def add_transition(self, run_id: uuid.UUID, from_status: str | None, to_status: str, node: str | None, detail: dict) -> None:
        self.s.add(m.WorkflowTransition(id=uuid.uuid4(), tenant_id=self.t, run_id=run_id, from_status=from_status,
                                        to_status=to_status, node=node, detail=detail))
        await self.s.flush()

    async def transitions(self, run_id: uuid.UUID) -> list[m.WorkflowTransition]:
        return list((await self.s.execute(select(m.WorkflowTransition).where(
            m.WorkflowTransition.tenant_id == self.t, m.WorkflowTransition.run_id == run_id)
            .order_by(m.WorkflowTransition.created_at))).scalars().all())


class ImpactRepo:
    def __init__(self, session: AsyncSession, tenant_id: uuid.UUID):
        self.s, self.t = session, tenant_id

    async def add(self, **kwargs) -> m.ImpactAssessment:
        a = m.ImpactAssessment(id=uuid.uuid4(), tenant_id=self.t, **kwargs)
        self.s.add(a)
        await self.s.flush()
        return a

    async def get(self, aid: uuid.UUID) -> m.ImpactAssessment | None:
        return (await self.s.execute(select(m.ImpactAssessment).where(
            m.ImpactAssessment.id == aid, m.ImpactAssessment.tenant_id == self.t))).scalar_one_or_none()


class ScenarioRepo:
    def __init__(self, session: AsyncSession, tenant_id: uuid.UUID):
        self.s, self.t = session, tenant_id

    async def add(self, **kwargs) -> m.Scenario:
        sc = m.Scenario(id=uuid.uuid4(), tenant_id=self.t, **kwargs)
        self.s.add(sc)
        await self.s.flush()
        return sc

    async def get(self, sid: uuid.UUID) -> m.Scenario | None:
        return (await self.s.execute(select(m.Scenario).where(m.Scenario.id == sid, m.Scenario.tenant_id == self.t))).scalar_one_or_none()


class AuditRepo:
    def __init__(self, session: AsyncSession, tenant_id: uuid.UUID):
        self.s, self.t = session, tenant_id

    async def append(self, **kwargs) -> m.AuditEvent:
        ev = m.AuditEvent(id=uuid.uuid4(), tenant_id=self.t, **kwargs)
        self.s.add(ev)
        await self.s.flush()
        return ev

    async def list(self, limit: int, offset: int, resource_type: str | None = None) -> tuple[list[m.AuditEvent], int]:
        cond = [m.AuditEvent.tenant_id == self.t]
        if resource_type:
            cond.append(m.AuditEvent.resource_type == resource_type)
        base = select(m.AuditEvent).where(and_(*cond))
        total = await self.s.scalar(select(func.count()).select_from(base.subquery()))
        rows = (await self.s.execute(base.order_by(m.AuditEvent.created_at.desc()).limit(limit).offset(offset))).scalars().all()
        return list(rows), int(total or 0)
