"""Audit writer. Every decision and state change is appended with actor, action, resource, decision and outcome."""
from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.logging import get_logger, redact
from app.core.policy import Principal
from app.db.repositories import AuditRepo
from app.services.common import current_trace_id

log = get_logger("scgip.audit")


async def record(session: AsyncSession, principal: Principal, *, tenant_id, action: str, resource_type: str,
                 resource_id: str, decision: str, outcome: str, approval_id=None, correlation_id: str = "",
                 details: dict | None = None) -> None:
    trace_id = current_trace_id()
    payload = redact(details or {})
    await AuditRepo(session, tenant_id).append(
        actor=principal.subject, action=action, resource_type=resource_type, resource_id=str(resource_id),
        decision=decision, outcome=outcome, approval_id=approval_id, trace_id=trace_id,
        correlation_id=correlation_id, details=payload,
    )
    log.info("audit", extra={"extra_fields": {"action": action, "decision": decision, "outcome": outcome,
                                               "resource_type": resource_type, "resource_id": str(resource_id)},
                             "trace_id": trace_id, "correlation_id": correlation_id})
