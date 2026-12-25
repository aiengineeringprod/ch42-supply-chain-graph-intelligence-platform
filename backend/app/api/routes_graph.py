"""Graph import, snapshots, versioned diffs and edge corrections."""
from __future__ import annotations

import uuid

from fastapi import APIRouter, Request

from app.api.deps import CurrentPrincipal, DbSession, PagingDep, correlation_id
from app.core.errors import Forbidden
from app.core.policy import get_policy
from app.domain.schemas import EdgeCorrectionIn, GraphImportIn, GraphImportOut
from app.services import graph_service

router = APIRouter(prefix="/v1/graph", tags=["graph"])
ERR = {401: {"description": "Missing or invalid token"}, 403: {"description": "Policy denied"},
       404: {"description": "Not found in this tenant"}, 422: {"description": "Validation failed"}}


def _require(principal, action):
    d = get_policy().decide(principal, action)
    if not d.allowed:
        raise Forbidden(d.reason)


@router.post("/imports", response_model=GraphImportOut, status_code=201, summary="Import a validated graph snapshot",
             responses=ERR)
async def import_graph(body: GraphImportIn, principal: CurrentPrincipal, session: DbSession, request: Request) -> GraphImportOut:
    _require(principal, "graph.import")
    out = await graph_service.import_graph(session, principal, body, correlation_id(request))
    await session.commit()
    return out


@router.get("/snapshots", summary="List graph snapshots (paginated)", responses=ERR)
async def list_snapshots(principal: CurrentPrincipal, session: DbSession, page: PagingDep) -> dict:
    items, total = await graph_service.list_snapshots(session, principal, page.limit, page.offset)
    return {"items": items, "limit": page.limit, "offset": page.offset, "total": total}


@router.get("/snapshots/{snapshot_id}", summary="Get a snapshot with nodes and edges", responses=ERR)
async def get_snapshot(snapshot_id: uuid.UUID, principal: CurrentPrincipal, session: DbSession) -> dict:
    return await graph_service.snapshot_graph(session, principal, snapshot_id)


@router.get("/snapshots/{a}/diff/{b}", summary="Compare two snapshot versions", responses=ERR)
async def diff(a: uuid.UUID, b: uuid.UUID, principal: CurrentPrincipal, session: DbSession) -> dict:
    return await graph_service.diff_snapshots(session, principal, a, b)


@router.post("/edges/{edge_id}/corrections", summary="Correct an edge status or confidence (versioned)", responses=ERR)
async def correct_edge(edge_id: uuid.UUID, body: EdgeCorrectionIn, principal: CurrentPrincipal, session: DbSession,
                       request: Request) -> dict:
    _require(principal, "graph.correct")
    out = await graph_service.correct_edge(session, principal, edge_id, body, correlation_id(request))
    await session.commit()
    return out


@router.get("/edges/{edge_id}/revisions", summary="Versioned audit history of an edge", responses=ERR)
async def revisions(edge_id: uuid.UUID, principal: CurrentPrincipal, session: DbSession) -> list[dict]:
    return await graph_service.edge_history(session, principal, edge_id)
