"""Approval-gated mitigation proposals. No ERP change happens without a single-use, bound approval token.

Flow: propose -> request approval (analyst) -> decide (procurement_manager, not the requester) ->
submit with Idempotency-Key + approval id + token (procurement_manager). Timeouts become unknown_outcome;
the only resolution is reconcile against the ERP record, never a blind retry.
"""
from __future__ import annotations

import asyncio
import hmac
import secrets
import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.errors import Conflict, Forbidden, NotFound, Unprocessable
from app.core.policy import Principal, get_policy
from app.core.telemetry import APPROVALS, UNKNOWN_OUTCOMES
from app.db import models as m
from app.db.repositories import GraphRepo, ProcurementRepo
from app.domain.schemas import ApprovalDecisionIn, ApprovalRequestIn, MitigationIn
from app.domain.states import MitigationStatus, ensure_mitigation_transition
from app.services.audit import record
from app.services.common import canonical_hash, require
from app.services.erp_adapter import ErpSandboxAdapter, PermanentAdapterError


def _now() -> datetime:
    return datetime.now(UTC)


def _as_aware(dt: datetime) -> datetime:
    return dt if dt.tzinfo else dt.replace(tzinfo=UTC)


def action_hash(tenant_id, proposal: m.MitigationProposal, requester: str) -> str:
    return canonical_hash({"tenant": str(tenant_id), "proposal": str(proposal.id), "action": proposal.action_type,
                           "target": str(proposal.target_node_id), "params": proposal.params, "requester": requester})


async def _transition(repo: ProcurementRepo, proposal: m.MitigationProposal, target: MitigationStatus,
                      external_ref: str | None = None) -> None:
    ensure_mitigation_transition(MitigationStatus(proposal.status), target)
    await repo.set_status(proposal, target.value, external_ref)


async def create_proposal(session: AsyncSession, principal: Principal, payload: MitigationIn, correlation_id: str,
                          workflow_run_id: uuid.UUID | None = None) -> m.MitigationProposal:
    tenant = uuid.UUID(principal.tenant_id)
    gr = GraphRepo(session, tenant)
    target = require(await gr.get_node(payload.target_node_id), "target node")
    if payload.action_type == "reroute_supply":
        if target.kind != "component":
            raise Unprocessable("reroute_supply targets a component")
        for field in ("from_supplier", "to_supplier", "units"):
            if field not in payload.params:
                raise Unprocessable(f"reroute_supply requires params.{field}")
        to_sup = await gr.node_by_key("supplier", str(payload.params["to_supplier"]))
        if to_sup is None:
            raise NotFound("to_supplier not found in this tenant")
    proposal = await ProcurementRepo(session, tenant).add_proposal(
        action_type=payload.action_type, target_node_id=target.id, params=payload.params, status="proposed",
        impact_assessment_id=payload.impact_assessment_id, scenario_id=payload.scenario_id,
        workflow_run_id=workflow_run_id, requested_by=principal.subject)
    await record(session, principal, tenant_id=tenant, action="mitigation.create", resource_type="mitigation",
                 resource_id=proposal.id, decision="allow", outcome="proposed", correlation_id=correlation_id,
                 details={"action_type": payload.action_type, "target": target.external_key})
    return proposal


async def get_proposal(session: AsyncSession, principal: Principal, pid: uuid.UUID) -> m.MitigationProposal:
    return require(await ProcurementRepo(session, uuid.UUID(principal.tenant_id)).get_proposal(pid), "mitigation")


