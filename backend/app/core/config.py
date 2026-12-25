"""Environment-driven configuration. No secrets are hard-coded; defaults are dev-only."""
from __future__ import annotations

import os
from dataclasses import dataclass, field


class ConfigError(RuntimeError):
    """Raised when configuration is unsafe for the selected environment."""


def _bool(name: str, default: bool) -> bool:
    raw = os.getenv(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


@dataclass(frozen=True)
class Settings:
    app_env: str = field(default_factory=lambda: os.getenv("APP_ENV", "development"))
    database_url: str = field(
        default_factory=lambda: os.getenv(
            "DATABASE_URL",
            "postgresql+asyncpg://scgip:scgip-dev-password@localhost:5542/scgip",
        )
    )
    jwt_secret: str = field(default_factory=lambda: os.getenv("JWT_SECRET", "dev-only-hs256-secret-change-me-32bytes"))
    jwt_issuer: str = field(default_factory=lambda: os.getenv("JWT_ISSUER", "https://dev-issuer.local"))
    jwt_audience: str = field(default_factory=lambda: os.getenv("JWT_AUDIENCE", "scgip-api"))
    auth_mode: str = field(default_factory=lambda: os.getenv("AUTH_MODE", "dev"))
    oidc_jwks_url: str = field(default_factory=lambda: os.getenv("OIDC_JWKS_URL", ""))
    seed_demo: bool = field(default_factory=lambda: _bool("SEED_DEMO", True))
    embedding_provider: str = field(default_factory=lambda: os.getenv("EMBEDDING_PROVIDER", "hash"))
    embedding_dim: int = 64
    erp_fault_mode: str = field(default_factory=lambda: os.getenv("ERP_FAULT_MODE", "none"))
    erp_write_mode: str = field(default_factory=lambda: os.getenv("ERP_WRITE_MODE", "sandbox"))
    erp_timeout_seconds: float = field(default_factory=lambda: float(os.getenv("ERP_TIMEOUT_SECONDS", "2")))
    approval_ttl_minutes: int = 60
    rate_limit_per_minute: int = field(default_factory=lambda: int(os.getenv("RATE_LIMIT_PER_MINUTE", "600")))
    max_graph_depth: int = 6
    max_traversal_rows: int = 2000
    log_level: str = field(default_factory=lambda: os.getenv("LOG_LEVEL", "INFO"))

    @property
    def is_production(self) -> bool:
        return self.app_env.lower() == "production"

    def validate_for_runtime(self) -> None:
        """Fail closed: the demo issuer and weak secrets are refused in production."""
        if self.is_production:
            if self.auth_mode == "dev":
                raise ConfigError("AUTH_MODE=dev (demo issuer) is refused when APP_ENV=production")
            if self.erp_fault_mode != "none":
                raise ConfigError("ERP_FAULT_MODE must be 'none' in production")
            if self.erp_write_mode != "disabled":
                raise ConfigError("ERP_WRITE_MODE must be 'disabled' in production until a real, approved connector exists")
            if self.seed_demo:
                raise ConfigError("SEED_DEMO must be false in production")
            if len(self.jwt_secret) < 32 or self.jwt_secret.startswith("dev-only"):
                raise ConfigError("JWT_SECRET must be a non-default secret of at least 32 characters")
            if "scgip-dev-password" in self.database_url:
                raise ConfigError("DATABASE_URL contains the development placeholder password; set a real secret")
        if self.auth_mode not in {"dev", "oidc"}:
            raise ConfigError("AUTH_MODE must be 'dev' or 'oidc'")
        if self.auth_mode == "oidc" and not self.oidc_jwks_url:
            raise ConfigError("OIDC_JWKS_URL is required when AUTH_MODE=oidc")
        # Feature flags: unknown or malformed names fail here; flags that need an external account fail if unconfigured.
        from app.core.features import (
            FeatureConfigError,
            load_features,
            validate_startup,
        )
        try:
            validate_startup(load_features(), auth_mode=self.auth_mode, database_url=self.database_url)
        except FeatureConfigError as exc:
            raise ConfigError(str(exc)) from exc


def get_settings() -> Settings:
    return Settings()
