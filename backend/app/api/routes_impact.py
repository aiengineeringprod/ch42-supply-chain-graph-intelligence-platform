"""Impact assessments and product dependency paths (bounded traversal)."""
from __future__ import annotations

import uuid

from fastapi import APIRouter, Request

from app.api.deps import CurrentPrincipal, DbSession, correlation_id
from app.core.errors import Forbidden
from app.core.policy import get_policy
from app.domain.schemas import ImpactIn
from app.services import analysis_service

router = APIRouter(tags=["impact"])


@router.post("/v1/impact-assessments", status_code=201, summary="Propagate disruption downstream (bounded CTE)",
             responses={404: {"description": "Origin not found"}, 422: {"description": "No linked entity / bad input"}})
async def create_impact(body: ImpactIn, principal: CurrentPrincipal, session: DbSession, request: Request) -> dict:
    if not get_policy().decide(principal, "impact.run").allowed:
        raise Forbidden("impact.run denied")
    assessment, result = await analysis_service.run_impact(session, principal, body, correlation_id(request))
    await session.commit()
    return {"id": str(assessment.id), "result": result.model_dump(mode="json")}


@router.get("/v1/impact-assessments/{impact_id}", summary="Get a stored impact assessment",
            responses={404: {"description": "Not found in this tenant"}})
async def get_impact(impact_id: uuid.UUID, principal: CurrentPrincipal, session: DbSession) -> dict:
    a = await analysis_service.get_impact(session, principal, impact_id)
    return {"id": str(a.id), "confidence": a.confidence, "result": a.result, "created_at": a.created_at.isoformat()}


@router.get("/v1/products/{product_key}/dependency-paths", summary="Upstream dependency paths for a product",
            responses={404: {"description": "Product not found"}})
async def dependency_paths(product_key: str, principal: CurrentPrincipal, session: DbSession, max_depth: int = 5) -> dict:
    return await analysis_service.dependency_paths(session, principal, product_key, max(1, min(6, max_depth)))
