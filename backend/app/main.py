"""FastAPI application: routers, OpenAPI metadata, problem+json errors, middleware, startup seeding."""
from __future__ import annotations

import os
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from app.api import (
    routes_audit,
    routes_auth,
    routes_entities,
    routes_graph,
    routes_impact,
    routes_ops,
    routes_procurement,
    routes_risk,
    routes_scenarios,
    routes_workflows,
)
from app.core.config import get_settings
from app.core.errors import (
    AppError,
    app_error_handler,
    problem_response,
    unhandled_error_handler,
)
from app.core.features import load_features
from app.core.logging import configure_logging
from app.core.middleware import CorrelationMiddleware, RateLimitMiddleware
from app.core.ratelimit import RedisLimiter
from app.core.telemetry import configure_tracing

DESCRIPTION = """
Supply Chain Graph Intelligence Platform (Chapter 42 companion).

* Graph of suppliers, components, facilities, ports, routes, products, purchase orders and shipments in PostgreSQL
  (adjacency tables, bounded recursive CTEs) with pgvector similarity for entities and documents.
* Agents return versioned, evidence-carrying outputs. LLM output never authorises an action.
* Mutations to purchase orders require a single-use approval token bound to the exact action, plus an Idempotency-Key.

**Authentication:** `POST /v1/auth/dev-token` issues demo tokens (AUTH_MODE=dev only). Send `Authorization: Bearer <token>`.
**Errors:** RFC 9457 `application/problem+json` with `correlation_id`.
"""

TAGS = [
    {"name": "auth", "description": "Demo token issuer and identity."},
    {"name": "graph", "description": "Graph snapshots, diffs and versioned edge corrections."},
    {"name": "entities", "description": "Entity resolution with confidence and human confirmation."},
    {"name": "risk and ingestion", "description": "Risk intake, ingestion pipeline, document search."},
    {"name": "impact", "description": "Downstream impact propagation and dependency paths."},
    {"name": "scenarios", "description": "What-if alternate-supplier scenarios."},
    {"name": "procurement", "description": "Mitigations, approvals and approval-gated ERP submit."},
    {"name": "workflows", "description": "LangGraph primary workflow runs."},
    {"name": "audit", "description": "Append-only audit trail."},
    {"name": "operations", "description": "Health, readiness, metrics, dashboard, tool allowlist."},
]


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    settings.validate_for_runtime()
    configure_logging(settings.log_level)
    configure_tracing("scgip-api")
    if settings.seed_demo and not settings.is_production:
        from app.seed import seed_demo_data
        await seed_demo_data()
    yield


def _rate_limit_store():
    """FEATURE_SHARED_RATE_LIMIT selects the Redis store; otherwise the in-process default is used."""
    if not load_features().shared_rate_limit:
        return None
    import redis.asyncio as redis_asyncio

    return RedisLimiter(redis_asyncio.from_url(os.environ["REDIS_URL"], socket_timeout=1.0))


def create_app() -> FastAPI:
    settings = get_settings()
    features = load_features()  # unknown or malformed FEATURE_* values stop the process here
    # In production the interactive docs and the OpenAPI document are off unless FEATURE_PUBLIC_DOCS is on.
    docs_enabled = (not settings.is_production) or features.public_docs
    app = FastAPI(
        title="Supply Chain Graph Intelligence Platform API",
        version="0.1.0",
        description=DESCRIPTION,
        openapi_tags=TAGS,
        lifespan=lifespan,
        docs_url="/docs" if docs_enabled else None,
        redoc_url=None,
        openapi_url="/openapi.json" if docs_enabled else None,
    )
    app.add_middleware(CorrelationMiddleware)
    app.add_middleware(RateLimitMiddleware, per_minute=settings.rate_limit_per_minute, store=_rate_limit_store())
    app.add_exception_handler(AppError, app_error_handler)
    app.add_exception_handler(Exception, unhandled_error_handler)

    @app.exception_handler(RequestValidationError)
    async def validation_handler(request: Request, exc: RequestValidationError) -> JSONResponse:
        first = exc.errors()[0] if exc.errors() else {"msg": "invalid"}
        return problem_response(request, 422, "Validation failed",
                                f"{'.'.join(str(p) for p in first.get('loc', []))}: {first.get('msg')}",
                                "https://scgip.local/problems/validation")

    for router in (routes_ops, routes_auth, routes_graph, routes_entities, routes_risk, routes_impact,
                   routes_scenarios, routes_procurement, routes_workflows, routes_audit):
        app.include_router(router.router if hasattr(router, "router") else router)
    return app


app = create_app()