async def request_approval(session: AsyncSession, principal: Principal, payload: ApprovalRequestIn,
                           correlation_id: str) -> m.Approval:
    tenant = uuid.UUID(principal.tenant_id)
    repo = ProcurementRepo(session, tenant)
    proposal = require(await repo.get_proposal(payload.proposal_id), "mitigation")
    if proposal.status != MitigationStatus.PROPOSED.value:
        raise Conflict(f"proposal is {proposal.status}; only proposed items can be approved")
    pending = [a for a in await repo.list_approvals() if a.proposal_id == proposal.id and a.status == "pending"]
    if pending:
        raise Conflict("an approval request is already pending for this proposal")
    expires = _now() + timedelta(minutes=get_settings().approval_ttl_minutes)
    approval = await repo.add_approval(
        proposal_id=proposal.id, action_hash=action_hash(tenant, proposal, principal.subject),
        requester=principal.subject, status="pending", reason=payload.reason, expires_at=expires)
    await record(session, principal, tenant_id=tenant, action="approval.request", resource_type="approval",
                 resource_id=approval.id, decision="allow", outcome="pending", approval_id=approval.id,
                 correlation_id=correlation_id, details={"proposal_id": str(proposal.id)})
    return approval


async def decide_approval(session: AsyncSession, principal: Principal, approval_id: uuid.UUID,
                          payload: ApprovalDecisionIn, correlation_id: str) -> tuple[m.Approval, str | None]:
    tenant = uuid.UUID(principal.tenant_id)
    repo = ProcurementRepo(session, tenant)
    role_check = get_policy().decide(principal, "approval.decide")
    if not role_check.allowed:
        raise Forbidden(role_check.reason)
    approval = require(await repo.get_approval(approval_id), "approval")
    decision = get_policy().decide(principal, "approval.decide", same_actor_as=approval.requester)
    if not decision.allowed:
        await record(session, principal, tenant_id=tenant, action="approval.decide", resource_type="approval",
                     resource_id=approval.id, decision="deny", outcome="denied", approval_id=approval.id,
                     correlation_id=correlation_id, details={"reason": decision.reason})
        raise Forbidden(decision.reason)
    if approval.status != "pending":
        raise Conflict(f"approval is {approval.status}")
    proposal = require(await repo.get_proposal(approval.proposal_id), "mitigation")
    if _as_aware(approval.expires_at) <= _now():
        approval.status = "expired"
        await session.flush()
        raise Conflict("approval request expired")
    token: str | None = None
    approval.decided_at, approval.approver = _now(), principal.subject
    if payload.decision == "approve":
        token = secrets.token_urlsafe(32)
        approval.status = "approved"
        approval.token_hash = canonical_hash({"token": token})
        await _transition(repo, proposal, MitigationStatus.APPROVED)
    else:
        approval.status = "rejected"
        await _transition(repo, proposal, MitigationStatus.REJECTED)
    APPROVALS.labels(decision=payload.decision).inc()
    await record(session, principal, tenant_id=tenant, action="approval.decide", resource_type="approval",
                 resource_id=approval.id, decision="allow", outcome=approval.status, approval_id=approval.id,
                 correlation_id=correlation_id, details={"reason": payload.reason})
    await session.flush()
    return approval, token


