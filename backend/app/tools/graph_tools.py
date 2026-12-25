"""Graph and risk tool group. Read tools are side-effect free; impact.assess persists a local assessment."""
from __future__ import annotations

import uuid

from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.policy import Principal
from app.db.repositories import RiskRepo
from app.domain.schemas import ImpactIn
from app.services import analysis_service, graph_service, risk_service
from app.services.common import tenant_uuid
from app.tools.registry import REGISTRY, ToolSpec


class SnapshotInput(BaseModel):
    snapshot_id: uuid.UUID | None = None


class EntityInput(BaseModel):
    text: str = Field(min_length=2, max_length=500)
    limit: int = Field(default=5, ge=1, le=20)


class DependencyInput(BaseModel):
    product_key: str = Field(min_length=1, max_length=120)
    max_depth: int = Field(default=5, ge=1, le=6)


class RiskListInput(BaseModel):
    limit: int = Field(default=20, ge=1, le=100)


class ImpactInput(BaseModel):
    origin_node_id: uuid.UUID | None = None
    risk_event_id: uuid.UUID | None = None
    max_depth: int = Field(default=5, ge=1, le=6)


async def _snapshot(principal: Principal, session: AsyncSession, args: SnapshotInput, cid: str) -> dict:
    from app.db.repositories import GraphRepo
    sid = args.snapshot_id
    if sid is None:
        latest = await GraphRepo(session, uuid.UUID(tenant_uuid(principal))).latest_snapshot()
        if latest is None:
            return {"snapshot": None}
        sid = latest.id
    return await graph_service.snapshot_graph(session, principal, sid)


async def _entities(principal: Principal, session: AsyncSession, args: EntityInput, cid: str) -> dict:
    res = await risk_service.link_candidates(session, uuid.UUID(tenant_uuid(principal)), args.text, limit=args.limit)
    return res.model_dump(mode="json")


async def _dependency(principal: Principal, session: AsyncSession, args: DependencyInput, cid: str) -> dict:
    return await analysis_service.dependency_paths(session, principal, args.product_key, args.max_depth)


async def _risks(principal: Principal, session: AsyncSession, args: RiskListInput, cid: str) -> dict:
    rows, total = await RiskRepo(session, uuid.UUID(tenant_uuid(principal))).list_risk_events(args.limit, 0)
    return {"total": total, "items": [{"id": str(r.id), "title": r.title, "kind": r.kind, "severity": r.severity} for r in rows]}


async def _impact(principal: Principal, session: AsyncSession, args: ImpactInput, cid: str) -> dict:
    assessment, result = await analysis_service.run_impact(
        session, principal, ImpactIn(**args.model_dump()), cid)
    return {"assessment_id": str(assessment.id), "result": result.model_dump(mode="json")}


def _register() -> None:
    specs = [
        ToolSpec("graph.snapshot", "Read a graph snapshot (nodes and edges with provenance and confidence).",
                 SnapshotInput, "graph.read", "read", _snapshot),
        ToolSpec("entity.resolve", "Match free text to graph entities with confidence scores.",
                 EntityInput, "entity.resolve", "read", _entities),
        ToolSpec("graph.dependency_paths", "Bounded upstream dependency paths for a product.",
                 DependencyInput, "graph.read", "read", _dependency),
        ToolSpec("risk.list", "List recent risk events for the tenant.",
                 RiskListInput, "risk.read", "read", _risks),
        ToolSpec("impact.assess", "Run bounded downstream impact propagation and store the assessment.",
                 ImpactInput, "impact.run", "local_write", _impact, timeout_seconds=10.0),
    ]
    for s in specs:
        if s.name not in REGISTRY.names():
            REGISTRY.register(s)


_register()
