"""What-if scenarios for alternate suppliers under capacity, lead-time and inventory constraints."""
from __future__ import annotations

import uuid

from fastapi import APIRouter, Request

from app.api.deps import CurrentPrincipal, DbSession, correlation_id
from app.core.errors import Forbidden
from app.core.policy import get_policy
from app.domain.schemas import ScenarioIn
from app.services import analysis_service

router = APIRouter(prefix="/v1/scenarios", tags=["scenarios"])


@router.post("", status_code=201, summary="Run a what-if supplier scenario",
             responses={403: {"description": "Policy denied"}, 404: {"description": "Not found"}, 422: {"description": "Invalid input"}})
async def create_scenario(body: ScenarioIn, principal: CurrentPrincipal, session: DbSession, request: Request) -> dict:
    if not get_policy().decide(principal, "scenario.run").allowed:
        raise Forbidden("scenario.run denied")
    scen, result = await analysis_service.run_scenario(session, principal, body, correlation_id(request))
    await session.commit()
    return {"id": str(scen.id), "feasible": scen.feasible, "result": result.model_dump(mode="json")}


@router.get("/{scenario_id}", summary="Get a stored scenario", responses={404: {"description": "Not found"}})
async def get_scenario(scenario_id: uuid.UUID, principal: CurrentPrincipal, session: DbSession) -> dict:
    s = await analysis_service.get_scenario(session, principal, scenario_id)
    return {"id": str(s.id), "feasible": s.feasible, "constraints": s.constraints, "result": s.result}