async def submit(session: AsyncSession, principal: Principal, proposal_id: uuid.UUID, *, idempotency_key: str,
                 approval_id: uuid.UUID, approval_token: str, correlation_id: str,
                 adapter: ErpSandboxAdapter | None = None) -> tuple[int, dict]:
    tenant = uuid.UUID(principal.tenant_id)
    decision = get_policy().decide(principal, "mitigation.submit")
    if not decision.allowed:
        raise Forbidden(decision.reason)
    repo = ProcurementRepo(session, tenant)
    scope = f"mitigation.submit:{proposal_id}"
    request_hash = canonical_hash({"proposal": str(proposal_id), "approval": str(approval_id),
                                   "token": canonical_hash({"token": approval_token})})
    prior = await repo.idempotency_get(scope, idempotency_key)
    if prior is not None:
        if prior.request_hash != request_hash:
            raise Conflict("Idempotency-Key was already used for a different request")
        if prior.response is None:
            raise Conflict("a request with this Idempotency-Key is in progress or has an unknown outcome; reconcile")
        return prior.status_code or 200, {**prior.response, "idempotent_replay": True}
    proposal = require(await repo.get_proposal(proposal_id), "mitigation")
    approval = require(await repo.get_approval(approval_id), "approval")
    if approval.proposal_id != proposal.id:
        raise Forbidden("approval does not authorise this proposal")
    if not hmac.compare_digest(approval.token_hash or "", canonical_hash({"token": approval_token})):
        await record(session, principal, tenant_id=tenant, action="mitigation.submit", resource_type="mitigation",
                     resource_id=proposal.id, decision="deny", outcome="invalid_approval_token",
                     approval_id=approval.id, correlation_id=correlation_id)
        raise Forbidden("approval token is invalid")
    if proposal.status != MitigationStatus.APPROVED.value:
        raise Conflict(f"proposal is {proposal.status}; only approved proposals can be submitted")
    if approval.action_hash != action_hash(tenant, proposal, approval.requester):
        raise Conflict("proposal changed after approval; request a new approval")
    if _as_aware(approval.expires_at) <= _now():
        raise Conflict("approval expired")
    record_row = await repo.add_idempotency_key(scope, idempotency_key, request_hash)
    if not await repo.consume_approval(approval.id):
        raise Conflict("approval has already been used (single-use)")
    await _transition(repo, proposal, MitigationStatus.EXECUTING)
    settings = get_settings()
    adapter = adapter or ErpSandboxAdapter(session, tenant, write_mode=settings.erp_write_mode,
                                           fault_mode=settings.erp_fault_mode)
    payload = {"proposal_id": str(proposal.id), "action_type": proposal.action_type,
               "params": proposal.params, "approval_id": str(approval.id)}
    status_code, response = 200, {}
    try:
        ref = await asyncio.wait_for(adapter.submit(idempotency_key, payload), timeout=settings.erp_timeout_seconds)
        await _transition(repo, proposal, MitigationStatus.SUCCEEDED, ref)
        response = {"proposal_id": str(proposal.id), "status": "succeeded", "external_ref": ref}
    except TimeoutError:
        await _transition(repo, proposal, MitigationStatus.UNKNOWN_OUTCOME)
        UNKNOWN_OUTCOMES.labels(action=proposal.action_type).inc()
        status_code = 202
        response = {"proposal_id": str(proposal.id), "status": "unknown_outcome",
                    "detail": "The ERP did not confirm in time. Do not resubmit; call reconcile."}
    except PermanentAdapterError as exc:
        await _transition(repo, proposal, MitigationStatus.FAILED)
        status_code = 422
        response = {"proposal_id": str(proposal.id), "status": "failed", "detail": str(exc)}
    record_row.status_code, record_row.response = status_code, response
    await record(session, principal, tenant_id=tenant, action="mitigation.submit", resource_type="mitigation",
                 resource_id=proposal.id, decision="allow", outcome=response["status"], approval_id=approval.id,
                 correlation_id=correlation_id, details={"external_ref": response.get("external_ref")})
    await session.flush()
    return status_code, response


async def reconcile(session: AsyncSession, principal: Principal, proposal_id: uuid.UUID, correlation_id: str) -> dict:
    tenant = uuid.UUID(principal.tenant_id)
    decision = get_policy().decide(principal, "mitigation.reconcile")
    if not decision.allowed:
        raise Forbidden(decision.reason)
    repo = ProcurementRepo(session, tenant)
    proposal = require(await repo.get_proposal(proposal_id), "mitigation")
    if proposal.status != MitigationStatus.UNKNOWN_OUTCOME.value:
        raise Conflict("only unknown_outcome proposals can be reconciled")
    rec = await repo.idempotency_for_scope(f"mitigation.submit:{proposal_id}")
    adapter = ErpSandboxAdapter(session, tenant)
    erp = await adapter.lookup(rec.key) if rec else None
    if erp is not None:
        await _transition(repo, proposal, MitigationStatus.SUCCEEDED, erp.external_ref)
        outcome = "succeeded"
    else:
        await _transition(repo, proposal, MitigationStatus.FAILED)
        outcome = "failed"
    await record(session, principal, tenant_id=tenant, action="mitigation.reconcile", resource_type="mitigation",
                 resource_id=proposal.id, decision="allow", outcome=outcome, correlation_id=correlation_id,
                 details={"external_ref": erp.external_ref if erp else None})
    await session.flush()
    return {"proposal_id": str(proposal.id), "status": outcome, "external_ref": erp.external_ref if erp else None}
