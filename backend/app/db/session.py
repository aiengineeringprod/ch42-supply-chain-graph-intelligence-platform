"""Async engine and session factory. Connections are created lazily so unit tests need no database."""
from __future__ import annotations

from collections.abc import AsyncIterator
from functools import lru_cache

from sqlalchemy import event, text
from sqlalchemy.engine import Connection
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.orm import Session as SyncSession
from sqlalchemy.orm import SessionTransaction

from app.core.config import get_settings
from app.core.features import get_features
from app.core.tenancy import current_tenant

RLS_ROLE = "scgip_app"  # created by migration 0002; NOT a superuser and NOT the table owner, so policies apply


def apply_rls_context(connection: Connection) -> None:
    """FEATURE_RLS: inside each transaction, switch to the restricted role and set the tenant for policies.

    SET LOCAL and set_config(..., true) are transaction-scoped, so a pooled connection never carries a tenant
    into the next request. Without a tenant in context (startup, seeding, migrations) nothing changes.
    """
    tenant = current_tenant()
    if tenant is None:
        return
    connection.execute(text("SELECT set_config('app.tenant_id', :tenant, true)"), {"tenant": tenant})
    connection.execute(text(f"SET LOCAL ROLE {RLS_ROLE}"))


@event.listens_for(SyncSession, "after_begin")
def _on_begin(session: SyncSession, transaction: SessionTransaction, connection: Connection) -> None:
    if get_features().rls:
        apply_rls_context(connection)


@lru_cache
def get_engine() -> AsyncEngine:
    return create_async_engine(get_settings().database_url, pool_pre_ping=True, pool_size=5, max_overflow=5)


@lru_cache
def get_sessionmaker() -> async_sessionmaker[AsyncSession]:
    return async_sessionmaker(get_engine(), expire_on_commit=False)


async def get_session() -> AsyncIterator[AsyncSession]:
    async with get_sessionmaker()() as session:
        yield session


async def check_database() -> bool:
    try:
        async with get_sessionmaker()() as session:
            await session.execute(text("SELECT 1"))
        return True
    except Exception:  # noqa: BLE001 - readiness probe must not raise
        return False
