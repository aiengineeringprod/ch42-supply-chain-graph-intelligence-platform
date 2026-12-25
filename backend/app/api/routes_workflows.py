"""Workflow runs: submit, inspect transitions and checkpoints, cancel. Runs execute the LangGraph orchestrator."""
from __future__ import annotations

import uuid

from fastapi import APIRouter, Request

from app.api.deps import CurrentPrincipal, DbSession, PagingDep, correlation_id
from app.core.errors import Forbidden, NotFound
from app.core.policy import get_policy
from app.db.repositories import WorkflowRepo
from app.domain.schemas import WorkflowRunIn
from app.services.common import tenant_uuid
from app.workflows import orchestrator

router = APIRouter(prefix="/v1/workflows/runs", tags=["workflows"])


def _run(r) -> dict:
    return {"id": str(r.id), "risk_event_id": str(r.risk_event_id), "snapshot_id": str(r.snapshot_id), "status": r.status,
            "current_node": r.current_node, "error": r.error, "state": r.state, "version": r.version,
            "created_by": r.created_by, "created_at": r.created_at.isoformat(), "updated_at": r.updated_at.isoformat()}


@router.post("", status_code=201, summary="Start the primary workflow for a risk event",
             responses={403: {"description": "Policy denied"}, 404: {"description": "Risk event not found"},
                        409: {"description": "No graph snapshot"}})
async def start(body: WorkflowRunIn, principal: CurrentPrincipal, session: DbSession, request: Request) -> dict:
    if not get_policy().decide(principal, "workflow.run").allowed:
        raise Forbidden("workflow.run denied")
    run = await orchestrator.start_run(session, principal, body.risk_event_id, body.max_depth, correlation_id(request))
    return _run(run)


@router.get("", summary="List workflow runs (paginated)")
async def list_runs(principal: CurrentPrincipal, session: DbSession, page: PagingDep) -> dict:
    rows, total = await WorkflowRepo(session, uuid.UUID(tenant_uuid(principal))).list_runs(page.limit, page.offset)
    return {"items": [_run(r) for r in rows], "limit": page.limit, "offset": page.offset, "total": total}


@router.get("/{run_id}", summary="Get a run with its transition history", responses={404: {"description": "Not found"}})
async def get_run(run_id: uuid.UUID, principal: CurrentPrincipal, session: DbSession) -> dict:
    repo = WorkflowRepo(session, uuid.UUID(tenant_uuid(principal)))
    run = await repo.get_run(run_id)
    if run is None:
        raise NotFound("workflow run not found")
    trans = await repo.transitions(run_id)
    return {**_run(run), "transitions": [{"from": t.from_status, "to": t.to_status, "node": t.node, "detail": t.detail,
                                          "at": t.created_at.isoformat()} for t in trans]}


@router.post("/{run_id}/cancel", summary="Cancel a run that is queued, running or awaiting review",
             responses={404: {"description": "Not found"}, 409: {"description": "Run is terminal"}})
async def cancel(run_id: uuid.UUID, principal: CurrentPrincipal, session: DbSession) -> dict:
    return _run(await orchestrator.cancel_run(session, principal, run_id))


@router.post("/{run_id}/resume", summary="Complete a run awaiting review (idempotent)",
             responses={404: {"description": "Not found"}, 409: {"description": "Run is not awaiting review"},
                        403: {"description": "Policy denied"}})
async def resume(run_id: uuid.UUID, principal: CurrentPrincipal, session: DbSession) -> dict:
    if not get_policy().decide(principal, "workflow.run").allowed:
        raise Forbidden("workflow.run denied")
    return _run(await orchestrator.resume_run(session, principal, run_id))
