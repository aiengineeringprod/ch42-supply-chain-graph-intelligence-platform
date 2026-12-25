"""Risk events, ingestion runs and document search (pgvector)."""
from __future__ import annotations

import uuid

from fastapi import APIRouter, Query, Request

from app.api.deps import CurrentPrincipal, DbSession, PagingDep, correlation_id
from app.core.errors import Forbidden
from app.core.policy import get_policy
from app.db.repositories import GraphRepo, IngestionRepo, RiskRepo
from app.domain.schemas import RiskEventIn
from app.services import risk_service
from app.services.common import tenant_uuid

router = APIRouter(tags=["risk and ingestion"])


@router.post("/v1/risk-events", status_code=201, summary="Ingest a risk event and link it to graph entities",
             responses={403: {"description": "Policy denied"}, 422: {"description": "Validation failed"}})
async def create_risk(body: RiskEventIn, principal: CurrentPrincipal, session: DbSession, request: Request) -> dict:
    if not get_policy().decide(principal, "risk.create").allowed:
        raise Forbidden("risk.create denied for this role")
    out = await risk_service.create_risk_event(session, principal, body, correlation_id(request))
    await session.commit()
    return out


@router.get("/v1/risk-events", summary="List risk events (paginated)")
async def list_risks(principal: CurrentPrincipal, session: DbSession, page: PagingDep) -> dict:
    tenant = uuid.UUID(tenant_uuid(principal))
    repo = RiskRepo(session, tenant)
    rows, total = await repo.list_risk_events(page.limit, page.offset)
    graph = GraphRepo(session, tenant)
    items = []
    for r in rows:
        links = await repo.links_for(r.id)
        nodes = await graph.nodes_by_ids([link.node_id for link in links]) if links else {}
        linked = [{"node_id": str(link.node_id), "key": nodes[link.node_id].external_key,
                   "kind": nodes[link.node_id].kind, "name": nodes[link.node_id].name,
                   "confidence": link.confidence, "match_status": "suggested",
                   "evidence_ref": f"risk_event_links:{link.id}"}
                  for link in links if link.node_id in nodes]
        items.append({"id": str(r.id), "title": r.title, "kind": r.kind, "severity": r.severity,
                      "event_time": r.event_time.isoformat(), "linked_nodes": linked})
    return {"items": items, "limit": page.limit, "offset": page.offset, "total": total}


@router.post("/v1/ingestion/runs", status_code=201, summary="Run the document ingestion pipeline into pgvector",
             responses={403: {"description": "Policy denied"}, 500: {"description": "Ingestion failed (recorded)"}})
async def run_ingestion(principal: CurrentPrincipal, session: DbSession, request: Request) -> dict:
    if not get_policy().decide(principal, "ingestion.run").allowed:
        raise Forbidden("ingestion.run denied for this role")
    out = await risk_service.run_ingestion(session, principal, correlation_id(request))
    await session.commit()
    return out


@router.get("/v1/ingestion/runs", summary="List ingestion runs")
async def list_runs(principal: CurrentPrincipal, session: DbSession) -> list[dict]:
    runs = await IngestionRepo(session, uuid.UUID(tenant_uuid(principal))).list_runs()
    return [{"id": str(r.id), "source": r.source, "status": r.status, "documents_loaded": r.documents_loaded,
             "chunks_written": r.chunks_written, "error": r.error, "started_at": r.started_at.isoformat()} for r in runs]


@router.get("/v1/documents/search", summary="Semantic search over ingested documents (pgvector cosine)")
async def search(principal: CurrentPrincipal, session: DbSession, q: str = Query(min_length=2, max_length=300),
                 limit: int = Query(default=5, ge=1, le=20)) -> dict:
    hits = await risk_service.search_documents(session, principal, q, limit)
    return {"query": q, "hits": hits}


