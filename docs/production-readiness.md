# Production readiness checklist

**Verdict: not production ready.** Phase 2 closed the gaps that could be closed locally. Most remaining items need a real
Azure subscription, a real identity provider, real traffic, or an external review. Nothing in this table is marked as
"production ready".

Status values: **Done** (implemented and run here), **Flagged OFF** (implemented, disabled by default, tested both ways),
**Not verifiable here** (needs an external account, a real environment, or a human review).

| Item | Status | Evidence (test name, command, or file) | What remains in a real environment |
|---|---|---|---|
| Feature flags: central, strict parsing, default OFF | Done | `backend/app/core/features.py`; `backend/tests/unit/test_feature_flags.py` | Monitor that no flag is turned on without review |
| Unknown or malformed `FEATURE_*` fails startup | Done | `test_unknown_feature_name_fails_startup`, `test_malformed_flag_value_fails_startup`; real run: `FeatureConfigError: unknown feature flag(s): FEATURE_BOGUS` | None |
| Flag ON without its external configuration fails startup | Done | `test_flag_on_without_its_external_configuration_is_refused` (parametrised); real run: `FEATURE_AZURE_OPENAI_CHAT is on but AZURE_OPENAI_ENDPOINT, ... is not set` | None |
| `FEATURE_OIDC_JWKS`: kid, RS256/ES256 only, iat required | Flagged OFF | `backend/tests/unit/test_oidc_jwks.py` (locally generated RSA keys, mocked key lookup) | Test with the real identity provider, key rotation, JWKS outage behaviour, clock skew |
| `FEATURE_AZURE_OPENAI_EMBEDDINGS` wired into ingestion, graph and search | Flagged OFF | `backend/tests/unit/test_azure_adapters.py` (mock transport; entry point switches) | Live embedding quality; re-embed the corpus after switching; Entra ID auth (Bicep disables key auth) |
| `FEATURE_AZURE_OPENAI_CHAT` behind `LLMClient` | Flagged OFF | `test_chat_*` in `test_azure_adapters.py` (label allowlist, untrusted delimiters, fallback) | Prompt-injection evaluation of the real model; cost and latency |
| `FEATURE_OTEL_EXPORTER`: OTLP exporter from env | Flagged OFF | `backend/tests/unit/test_ratelimit_telemetry.py` (in-memory exporter; endpoint check) | Export to a real collector; sampling policy |
| `FEATURE_RLS`: policies on tenant tables, `SET LOCAL`-style tenant context | Flagged OFF | `backend/tests/integration/test_row_level_security.py` against real PostgreSQL; full suite re-run with `FEATURE_RLS=on` (128 passed) | Not covered for MCP or background jobs; enable by default only after a review of every grant; owner and superuser bypass |
| `FEATURE_SHARED_RATE_LIMIT`: Redis store, Compose profile | Flagged OFF | `backend/tests/unit/test_ratelimit_telemetry.py` (fake client; fixed window; hashed keys; fail-open) | Real Redis under load; the fail-open trade-off; Azure Cache for Redis |
| `FEATURE_REQUIRE_DB_TLS` refuses a `DATABASE_URL` without TLS | Flagged OFF | `test_require_db_tls_refuses_url_without_tls_setting` | Verify the asyncpg driver against a TLS-enabled server; the local Postgres has no TLS |
| Resume endpoint for runs at `awaiting_review`, idempotent | Done | `backend/tests/e2e/test_workflow_resume.py` (replay adds no transition; 409 for cancelled; 403; 404) | Decide whether resume should re-check the snapshot before completing |
| Real embedding adapter used via the flag | Flagged OFF | see `FEATURE_AZURE_OPENAI_EMBEDDINGS` above | As above |
| Production refusals: dev issuer, placeholder or short secrets, `AUTH_MODE=dev`, placeholder DB password, `SEED_DEMO`, ERP modes | Done | `test_production_refuses_dev_issuer_and_fault_injection`, `test_production_refuses_placeholder_database_password`; real run: `AUTH_MODE=dev (demo issuer) is refused when APP_ENV=production` | None beyond real secret management |
| `/docs`, `/openapi.json` hidden in production unless `FEATURE_PUBLIC_DOCS` | Done | `test_production_hides_docs_and_metrics_by_default`, `test_production_public_flags_restore_docs_and_metrics` | None |
| `/metrics` hidden in production unless `FEATURE_PUBLIC_METRICS` | Done | same tests as above | Network policy so only the scraper reaches `/metrics` |
| Containers: non-root, fixed UID 10001, no secrets baked in | Done (static) | `backend/Dockerfile`, `mcp_server/Dockerfile`, `.dockerignore` files; `docker compose config --quiet` passes | `runAsNonRoot` verified by the orchestrator only |
| Read-only root filesystem, dropped capabilities, no-new-privileges, resource limits | Done (config) and partly run | `docker-compose.yml`. The running stack healthy after the change. Write paths outside `/tmp` would fail; none found in the test run | Confirm on the target platform. The cap-drop and read-only settings are not separately tested |
| Health checks retained | Done | `docker compose ps` shows all services healthy | None |
| Structured logs and redaction tests re-run | Done | `backend/tests/unit/test_domain.py` (redaction tests) inside the full suite (128 passed) | Log shipping and retention policy |
| Audit table append-only | Done (local) | integration test "audit table rejects UPDATE and DELETE" | Separate migration and application roles in production |
| Bicep: managed identity per Container App, Key Vault references by identity, Key Vault RBAC and purge protection, public access disabled | Done (validated) | `deploy/azure/main.bicep`; `bicep build` exits 0 with no warnings (Bicep CLI 0.49.2) | Real deployment; private endpoints for Key Vault; `az` CLI validation not run (CLI not installed) |
| Bicep: PostgreSQL with pgvector allow-listed and TLS enforced | Done (validated) | `main.bicep` (`azure.extensions` includes VECTOR; `require_secure_transport` ON) | Deployment; the `sslmode=require` URL form with asyncpg is unverified |
| Bicep: Azure OpenAI with key auth disabled | Done (validated) | `main.bicep` (`disableLocalAuth: true`) | The app's key-based adapter cannot run against that resource until Entra ID token auth is added |
| Bicep: diagnostic settings | Placeholder | `main.bicep` (gated on an empty workspace id; not invented) | Supply a Log Analytics workspace id and enable the resource |
| CI workflow runs the same test commands | Written, not run | `.github/workflows/ci.yml` (YAML parsed; not executed) | Run it on a GitHub runner |
| Dependency vulnerability audit (backend) | Done | `pip-audit` on the image's installed packages: 41 known vulnerabilities in 8 packages before, none after the dependency upgrade (see `docs/test-report.md`) | Re-run on every change; SBOM not produced |
| Dependency vulnerability audit (frontend, production deps) | Done | `npm audit --omit=dev`: 0 vulnerabilities | Re-run on every change |
| Lint | Done | `ruff check backend mcp_server scripts`: 74 findings before, all passed after | CI installs ruff unpinned; pin it when a lock is taken |
| Container image scan | Not run | `trivy` not installed; `docker scout` installed but needs a Docker ID login | Run `trivy image` or `docker scout cves` on the built images in CI |
| Load test (local, single host) | Done (local only) | `scripts/load_test.py`; numbers in `docs/test-report.md` | Load test against the deployed environment with realistic data volumes |
| Penetration test | Not verifiable here | none | External penetration test |
| Privacy and data-protection review | Not verifiable here | none | Legal and privacy review of data flows and retention |
| Operational runbook (backup, restore, rotation, incidents) | Not verifiable here | none | Written and rehearsed runbook |
| Azure deployment | Not verifiable here | no subscription; nothing deployed | Deploy to a non-production subscription and test |
| Clinical or supply-chain decision validation | Not applicable | synthetic data only | Business validation with real supplier data, under its own governance |
