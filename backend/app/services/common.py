"""Shared service helpers: canonical hashing, tenant-scoped lookups, and problem-mapped errors."""
from __future__ import annotations

import hashlib
import json
import uuid
from typing import Any

from opentelemetry import trace

from app.core.errors import BadRequest, NotFound
from app.core.policy import Principal


def canonical_hash(obj: Any) -> str:
    return hashlib.sha256(json.dumps(obj, sort_keys=True, separators=(",", ":"), default=str).encode()).hexdigest()


def current_trace_id() -> str:
    ctx = trace.get_current_span().get_span_context()
    return format(ctx.trace_id, "032x") if ctx and ctx.is_valid else ""


def require(obj, label: str):
    if obj is None:
        raise NotFound(f"{label} not found")
    return obj


def parse_uuid(value: str, label: str) -> uuid.UUID:
    try:
        return uuid.UUID(str(value))
    except ValueError as exc:
        raise BadRequest(f"{label} is not a valid UUID") from exc


def tenant_uuid(principal: Principal) -> str:
    return principal.tenant_id
