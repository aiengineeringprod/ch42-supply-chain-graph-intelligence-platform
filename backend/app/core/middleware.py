"""Correlation ids, per-subject rate limiting, request metrics."""
from __future__ import annotations

import time
import uuid

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import Response

from app.core.errors import problem_response
from app.core.ratelimit import InProcessLimiter, RateLimitStore
from app.core.telemetry import HTTP_LATENCY, HTTP_REQUESTS, tracer


class CorrelationMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        incoming = request.headers.get("x-correlation-id", "")
        correlation_id = incoming if 0 < len(incoming) <= 128 else str(uuid.uuid4())
        request.state.correlation_id = correlation_id
        started = time.perf_counter()
        with tracer().start_as_current_span(f"{request.method} {request.url.path}") as sp:
            sp.set_attribute("correlation_id", correlation_id)
            response: Response = await call_next(request)
        route = request.scope.get("route")
        route_path = getattr(route, "path", request.url.path)
        HTTP_REQUESTS.labels(request.method, route_path, str(response.status_code)).inc()
        HTTP_LATENCY.labels(route_path).observe(time.perf_counter() - started)
        response.headers["X-Correlation-ID"] = correlation_id
        return response


class RateLimitMiddleware(BaseHTTPMiddleware):
    """Limits by bearer token or client address. The store is in-process by default; pass a RedisLimiter to share it."""

    def __init__(self, app, per_minute: int = 600, store: RateLimitStore | None = None):
        super().__init__(app)
        self.per_minute = per_minute
        self.store: RateLimitStore = store or InProcessLimiter()

    async def dispatch(self, request: Request, call_next):
        auth = request.headers.get("authorization", "")
        key = auth if auth else (request.client.host if request.client else "anon")
        if not await self.store.allow(key, self.per_minute):
            return problem_response(
                request, 429, "Too many requests", "Rate limit exceeded; retry later.",
                "https://scgip.local/problems/rate-limited",
            )
        return await call_next(request)
