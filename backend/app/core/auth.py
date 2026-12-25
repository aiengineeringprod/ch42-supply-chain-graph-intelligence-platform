"""OIDC/JWT validation (PyJWT). Demo mode issues tokens from a clearly labelled dev issuer."""
from __future__ import annotations

from datetime import UTC, datetime, timedelta
from functools import lru_cache

import jwt
from fastapi import Header

from app.core.config import Settings, get_settings
from app.core.errors import Unauthorized
from app.core.features import get_features
from app.core.policy import ROLES, Principal
from app.core.tenancy import set_tenant

DEV_ISSUER = "https://dev-issuer.local"  # labelled demo issuer; refused in production


def issue_dev_token(settings: Settings, *, subject: str, tenant_slug: str, role: str, ttl_minutes: int = 120) -> str:
    if settings.is_production or settings.auth_mode != "dev":
        raise Unauthorized("dev token issuer is disabled in this environment")
    if role not in ROLES:
        raise Unauthorized(f"unknown role '{role}'")
    now = datetime.now(UTC)
    claims = {
        "iss": settings.jwt_issuer,
        "aud": settings.jwt_audience,
        "sub": subject,
        "tenant": tenant_slug,
        "roles": [role],
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(minutes=ttl_minutes)).timestamp()),
    }
    return jwt.encode(claims, settings.jwt_secret, algorithm="HS256")


@lru_cache
def _jwks_client(url: str) -> jwt.PyJWKClient:
    return jwt.PyJWKClient(url)


def _strict_jwks_checks(token: str) -> None:
    """FEATURE_OIDC_JWKS: the token must name its signing key (kid) and use an asymmetric algorithm."""
    header = jwt.get_unverified_header(token)
    if not header.get("kid"):
        raise Unauthorized("invalid token: kid header is required")
    if header.get("alg") not in {"RS256", "ES256"}:
        raise Unauthorized("invalid token: asymmetric algorithm required")


def decode_token(settings: Settings, token: str) -> dict:
    strict = get_features().oidc_jwks
    try:
        if settings.auth_mode == "oidc":
            if strict:
                _strict_jwks_checks(token)
            key = _jwks_client(settings.oidc_jwks_url).get_signing_key_from_jwt(token).key
            algorithms = ["RS256", "ES256"]
        else:
            key = settings.jwt_secret
            algorithms = ["HS256"]
        required = ["exp", "iss", "aud", "sub"] + (["iat"] if strict else [])
        return jwt.decode(
            token, key, algorithms=algorithms, audience=settings.jwt_audience,
            issuer=settings.jwt_issuer, options={"require": required},
        )
    except Unauthorized:
        raise
    except jwt.PyJWTError as exc:
        raise Unauthorized(f"invalid token: {type(exc).__name__}") from exc


def principal_from_claims(claims: dict) -> Principal:
    tenant = claims.get("tenant")
    roles = frozenset(r for r in claims.get("roles", []) if r in ROLES)
    if not tenant or not roles:
        raise Unauthorized("token lacks tenant or recognised role claims")
    return Principal(subject=str(claims["sub"]), tenant_id=str(tenant), roles=roles)


async def current_principal(authorization: str | None = Header(default=None)) -> Principal:
    if not authorization or not authorization.lower().startswith("bearer "):
        raise Unauthorized("missing bearer token")
    token = authorization.split(" ", 1)[1].strip()
    claims = decode_token(get_settings(), token)
    principal = principal_from_claims(claims)
    set_tenant(principal.tenant_id)  # read by the RLS hook for the rest of this request
    return principal
