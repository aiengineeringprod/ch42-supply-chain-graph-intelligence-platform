"""Mitigation proposals, approvals and the approval-gated ERP submit (idempotent, single-use tokens)."""
from __future__ import annotations

import uuid

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

from app.api.deps import (
    ApprovalIdHeader,
    ApprovalTokenHeader,
    CurrentPrincipal,
    DbSession,
    IdempotencyKeyHeader,
    PagingDep,
    correlation_id,
)
from app.core.errors import BadRequest, Forbidden, Unprocessable
from app.core.policy import get_policy
from app.db.repositories import ProcurementRepo
from app.domain.schemas import ApprovalDecisionIn, ApprovalRequestIn, MitigationIn
from app.services import procurement_service
from app.services.common import tenant_uuid

router = APIRouter(tags=["procurement"])
MUTATION_ERR = {401: {"description": "Unauthenticated"}, 403: {"description": "Policy denied / approval invalid"},
                404: {"description": "Not found in this tenant"}, 409: {"description": "State conflict, replay or reuse"},
                422: {"description": "Validation failed or ERP rejected the change"}}


def _proposal(p) -> dict:
    return {"id": str(p.id), "action_type": p.action_type, "target_node_id": str(p.target_node_id), "params": p.params,
            "status": p.status, "external_ref": p.external_ref, "version": p.version,
            "requested_by": p.requested_by, "created_at": p.created_at.isoformat()}


def _approval(a) -> dict:
    return {"id": str(a.id), "proposal_id": str(a.proposal_id), "status": a.status, "requester": a.requester,
            "approver": a.approver, "expires_at": a.expires_at.isoformat(), "action_hash": a.action_hash}


@router.post("/v1/mitigations", status_code=201, summary="Create a mitigation proposal (no external effect)", responses=MUTATION_ERR)
async def create_mitigation(body: MitigationIn, principal: CurrentPrincipal, session: DbSession, request: Request) -> dict:
    if not get_policy().decide(principal, "mitigation.create").allowed:
        raise Forbidden("mitigation.create denied")
    p = await procurement_service.create_proposal(session, principal, body, correlation_id(request))
    await session.commit()
    return _proposal(p)


@router.get("/v1/mitigations", summary="List mitigation proposals (paginated)")
async def list_mitigations(principal: CurrentPrincipal, session: DbSession, page: PagingDep) -> dict:
    rows, total = await ProcurementRepo(session, uuid.UUID(tenant_uuid(principal))).list_proposals(page.limit, page.offset)
    return {"items": [_proposal(p) for p in rows], "limit": page.limit, "offset": page.offset, "total": total}


@router.get("/v1/mitigations/{proposal_id}", summary="Get a mitigation proposal", responses={404: {"description": "Not found"}})
async def get_mitigation(proposal_id: uuid.UUID, principal: CurrentPrincipal, session: DbSession) -> dict:
    return _proposal(await procurement_service.get_proposal(session, principal, proposal_id))


@router.post("/v1/approvals", status_code=201, summary="Request approval for a proposed mitigation", responses=MUTATION_ERR)
async def request_approval(body: ApprovalRequestIn, principal: CurrentPrincipal, session: DbSession, request: Request) -> dict:
    a = await procurement_service.request_approval(session, principal, body, correlation_id(request))
    await session.commit()
    return _approval(a)


@router.get("/v1/approvals", summary="List approvals")
async def list_approvals(principal: CurrentPrincipal, session: DbSession) -> list[dict]:
    return [_approval(a) for a in await ProcurementRepo(session, uuid.UUID(tenant_uuid(principal))).list_approvals()]


@router.post("/v1/approvals/{approval_id}/decision", summary="Approve or reject (procurement_manager, not the requester)",
             description="On approve, the response contains a single-use approval_token shown only once.",
             responses=MUTATION_ERR)
async def decide(approval_id: uuid.UUID, body: ApprovalDecisionIn, principal: CurrentPrincipal, session: DbSession,
                 request: Request) -> dict:
    approval, token = await procurement_service.decide_approval(session, principal, approval_id, body, correlation_id(request))
    await session.commit()
    return {**_approval(approval), "approval_token": token}


@router.post("/v1/mitigations/{proposal_id}/submit", summary="Submit an approved mitigation to the ERP (idempotent)",
             description="Requires Idempotency-Key, X-Approval-Id and X-Approval-Token. A replay with the same key returns the "
                         "stored outcome. A timeout returns 202 unknown_outcome and must be reconciled, never resubmitted.",
             responses={**MUTATION_ERR, 202: {"description": "Unknown outcome; reconcile"}, 400: {"description": "Missing headers"}})
async def submit(proposal_id: uuid.UUID, principal: CurrentPrincipal, session: DbSession, request: Request,
                 idempotency_key: IdempotencyKeyHeader = None, approval_id: ApprovalIdHeader = None,
                 approval_token: ApprovalTokenHeader = None) -> JSONResponse:
    if not idempotency_key or len(idempotency_key) < 8:
        raise BadRequest("Idempotency-Key header (8+ characters) is required")
    if not approval_id or not approval_token:
        raise BadRequest("X-Approval-Id and X-Approval-Token headers are required")
    try:
        aid = uuid.UUID(approval_id)
    except ValueError as exc:
        raise Unprocessable("X-Approval-Id must be a UUID") from exc
    status, body = await procurement_service.submit(
        session, principal, proposal_id, idempotency_key=idempotency_key, approval_id=aid,
        approval_token=approval_token, correlation_id=correlation_id(request))
    await session.commit()
    return JSONResponse(status_code=status, content=body)


@router.post("/v1/mitigations/{proposal_id}/reconcile", summary="Resolve an unknown outcome against the ERP record",
             responses=MUTATION_ERR)
async def reconcile(proposal_id: uuid.UUID, principal: CurrentPrincipal, session: DbSession, request: Request) -> dict:
    out = await procurement_service.reconcile(session, principal, proposal_id, correlation_id(request))
    await session.commit()
    return out
