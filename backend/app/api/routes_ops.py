"""Health, readiness, metrics, dashboard summary and the tool allowlist."""
from __future__ import annotations

import uuid

from fastapi import APIRouter, Response
from fastapi.responses import JSONResponse
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest
from sqlalchemy import func, select

from app.api.deps import CurrentPrincipal, DbSession
from app.core.config import get_settings
from app.core.errors import NotFound
from app.core.features import get_features
from app.db import models as m
from app.db.session import check_database
from app.tools.registry import get_registry

router = APIRouter(tags=["operations"])


@router.get("/healthz", summary="Liveness probe")
async def healthz() -> dict:
    return {"status": "ok"}


@router.get("/readyz", summary="Readiness probe (checks PostgreSQL)", responses={503: {"description": "Database unavailable"}})
async def readyz() -> JSONResponse:
    ok = await check_database()
    return JSONResponse(status_code=200 if ok else 503, content={"status": "ready" if ok else "degraded", "database": ok})


@router.get("/metrics", summary="Prometheus metrics", include_in_schema=True)
async def metrics() -> Response:
    # Production: metrics are hidden (404) unless FEATURE_PUBLIC_METRICS is on. Scrape them from inside the network.
    if get_settings().is_production and not get_features().public_metrics:
        raise NotFound("not found")
    return Response(content=generate_latest(), media_type=CONTENT_TYPE_LATEST)


@router.get("/v1/dashboard/summary", summary="Tenant dashboard counters")
async def summary(principal: CurrentPrincipal, session: DbSession) -> dict:
    tenant = uuid.UUID(principal.tenant_id)

    async def count(model, *where):
        return int(await session.scalar(select(func.count()).select_from(model).where(model.tenant_id == tenant, *where)) or 0)

    status_rows = (await session.execute(select(m.MitigationProposal.status, func.count()).where(
        m.MitigationProposal.tenant_id == tenant).group_by(m.MitigationProposal.status))).all()
    sev = (await session.execute(select(m.RiskEvent.severity, func.count()).where(
        m.RiskEvent.tenant_id == tenant).group_by(m.RiskEvent.severity))).all()
    return {
        "nodes": await count(m.GraphNode), "edges_latest_snapshot": int(await session.scalar(select(func.coalesce(func.max(m.GraphSnapshot.edge_count), 0)).where(m.GraphSnapshot.tenant_id == tenant)) or 0),
        "risk_events": await count(m.RiskEvent), "impact_assessments": await count(m.ImpactAssessment),
        "scenarios": await count(m.Scenario), "documents_chunks": await count(m.Document),
        "workflow_runs": await count(m.WorkflowRun), "audit_events": await count(m.AuditEvent),
        "mitigations_by_status": {s: c for s, c in status_rows},
        "risk_by_severity": {str(s): c for s, c in sev},
    }


@router.get("/v1/tools", summary="Tool allowlist with schemas, side effects and approval requirements")
async def tools(principal: CurrentPrincipal) -> list[dict]:
    return [{"name": s.name, "description": s.description, "policy_action": s.policy_action,
             "side_effect": s.side_effect, "requires_approval": s.requires_approval, "idempotent": s.idempotent,
             "timeout_seconds": s.timeout_seconds, "input_schema": s.input_model.model_json_schema()}
            for s in get_registry().specs()]
