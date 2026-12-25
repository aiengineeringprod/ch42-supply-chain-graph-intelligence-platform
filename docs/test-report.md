# Test report

Environment: macOS (Darwin 27.2), Docker 29.1.3 with compose, fresh volume (`docker compose down -v`) before the run. Backend tests run inside the `api` image (Python 3.12-slim) against the real `pgvector/pgvector:pg16` container. Frontend tests run on Node 26 with Vitest 3.2.7.

All counts below come from the commands listed, run on this checkout. Nothing is claimed that was not run.

## Commands and exact results

| # | Command | Result |
|---|---|---|
| 1 | `docker compose up -d --build` | All four services report `healthy` (postgres, api, mcp, web) |
| 2 | `docker compose run --rm api pytest` (run as `cd /srv/backend && pytest`) | **62 passed**, 0 failed, 1 warning (LangChain deprecation notice from the langgraph serializer) |
| 3 | `docker compose run --rm api pytest tests/<layer>` per layer | unit 25, integration 10, contract 2, security 11, failure 6, eval 3, e2e 5 (sum 62) |
| 4 | `docker compose run --rm mcp pytest -o asyncio_mode=auto mcp_server/tests` | **3 passed**, 0 failed |
| 5 | `cd frontend && npm test` | **26 passed**, 0 failed (7 files: nav, quiz, badge, glossary, tools, content, app smoke) |
| 6 | `cd frontend && npm run build` | Passed (TypeScript check and Vite build; one chunk-size warning, Recharts) |
| 7 | `python3 scripts/capture_screenshots.py` (Playwright-managed Chromium against the running stack) | 15 PNGs written to `docs/screenshots/` |
| 8 | `az bicep build` | **Not run.** The Azure CLI is not installed on this machine. |

## Evaluation metrics (golden dataset, deterministic seed)

From `tests/eval/test_golden_evaluation.py`, run with `-s`:

| Metric | Value | Cases | Bar in test |
|---|---|---|---|
| Entity resolution recall@3 | 1.000 | 8 named mentions | >= 0.80 |
| Entity resolution top-1 | 1.000 | 8 | reported |
| Impact precision (known dependency paths) | 1.000 | 5 origins | == 1.0 |
| Impact recall | 1.000 | 5 origins | == 1.0 |
| Impact exact match | 5 / 5 | 5 origins | reported |
| Scenario recommendation | SUP-002, feasible | Aurora Castings disruption | == SUP-002 |

Limitation: these cases were written from the same synthetic dataset the system ships with, so they show correctness on known data, not generalisation. The entity matcher uses explicit name mentions plus a deterministic hashing embedder, not a semantic model. Those scores should not be read as performance on real supplier text.

## Layer coverage

- Unit: domain state machines, policy (default deny, role matrix, separation of duties), production configuration refusal, agents (entity resolution, graph validation, risk signal with injection flag, impact paths with inferred marking, scenario constraints and price redaction, procurement drafting only), tool registry allowlist and input schemas, log redaction, untrusted-content delimiting.
- Integration (real Postgres and pgvector): extension and HNSW indexes exist, audit table rejects UPDATE and DELETE, bounded traversal with validity intervals and cycle safety, inferred alternatives excluded from impact, cosine ordering, tenant isolation in repositories, idempotency key uniqueness, snapshot diff, impact persistence, ingestion into pgvector documents.
- Contract: OpenAPI has the required operations and problem responses; the operation list matches the committed snapshot (`tests/contract/openapi_paths.json`); MCP tools are allowlisted and documented (`mcp_server/tests`).
- Security: 401 on missing or bad token, 404 across tenants, viewer and analyst denied mutations, requester cannot approve own request, approval token bound to one proposal and single-use, prompt injection in a supplier notice flagged and not acted on, price hidden without `price.read`, problem responses without internals, dev issuer labelled.
- Failure injection: ERP timeout after write becomes `unknown_outcome` (202), replays return the stored outcome, reconcile resolves against the ERP record, reconcile refused for other states, duplicate delivery with the same key returns the same reference without a second write, permanent ERP rejection becomes `failed` (422), database outage reports not ready, read-only adapter refuses writes.
- End-to-end: primary workflow (risk, entities, impact, scenario, proposal, approval, submit, audit trail) plus failure paths: unauthenticated start (401), viewer denied (403), unknown risk event (404), cancel after completion handled.

