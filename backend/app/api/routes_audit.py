"""Audit trail (append-only). Analysts and procurement managers only."""
from __future__ import annotations

import uuid

from fastapi import APIRouter

from app.api.deps import CurrentPrincipal, DbSession, PagingDep
from app.core.errors import Forbidden
from app.core.policy import get_policy
from app.db.repositories import AuditRepo
from app.services.common import tenant_uuid

router = APIRouter(prefix="/v1/audit-events", tags=["audit"])


@router.get("", summary="List audit events (paginated, newest first)", responses={403: {"description": "Policy denied"}})
async def list_audit(principal: CurrentPrincipal, session: DbSession, page: PagingDep, resource_type: str | None = None) -> dict:
    if not get_policy().decide(principal, "audit.read").allowed:
        raise Forbidden("audit.read denied")
    rows, total = await AuditRepo(session, uuid.UUID(tenant_uuid(principal))).list(page.limit, page.offset, resource_type)
    items = [{"id": str(r.id), "actor": r.actor, "action": r.action, "resource_type": r.resource_type,
              "resource_id": r.resource_id, "decision": r.decision, "outcome": r.outcome,
              "approval_id": str(r.approval_id) if r.approval_id else None, "trace_id": r.trace_id,
              "correlation_id": r.correlation_id, "details": r.details, "created_at": r.created_at.isoformat()} for r in rows]
    return {"items": items, "limit": page.limit, "offset": page.offset, "total": total}
