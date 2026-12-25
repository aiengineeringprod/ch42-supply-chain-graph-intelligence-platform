"""Feature flags: each flag has an OFF test (current behaviour) and an ON test; startup refuses bad configuration."""
import httpx
import pytest
from app.core.config import ConfigError, Settings
from app.core.features import (
    FeatureConfigError,
    Features,
    database_url_has_tls,
    load_features,
    parse_bool,
    validate_startup,
)

TLS_URL = "postgresql+asyncpg://scgip:strong-secret@db:5432/scgip?ssl=require"
PLAIN_URL = "postgresql+asyncpg://scgip:strong-secret@db:5432/scgip"


@pytest.fixture
def clean_env(monkeypatch):
    import os
    for key in [k for k in os.environ if k.startswith("FEATURE_")]:
        monkeypatch.delenv(key, raising=False)
    return monkeypatch


def test_all_flags_default_off_when_unset(clean_env):
    assert load_features({}) == Features()
    assert all(v is False for v in load_features({}).__dict__.values())


@pytest.mark.parametrize("raw", ["1", "true", "YES", "on", " On "])
def test_flag_on_values(raw):
    assert parse_bool("FEATURE_RLS", raw) is True


@pytest.mark.parametrize("raw", ["0", "false", "no", "off", ""])
def test_flag_off_values(raw):
    assert parse_bool("FEATURE_RLS", raw) is False


def test_malformed_flag_value_fails_startup():
    with pytest.raises(FeatureConfigError, match="malformed"):
        load_features({"FEATURE_RLS": "maybe"})


def test_unknown_feature_name_fails_startup():
    with pytest.raises(FeatureConfigError, match="unknown feature flag"):
        load_features({"FEATURE_TYPO_RLS": "on"})


def test_each_flag_turns_on_only_its_own_field():
    for name in ["OIDC_JWKS", "AZURE_OPENAI_EMBEDDINGS", "AZURE_OPENAI_CHAT", "OTEL_EXPORTER", "RLS",
                 "SHARED_RATE_LIMIT", "REQUIRE_DB_TLS", "PUBLIC_DOCS", "PUBLIC_METRICS"]:
        feats = load_features({f"FEATURE_{name}": "on"})
        assert feats.enabled() == [name], name


def test_off_flags_need_no_configuration():
    validate_startup(load_features({}), auth_mode="dev", database_url=PLAIN_URL, env={})


@pytest.mark.parametrize("flag,required", [
    ("AZURE_OPENAI_EMBEDDINGS", "AZURE_OPENAI_ENDPOINT"),
    ("AZURE_OPENAI_CHAT", "AZURE_OPENAI_CHAT_DEPLOYMENT"),
    ("OTEL_EXPORTER", "OTEL_EXPORTER_OTLP_ENDPOINT"),
    ("SHARED_RATE_LIMIT", "REDIS_URL"),
])
def test_flag_on_without_its_external_configuration_is_refused(flag, required):
    feats = load_features({f"FEATURE_{flag}": "on"})
    full = {"AZURE_OPENAI_ENDPOINT": "https://x", "AZURE_OPENAI_API_KEY": "k", "AZURE_OPENAI_CHAT_DEPLOYMENT": "c",
            "OTEL_EXPORTER_OTLP_ENDPOINT": "http://otel:4318", "REDIS_URL": "redis://r:6379/0"}
    env_without = {k: v for k, v in full.items() if k != required}
    with pytest.raises(FeatureConfigError, match=required):
        validate_startup(feats, auth_mode="dev", database_url=PLAIN_URL, env=env_without)
    validate_startup(feats, auth_mode="dev", database_url=PLAIN_URL, env=full)


def test_require_db_tls_refuses_url_without_tls_setting():
    feats = load_features({"FEATURE_REQUIRE_DB_TLS": "on"})
    with pytest.raises(FeatureConfigError, match="DATABASE_URL"):
        validate_startup(feats, auth_mode="dev", database_url=PLAIN_URL, env={})
    validate_startup(feats, auth_mode="dev", database_url=TLS_URL, env={})
    assert database_url_has_tls("postgresql://u:p@h/db?sslmode=verify-full")
    assert not database_url_has_tls("postgresql://u:p@h/db?sslmode=disable")


def test_oidc_flag_requires_oidc_auth_mode():
    with pytest.raises(FeatureConfigError, match="AUTH_MODE"):
        validate_startup(load_features({"FEATURE_OIDC_JWKS": "on"}), auth_mode="dev", database_url=PLAIN_URL, env={})


def test_all_problems_are_reported_together():
    feats = load_features({"FEATURE_OTEL_EXPORTER": "on", "FEATURE_REQUIRE_DB_TLS": "on"})
    with pytest.raises(FeatureConfigError) as exc:
        validate_startup(feats, auth_mode="dev", database_url=PLAIN_URL, env={})
    assert "OTEL_EXPORTER_OTLP_ENDPOINT" in str(exc.value) and "DATABASE_URL" in str(exc.value)


def test_production_refuses_placeholder_database_password():
    settings = Settings(app_env="production", auth_mode="oidc", oidc_jwks_url="https://idp", seed_demo=False,
                        erp_write_mode="disabled", jwt_secret="x" * 40,
                        database_url="postgresql+asyncpg://scgip:scgip-dev-password@db:5432/scgip")
    with pytest.raises(ConfigError, match="placeholder"):
        settings.validate_for_runtime()


def test_production_startup_surfaces_feature_misconfiguration(clean_env):
    clean_env.delenv("REDIS_URL", raising=False)
    clean_env.setenv("FEATURE_SHARED_RATE_LIMIT", "on")
    settings = Settings(app_env="production", auth_mode="oidc", oidc_jwks_url="https://idp", seed_demo=False,
                        erp_write_mode="disabled", jwt_secret="x" * 40, database_url=PLAIN_URL)
    with pytest.raises(ConfigError, match="REDIS_URL"):
        settings.validate_for_runtime()


def test_unknown_flag_stops_app_creation(clean_env):
    from app.main import create_app
    clean_env.setenv("FEATURE_NOT_A_FLAG", "on")
    with pytest.raises(FeatureConfigError):
        create_app()


async def _client_for(app):
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test")


async def test_production_hides_docs_and_metrics_by_default(clean_env):
    from app.main import create_app
    clean_env.setenv("APP_ENV", "production")
    app = create_app()
    assert app.openapi_url is None and app.docs_url is None
    async with await _client_for(app) as c:
        assert (await c.get("/metrics")).status_code == 404
        assert (await c.get("/openapi.json")).status_code == 404
        assert (await c.get("/docs")).status_code == 404
        assert (await c.get("/healthz")).status_code == 200


async def test_production_public_flags_restore_docs_and_metrics(clean_env):
    from app.main import create_app
    clean_env.setenv("APP_ENV", "production")
    clean_env.setenv("FEATURE_PUBLIC_DOCS", "on")
    clean_env.setenv("FEATURE_PUBLIC_METRICS", "1")
    app = create_app()
    async with await _client_for(app) as c:
        assert (await c.get("/openapi.json")).status_code == 200
        assert (await c.get("/metrics")).status_code == 200


async def test_development_keeps_docs_and_metrics(clean_env):
    from app.main import create_app
    clean_env.setenv("APP_ENV", "development")
    app = create_app()
    async with await _client_for(app) as c:
        assert (await c.get("/metrics")).status_code == 200
        assert (await c.get("/openapi.json")).status_code == 200
