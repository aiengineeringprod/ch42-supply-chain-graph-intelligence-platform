# Feature flags

Every capability that is disabled, simulated, or needs an external account is an explicit flag. Flags are read from
`FEATURE_<NAME>` environment variables by `backend/app/core/features.py`.

**Rules**

- Default is OFF. An unset or empty flag is OFF. With all flags OFF the behaviour is the same as before phase 2.
- Accepted ON values: `1`, `true`, `yes`, `on` (case-insensitive). Accepted OFF values: `0`, `false`, `no`, `off`.
- A malformed value, or an unknown `FEATURE_*` name, stops the API at startup.
- A flag that needs an external account or endpoint refuses to start when its configuration is missing.
- Each flag has tests for OFF (current behaviour) and ON (the new path, with a fake or mock transport). No test
  makes a live call to Azure, an identity provider, an OTLP collector or Redis unless noted.

| Flag | Default | What it enables | What it requires | Still unverified when enabled |
|---|---|---|---|---|
| `FEATURE_OIDC_JWKS` | off | Stricter OIDC/JWKS validation: the token must carry a `kid` header, must use RS256 or ES256, and must carry `iat`. Only meaningful with `AUTH_MODE=oidc`. | `AUTH_MODE=oidc`, `OIDC_JWKS_URL` | Verified against locally generated RSA keys and a mocked key lookup. Not verified against a real identity provider (Entra ID, Okta, etc.), key rotation, or JWKS caching behaviour under outage. |
| `FEATURE_AZURE_OPENAI_EMBEDDINGS` | off | Ingestion, graph embedding and search use Azure OpenAI `text-embedding-3-small` (64 dimensions) instead of the hashing embedder. | `AZURE_OPENAI_ENDPOINT`, `AZURE_OPENAI_API_KEY` (and optionally `AZURE_OPENAI_EMBEDDING_DEPLOYMENT`) | Tested with a mock transport only. No live embedding quality measured. Calls are synchronous and block the worker thread. Vectors from the two embedders are not comparable: re-ingest and re-import the graph after switching. The adapter authenticates with an API key, but Bicep sets `disableLocalAuth=true`, so a real deployment needs Entra ID token auth first. |
| `FEATURE_AZURE_OPENAI_CHAT` | off | The risk-signal classifier uses an Azure OpenAI chat deployment behind the `LLMClient` interface. Output is constrained to five labels; anything else becomes `other`. On provider failure it falls back to the deterministic classifier and records `fallback:` in the model name. | `AZURE_OPENAI_ENDPOINT`, `AZURE_OPENAI_API_KEY`, `AZURE_OPENAI_CHAT_DEPLOYMENT` | Tested with a mock transport. Prompt-injection resistance of a real model is not measured; the label is still advisory and never authorises an action. |
| `FEATURE_OTEL_EXPORTER` | off | Spans are exported over OTLP/HTTP to `OTEL_EXPORTER_OTLP_ENDPOINT` (path `/v1/traces` is appended). | `OTEL_EXPORTER_OTLP_ENDPOINT` | Tested with an in-memory exporter and by checking the exporter's endpoint. Not verified against a running collector in this environment. |
| `FEATURE_RLS` | off | PostgreSQL row-level security. Each request transaction switches to the non-superuser role `scgip_app` and sets `app.tenant_id` with `set_config(..., true)`. Policies on all `tenant_id` tables filter rows and block cross-tenant writes. | Migration `0002` (applied automatically). | Verified against the real database: no tenant setting returns zero rows, a tenant sees only its rows, a cross-tenant UPDATE changes zero rows, and API reads match with the flag on and off. **Not covered:** the MCP process and the seed/migration code run without a tenant context, so RLS does not protect MCP calls. Default `search_path`, sequences and new tables created later need their own grants (the migration covers existing tables only). |
| `FEATURE_SHARED_RATE_LIMIT` | off | Rate limiting uses Redis (`INCR` + `EXPIRE`, 60-second fixed window, keys hashed) so replicas share one count. Adds a `redis` service behind the Compose profile `shared-rate-limit`. | `REDIS_URL` | Tested with a fake client. Real Redis is exercised only when the Compose profile is started. Fails open on store errors (a Redis outage does not become an API outage) and logs a warning. |
| `FEATURE_REQUIRE_DB_TLS` | off | Startup refuses a `DATABASE_URL` without a TLS setting (`sslmode=require`, `verify-ca`, `verify-full`, or `ssl=` with the same values). | A TLS setting in `DATABASE_URL` | The check is a string test on the URL. The local Compose Postgres does not serve TLS, so this flag is not meant for local use. Driver behaviour with `sslmode=` in the asyncpg URL was not exercised; prefer `ssl=require` and verify before enabling. |
| `FEATURE_PUBLIC_DOCS` | off | In production only: serves `/docs` and `/openapi.json`. In development they are always served. | `APP_ENV=production` for the flag to matter | Verified by tests for both states. |
| `FEATURE_PUBLIC_METRICS` | off | In production only: serves `/metrics`. Otherwise `/metrics` returns 404. | `APP_ENV=production` for the flag to matter | Verified by tests for both states. Metrics are unauthenticated when enabled; scrape them from inside the network only. |

## Always-on production guards (not flags)

`APP_ENV=production` refuses to start when any of these hold (see `backend/app/core/config.py`):

- `AUTH_MODE=dev` (the demo issuer), `ERP_WRITE_MODE` other than `disabled`, `ERP_FAULT_MODE` other than `none`,
  `SEED_DEMO=true`.
- `JWT_SECRET` is shorter than 32 characters or starts with `dev-only`.
- `DATABASE_URL` contains the development placeholder password.
- Any flag is malformed, unknown, or ON without its required configuration.

Tests: `backend/tests/unit/test_domain.py`, `backend/tests/unit/test_feature_flags.py`.

## Enabling a flag

1. Set the flag and its required variables in `.env` (never commit `.env`).
2. Start the stack. `docker compose up -d --build`. A misconfigured flag makes the API exit at startup; read
   `docker compose logs api --tail 80`.
3. For `FEATURE_SHARED_RATE_LIMIT`, also start the profile: `docker compose --profile shared-rate-limit up -d`.