Known gaps in coverage: no test for the in-process rate limiter, no browser-level test of the workflow screens beyond the Vitest component tests and the screenshot run, and no load test.

---

# Phase 2 (production hardening) report

Same environment as above (macOS, Docker Compose, `pgvector/pgvector:pg16`). Counts are the output of the commands
listed. Nothing is claimed that did not run. Local single-host measurements only.

## Before and after counts

| Suite | Command | Before phase 2 | After phase 2 |
|---|---|---|---|
| Backend (api image, real PostgreSQL + pgvector) | `docker compose run --rm api pytest` | 62 passed | **128 passed**, 0 failed |
| Backend with `FEATURE_RLS=on` | `docker compose run --rm -e FEATURE_RLS=on -v "$PWD/backend/tests:/srv/backend/tests" api pytest` | not run | **128 passed**, 0 failed |
| MCP | `docker compose run --rm mcp pytest -o asyncio_mode=auto mcp_server/tests` | 3 passed | **3 passed**, 0 failed |
| Frontend | `cd frontend && npm test` | 26 passed | **26 passed** (7 files) |
| Frontend build | `cd frontend && npm run build` | passed (chunk-size warning) | passed (same warning) |

The 128 backend tests are the 62 existing tests plus new tests for each flag (OFF and ON), production guards, OIDC/JWKS,
rate-limit stores, OTLP tracing, Azure adapters, RLS against the real database, the resume endpoint and the risk-list
regression. One existing test (`test_production_refuses_dev_issuer_and_fault_injection`) gained a non-placeholder
`database_url` argument because the new production guard refuses the development password. The OpenAPI snapshot
(`backend/tests/contract/openapi_paths.json`) was regenerated for the new resume endpoint (39 operations).

Note on the backend tests: the api image bakes the test folder at build time. Runs that mount `backend/tests` do so to
pick up the snapshot and test edits made after the last build. The image was rebuilt after the final edit.

## Commands and exact results (phase 2)

| Check | Command | Result |
|---|---|---|
| Stack health after rebuild | `docker compose ps` | api, mcp, postgres, web: healthy |
| Migration applied | `docker compose logs api` | `Running upgrade 0001 -> 0002, Row-level security on tenant-scoped tables ...` |
| Backend | `docker compose run --rm api pytest` | `127 passed` (first run after the dependency upgrade, before the risk-list regression test) then `128 passed` |
| Backend, RLS on | `... -e FEATURE_RLS=on ... pytest` | `128 passed` |
| MCP | `docker compose run --rm mcp pytest -q -o asyncio_mode=auto mcp_server/tests` | `3 passed` |
| Frontend | `npm test` | `Test Files 7 passed (7)`, `Tests 26 passed (26)` |
| Frontend production audit | `npm audit --omit=dev` | `found 0 vulnerabilities` |
| Lint, before fixes | `ruff check backend mcp_server scripts` (ruff 0.17.8, defaults) | `Found 74 errors` (28 I001, 19 F401, 14 UP017, 4 UP041, 2 C408, 2 RUF100, 2 RUF059, 1 B017, 1 EXE001, 1 F841) |
| Lint, after fixes | same command | `All checks passed!` |
| Backend audit, before (installed image set) | `pip freeze` in the api container, then `pip-audit -r <freeze> --no-deps --disable-pip` (pip-audit 2.10.1) | `Found 41 known vulnerabilities in 8 packages` (langchain-core 0.3.86, langchain-text-splitters 0.3.11, langgraph 0.2.76, langgraph-checkpoint 2.1.2, langgraph-sdk 0.1.74, orjson 3.13.0, pytest 8.4.2, starlette 0.46.2) |
| Backend audit, after | same, after upgrading the ranges (langchain-core 1.2.22, langchain-text-splitters 1.1.2, langgraph 1.0.10, fastapi 0.136+, pytest 9.0.3, pytest-asyncio 1.1) | `No known vulnerabilities found` (108 packages) |
| Lock file | `backend/requirements.lock` regenerated from the upgraded image (108 pins) and audited the same way | `No known vulnerabilities found` |
| Container scan | `docker scout cves` (scout v1.18.3) | **Not run**: scout asks for a Docker ID login. `trivy` is not installed. |
| Bicep | `/Users/rchencha/.local/bin/bicep build deploy/azure/main.bicep --stdout` | exit 0, no warnings (Bicep CLI 0.49.2). `az` CLI not installed, so `az bicep build` was not run. |
| Compose | `docker compose config --quiet` (also with `--profile shared-rate-limit`) | exit 0 |
| CI YAML | parsed with PyYAML in a scratch venv | parsed OK. The workflow was **not run**. |

