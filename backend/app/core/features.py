"""Feature flags: every disabled or simulated capability is an explicit FEATURE_<NAME> environment variable.

Defaults are OFF. Accepted true values: 1, true, yes, on. Accepted false values: 0, false, no, off, or empty/unset.
Anything else is malformed. Unknown FEATURE_* names are rejected. Both fail startup (see load_features).
"""
from __future__ import annotations

import os
from collections.abc import Mapping
from dataclasses import dataclass
from urllib.parse import parse_qs, urlsplit

FLAG_PREFIX = "FEATURE_"
FLAG_NAMES: tuple[str, ...] = (
    "OIDC_JWKS",
    "AZURE_OPENAI_EMBEDDINGS",
    "AZURE_OPENAI_CHAT",
    "OTEL_EXPORTER",
    "RLS",
    "SHARED_RATE_LIMIT",
    "REQUIRE_DB_TLS",
    "PUBLIC_DOCS",
    "PUBLIC_METRICS",
)
_TRUE = {"1", "true", "yes", "on"}
_FALSE = {"", "0", "false", "no", "off"}
TLS_MODES = {"require", "verify-ca", "verify-full"}


class FeatureConfigError(RuntimeError):
    """Raised at startup for unknown, malformed or unconfigured feature flags."""


@dataclass(frozen=True)
class Features:
    oidc_jwks: bool = False
    azure_openai_embeddings: bool = False
    azure_openai_chat: bool = False
    otel_exporter: bool = False
    rls: bool = False
    shared_rate_limit: bool = False
    require_db_tls: bool = False
    public_docs: bool = False
    public_metrics: bool = False

    def enabled(self) -> list[str]:
        return sorted(name for name in FLAG_NAMES if getattr(self, name.lower()))


def parse_bool(name: str, raw: str | None) -> bool:
    if raw is None:
        return False
    value = raw.strip().lower()
    if value in _TRUE:
        return True
    if value in _FALSE:
        return False
    raise FeatureConfigError(f"{name} has malformed value {raw!r}; use on/off (1/0, true/false)")


def load_features(env: Mapping[str, str] | None = None) -> Features:
    env = os.environ if env is None else env
    unknown = sorted(k for k in env if k.startswith(FLAG_PREFIX) and k[len(FLAG_PREFIX):] not in FLAG_NAMES)
    if unknown:
        raise FeatureConfigError(f"unknown feature flag(s): {', '.join(unknown)}")
    values = {name.lower(): parse_bool(FLAG_PREFIX + name, env.get(FLAG_PREFIX + name)) for name in FLAG_NAMES}
    return Features(**values)


def get_features() -> Features:
    """Read the flags from the current environment. Cheap; called per request where a flag is checked."""
    return load_features()


# Flag -> environment variables that must be set when the flag is ON (external account or endpoint required).
REQUIRED_WHEN_ON: dict[str, tuple[str, ...]] = {
    "azure_openai_embeddings": ("AZURE_OPENAI_ENDPOINT", "AZURE_OPENAI_API_KEY"),
    "azure_openai_chat": ("AZURE_OPENAI_ENDPOINT", "AZURE_OPENAI_API_KEY", "AZURE_OPENAI_CHAT_DEPLOYMENT"),
    "otel_exporter": ("OTEL_EXPORTER_OTLP_ENDPOINT",),
    "shared_rate_limit": ("REDIS_URL",),
}


def database_url_has_tls(url: str) -> bool:
    query = parse_qs(urlsplit(url).query)
    for key in ("sslmode", "ssl"):
        for value in query.get(key, []):
            if value.lower() in TLS_MODES:
                return True
    return False


def validate_startup(features: Features, *, auth_mode: str, database_url: str,
                     env: Mapping[str, str] | None = None) -> None:
    """Fail closed when a flag is ON without the configuration it needs. Collects every problem at once."""
    env = os.environ if env is None else env
    problems: list[str] = []
    for flag, variables in REQUIRED_WHEN_ON.items():
        if getattr(features, flag):
            missing = [v for v in variables if not env.get(v, "").strip()]
            if missing:
                problems.append(f"FEATURE_{flag.upper()} is on but {', '.join(missing)} is not set")
    if features.require_db_tls and not database_url_has_tls(database_url):
        problems.append("FEATURE_REQUIRE_DB_TLS is on but DATABASE_URL has no sslmode=require|verify-ca|verify-full")
    if features.oidc_jwks and auth_mode != "oidc":
        problems.append("FEATURE_OIDC_JWKS is on but AUTH_MODE is not oidc (the flag only hardens the OIDC path)")
    if problems:
        raise FeatureConfigError("; ".join(problems))
