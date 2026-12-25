"""Shared MCP plumbing. Each MCP call runs through app.tools.registry, so allowlist, schema, policy and audit apply.

Identity: the server acts as a service identity whose dev/OIDC access token is read from MCP_ACCESS_TOKEN.
Tokens are never accepted as tool arguments, so a prompt cannot change who is acting.
"""
from __future__ import annotations

import os
from typing import Any

from app.core.auth import decode_token, issue_dev_token, principal_from_claims
from app.core.config import get_settings
from app.core.errors import AppError, Unauthorized
from app.core.policy import Principal
from app.db.session import get_sessionmaker
from app.tools.registry import get_registry

SEEDED_ACME_TENANT = "11111111-1111-4111-8111-111111111111"


def service_principal() -> Principal:
    """Explicit MCP_ACCESS_TOKEN wins. In AUTH_MODE=dev the server mints a labelled demo service token for the
    seeded tenant with procurement_manager role; production must supply MCP_ACCESS_TOKEN from its IdP."""
    token = os.getenv("MCP_ACCESS_TOKEN", "")
    settings = get_settings()
    if not token:
        if settings.auth_mode != "dev" or settings.is_production:
            raise Unauthorized("MCP_ACCESS_TOKEN is not configured")
        token = issue_dev_token(settings, subject="mcp-service@scgip.local",
                                tenant_slug=os.getenv("MCP_TENANT_ID", SEEDED_ACME_TENANT), role="procurement_manager")
    return principal_from_claims(decode_token(settings, token))


async def call_tool(name: str, args: dict[str, Any]) -> dict[str, Any]:
    """Run a registry tool in its own transaction. Errors are returned as structured results, not stack traces."""
    principal = service_principal()
    maker = get_sessionmaker()
    async with maker() as session:
        try:
            result = await get_registry().invoke(name, args, principal, session, correlation_id=f"mcp:{name}")
            await session.commit()
            return {"ok": True, "tool": name, "result": result}
        except AppError as exc:
            await session.rollback()
            return {"ok": False, "tool": name, "error": {"title": exc.title, "detail": exc.detail, "status": exc.status_code}}
