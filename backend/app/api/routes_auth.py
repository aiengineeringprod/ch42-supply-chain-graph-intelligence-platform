"""Authentication. The dev token issuer exists only in AUTH_MODE=dev and is refused when APP_ENV=production."""
from __future__ import annotations

from fastapi import APIRouter, Request
from pydantic import BaseModel, Field
from sqlalchemy import select

from app.api.deps import CurrentPrincipal, DbSession
from app.core.auth import issue_dev_token
from app.core.config import get_settings
from app.core.errors import NotFound
from app.db import models as m

router = APIRouter(prefix="/v1/auth", tags=["auth"])


class DevTokenIn(BaseModel):
    subject: str = Field(min_length=3, max_length=255, examples=["analyst@acme.example"])
    tenant: str = Field(min_length=3, max_length=64, examples=["acme-manufacturing"])
    role: str = Field(examples=["analyst"], description="viewer | analyst | procurement_manager")


class DevTokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
    issuer: str
    note: str


@router.post("/dev-token", response_model=DevTokenOut, summary="Issue a demo token (dev issuer only)",
             responses={401: {"description": "Dev issuer disabled or unknown role"}, 404: {"description": "Unknown tenant"}})
async def dev_token(body: DevTokenIn, session: DbSession) -> DevTokenOut:
    settings = get_settings()
    row = (await session.execute(select(m.Tenant).where(m.Tenant.slug == body.tenant))).scalar_one_or_none()
    if row is None:
        raise NotFound("tenant not found")
    token = issue_dev_token(settings, subject=body.subject, tenant_slug=str(row.id), role=body.role)
    return DevTokenOut(access_token=token, issuer=settings.jwt_issuer,
                       note="DEMO ONLY: synthetic issuer. Refused when APP_ENV=production.")


@router.get("/me", summary="Current principal", responses={401: {"description": "Missing or invalid token"}})
async def me(principal: CurrentPrincipal, request: Request) -> dict:
    return {"subject": principal.subject, "tenant_id": principal.tenant_id, "roles": sorted(principal.roles)}
