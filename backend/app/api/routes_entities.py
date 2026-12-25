"""Entity resolution with confidence, and human confirmation of matches."""
from __future__ import annotations

import uuid

from fastapi import APIRouter, Request

from app.api.deps import CurrentPrincipal, DbSession, correlation_id
from app.core.errors import Forbidden
from app.core.policy import get_policy
from app.domain.schemas import EntityCorrectionIn, EntityResolveIn, EntityResolveOut
from app.services import graph_service, risk_service
from app.services.common import tenant_uuid

router = APIRouter(prefix="/v1/entities", tags=["entities"])


@router.post("/resolve", response_model=EntityResolveOut, summary="Resolve free text to graph entities",
             responses={401: {"description": "Unauthenticated"}, 422: {"description": "Validation failed"}})
async def resolve(body: EntityResolveIn, principal: CurrentPrincipal, session: DbSession) -> EntityResolveOut:
    if not get_policy().decide(principal, "entity.resolve").allowed:
        raise Forbidden("entity resolution denied")
    res = await risk_service.link_candidates(session, uuid.UUID(tenant_uuid(principal)), body.text, limit=body.limit)
    out = EntityResolveOut(query=body.text, threshold=res.threshold, candidates=[
        {"node_id": uuid.UUID(c.node_id), "key": c.key, "kind": c.kind, "name": c.name, "confidence": c.confidence,
         "match_status": "suggested", "evidence_ref": ref}
        for c, ref in zip(res.candidates, res.evidence_refs)])
    return out


@router.post("/confirmations", summary="Confirm an entity match (analyst correction, audited)",
             responses={404: {"description": "Node not found in this tenant"}})
async def confirm(body: EntityCorrectionIn, principal: CurrentPrincipal, session: DbSession, request: Request) -> dict:
    if not get_policy().decide(principal, "entity.correct").allowed:
        raise Forbidden("entity correction denied")
    out = await graph_service.confirm_entity(session, principal, body.node_id, body.reason, correlation_id(request))
    await session.commit()
    return out


