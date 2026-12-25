"""Shared FastAPI dependencies: database session, authenticated principal, correlation id, pagination."""
from __future__ import annotations

from typing import Annotated

from fastapi import Depends, Header, Query, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.auth import current_principal
from app.core.policy import Principal
from app.db.session import get_session

DbSession = Annotated[AsyncSession, Depends(get_session)]
CurrentPrincipal = Annotated[Principal, Depends(current_principal)]


def correlation_id(request: Request) -> str:
    return getattr(request.state, "correlation_id", "")


class Paging:
    def __init__(self, limit: int = Query(default=20, ge=1, le=100), offset: int = Query(default=0, ge=0, le=100000)):
        self.limit = limit
        self.offset = offset


PagingDep = Annotated[Paging, Depends()]
IdempotencyKeyHeader = Annotated[str | None, Header(alias="Idempotency-Key", description="Required on mutating submit calls.")]
ApprovalIdHeader = Annotated[str | None, Header(alias="X-Approval-Id", description="Approval record id bound to this proposal.")]
ApprovalTokenHeader = Annotated[str | None, Header(alias="X-Approval-Token", description="Single-use token returned once at approval.")]
