"""Per-request tenant context. Set by authentication; read by the PostgreSQL row-level-security hook (FEATURE_RLS)."""
from __future__ import annotations

from contextvars import ContextVar

_tenant: ContextVar[str | None] = ContextVar("scgip_tenant", default=None)


def set_tenant(tenant_id: str | None):
    return _tenant.set(tenant_id)


def reset_tenant(token) -> None:
    _tenant.reset(token)


def current_tenant() -> str | None:
    return _tenant.get()