## Startup refusals (real runs against the api image)

| Environment | Result |
|---|---|
| `APP_ENV=production` with default `AUTH_MODE=dev` | `ConfigError: AUTH_MODE=dev (demo issuer) is refused when APP_ENV=production` |
| `FEATURE_BOGUS=on` | `FeatureConfigError: unknown feature flag(s): FEATURE_BOGUS` |
| `FEATURE_RLS=maybe` | `FeatureConfigError: FEATURE_RLS has malformed value 'maybe'; use on/off (1/0, true/false)` |
| `FEATURE_AZURE_OPENAI_CHAT=on` with no Azure settings | `ConfigError: FEATURE_AZURE_OPENAI_CHAT is on but AZURE_OPENAI_ENDPOINT, AZURE_OPENAI_API_KEY, AZURE_OPENAI_CHAT_DEPLOYMENT is not set` |
| Production, otherwise valid, `DATABASE_URL` with the development password | `ConfigError: DATABASE_URL contains the development placeholder password; set a real secret` |

## Load test (local, single host, not a production measurement)

`scripts/load_test.py`, fixed concurrency, one dev token per worker (the limiter keys on the token). Mix: 9 reads to
1 write (`POST /v1/workflows/runs`). Run from the host against `http://localhost:8042`.

| Run | Requests | Concurrency | Throughput | p50 | p95 | p99 | Error rate |
|---|---|---|---|---|---|---|---|
| Final (current code) | 1000 | 20 | 145.7 req/s | 99.5 ms | 381.6 ms | 491.5 ms | 0.0 (all 2xx) |

Per endpoint (final run): risk-events list p50 103.8 ms / p95 216.5 ms; dashboard summary 91.9 / 194.2; audit list
90.8 / 191.3; graph snapshots 89.4 / 195.0; workflow run start (write) 378.7 / 503.8. The write path creates a workflow
run each time, so the demo tenant accumulates runs during a test. Earlier exploratory runs (400 and 1000 requests) showed
the same ranges.

## Screenshots

`scripts/capture_screenshots.py` (Playwright, Chromium) recaptured all 15 PNGs from the running stack. Two pages were
broken before this pass and are now fixed in the product, not only in the screenshot:

- The Risk page crashed (`Cannot read properties of undefined (reading 'length')`). The risk-events list did not return
  `linked_nodes`, which the page reads. The list now returns the linked entities.
- Swagger UI at `/api/docs` rendered blank. The web proxy's Content-Security-Policy blocked the Swagger CDN and inline
  init script, and `/openapi.json` was not proxied. Only `/api/docs` and `/openapi.json` now get a relaxed policy.

## What is NOT verified

- Azure: nothing deployed; `az` CLI absent; Key Vault, managed identity and Container Apps behaviour not exercised.
- CI workflow: written and YAML-parsed only; not run.
- Container scan: not run (scout needs a login, trivy absent).
- OIDC: verified with locally generated keys and a mocked key lookup only.
- Azure OpenAI embeddings and chat: mock transport only; no live call.
- OTLP export: in-memory exporter and endpoint check only; no collector.
- Redis profile: fake client in tests; the compose profile was validated with `docker compose config`, not started.
- TLS to PostgreSQL: not verified (local Postgres has no TLS).
- RLS for MCP and background code: not covered.
- Read-only root filesystem and capability drops: applied in compose; the health checks pass, but the behaviour of every
  write path under those settings was only exercised by the test run.
