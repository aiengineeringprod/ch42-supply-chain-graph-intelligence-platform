"""Procurement tool group. mitigation.submit is the only external mutation and is approval-gated (single use)."""
from __future__ import annotations

import uuid
from typing import Any

from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import BadRequest
from app.core.policy import Principal
from app.domain.schemas import ApprovalRequestIn, MitigationIn
from app.services import procurement_service
from app.tools.registry import REGISTRY, ToolSpec


class ProposeInput(BaseModel):
    action_type: str = Field(pattern="^(reroute_supply|expedite_shipment)$")
    target_node_id: uuid.UUID
    params: dict[str, Any] = Field(default_factory=dict)


class ApprovalRequestToolInput(BaseModel):
    proposal_id: uuid.UUID
    reason: str = Field(min_length=3, max_length=500)


class SubmitInput(BaseModel):
    proposal_id: uuid.UUID
    approval_id: uuid.UUID
    approval_token: str = Field(min_length=20, max_length=200)
    idempotency_key: str = Field(min_length=8, max_length=128)


async def _propose(principal: Principal, session: AsyncSession, args: ProposeInput, cid: str) -> dict:
    p = await procurement_service.create_proposal(session, principal, MitigationIn(**args.model_dump()), cid)
    return {"proposal_id": str(p.id), "status": p.status}


async def _request(principal: Principal, session: AsyncSession, args: ApprovalRequestToolInput, cid: str) -> dict:
    a = await procurement_service.request_approval(session, principal, ApprovalRequestIn(**args.model_dump()), cid)
    return {"approval_id": str(a.id), "status": a.status}


async def _submit(principal: Principal, session: AsyncSession, args: SubmitInput, cid: str) -> dict:
    if not args.idempotency_key:
        raise BadRequest("idempotency_key is required")
    status, body = await procurement_service.submit(
        session, principal, args.proposal_id, idempotency_key=args.idempotency_key,
        approval_id=args.approval_id, approval_token=args.approval_token, correlation_id=cid)
    await session.commit()
    return {"http_equivalent_status": status, **body}


def _register() -> None:
    specs = [
        ToolSpec("mitigation.propose", "Create a mitigation proposal (no external effect).",
                 ProposeInput, "mitigation.create", "local_write", _propose),
        ToolSpec("approval.request", "Request approval for a proposal; approvers decide out of band.",
                 ApprovalRequestToolInput, "approval.request", "local_write", _request),
        ToolSpec("mitigation.submit", "Submit an APPROVED proposal to the ERP. Requires a single-use approval token "
                 "bound to the exact action, an Idempotency-Key, and procurement_manager role.",
                 SubmitInput, "mitigation.submit", "external_mutation", _submit, timeout_seconds=10.0,
                 requires_approval=True, idempotent=True),
    ]
    for s in specs:
        if s.name not in REGISTRY.names():
            REGISTRY.register(s)


_register()
