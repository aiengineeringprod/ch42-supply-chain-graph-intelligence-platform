# Build log

Project: Supply Chain Graph Intelligence Platform (Chapter 42 companion). Source PRD: `prds/Chapter_42_supply-chain-graph-intelligence-platform.md`. Ports: web 3042, api 8042, postgres 5542, mcp 9042.

## Phases

1. **Reconnaissance and design.** Read the PRD and the shared brief. Chose a modular monolith: one API process (FastAPI, LangGraph orchestrator, services), one MCP process sharing the same tool registry, PostgreSQL 16 with pgvector, and nginx serving the React build.
2. **Domain foundation.** Pydantic v2 schemas, explicit state machines (`app/domain/states.py`), SQLAlchemy 2 models, Alembic migration `0001` (raw DDL, one statement per `op.execute`), tenant-scoped repositories, deterministic fixtures for two synthetic tenants.
3. **Agent workflow.** Six agents, one module each (`app/agents/`), pure and independently tested. LangGraph `StateGraph` in `app/workflows/orchestrator.py` with checkpoints to `workflow_runs.state`, per-node timeouts, cancellation checks and transition records.
4. **Tools and MCP.** Allowlisted registry (`app/tools/registry.py`), graph and procurement tool groups, FastMCP server with one file per tool group (`mcp_server/graph_tools.py`, `mcp_server/procurement_tools.py`). Approval-gated `mitigation.submit`.
5. **User experience.** React UI built by a separate agent under `frontend/`, reviewed against the brief's menu contract (domain menus, then Knowledge Base with Check My Understanding last).
6. **Evaluation and operations.** Golden cases, failure injection, OpenAPI and MCP contract tests, health and readiness probes, Prometheus `/metrics`, structured JSON logs with redaction, OpenTelemetry request and node spans.
7. **Release.** Compose stack healthy from a fresh volume. Screenshots captured from the running app. Lock files: `backend/requirements.lock` (from `pip freeze` in the api image) and `frontend/package-lock.json`. Not released or tagged; nothing committed.

## Decisions

- **One node table for the graph.** Supplier, component, facility, port, route, product, purchase order and shipment are `graph_nodes` rows with a `kind`. Edges are one table. This keeps one recursive CTE for every traversal. Trade-off: type-specific attributes live in `jsonb`, so some constraints (for example, capacity fields) are checked in code, not in the schema.
- **Snapshots copy edges forward.** Each import creates a new version, so diffs and "as of" reasoning are simple. Cost: storage grows linearly with the number of imports. Acceptable for a demo; a production design would store deltas.
- **Alternative suppliers are excluded from propagation.** `ALTERNATIVE_SUPPLIER` edges are inferred candidates. Including them would overstate blast radius. This is tested.
- **Validity intervals are enforced in the traversal.** An edge expires with `valid_to`; `as_of` selects the graph at a point in time.
- **Approval flow.** Request (analyst), decide (procurement manager, not the requester), submit (procurement manager). The approval token is random, shown once, stored as a hash, bound to an action hash, and consumed atomically. Submit needs `Idempotency-Key`.
- **Unknown outcome.** A timeout after an ERP write leaves the proposal `unknown_outcome` and returns 202. Replays return the stored outcome. Only reconciliation moves the proposal on, by checking the ERP record for the same key. No automatic retry exists anywhere in the code.
- **Read-only by default.** `ERP_WRITE_MODE=sandbox` writes to `erp_sandbox_records` inside this database. Production config refuses any value other than `disabled`.
- **Dev issuer.** HS256 demo tokens, labelled, refused in production. The MCP server mints a labelled dev service token in dev mode only.
- **Embeddings.** Deterministic hashing embedder (64 dimensions, token and character-trigram features). It is not semantic.
- **No Redis.** PostgreSQL is the only store. Nothing needed ephemeral coordination in this release.
- **Frontend.** React 18, Vite, TypeScript, React Router 7, Recharts 2. Graph view is inline SVG with a deterministic layered layout; no graph library.

## Limitations and remaining risks

- **Embeddings are not semantic.** Entity matches rely on name mentions and token overlap. The Azure OpenAI adapter (`app/embeddings/azure_openai.py`) exists and is documented, but it is not wired into the ingestion or risk paths, and it is not exercised by any test. The Bicep file sets `EMBEDDING_PROVIDER=hash` for that reason.
- **Pause and resume are partial.** Runs can stop at `awaiting_review` and can be cancelled or time out. The graph state is checkpointed to Postgres after every node. There is no LangGraph `interrupt()` resume endpoint in this release.
- **Workflow execution is synchronous.** The request persists the run before analysis, then executes it in the same request. A real queue or worker would be needed for long runs.
- **Rate limiting is in-process.** It is not shared across replicas.
- **Audit append-only** holds in the local database through a trigger. Production needs separate migration and application roles.
- **No row-level security** in PostgreSQL. Tenant isolation is enforced in code and tested.
- **Money and pricing** are demonstrative. The restriction of unit prices to procurement managers is a policy check in the scenario service, not a database control.
- **MCP identity** is one service token. There is no per-user MCP authorisation.
- **Azure deployment was not performed and the Bicep file was not validated** (no `az` CLI on this machine). The template defines Container Apps, PostgreSQL Flexible Server with `azure.extensions=VECTOR`, and an Azure OpenAI embedding deployment. Secrets are passed as secure parameters, which is not the Key Vault pattern a production deployment should use.
- **Unit tests for some code paths** are thinner than the rest: the rate limiter and the OIDC/JWKS branch of token validation have no test.
- **Some unused imports** remain in a few service and router modules. Linting was not run in this pass.
- **Not production-ready.** The project has local tests, a local compose run, and synthetic data. It has no load test, no penetration test, no privacy review, no SBOM, and no operational runbook beyond this log.

## Phase 2: production hardening (feature-flagged, not production ready)

Brief: `prds/projects/PRODUCTION-HARDENING-BRIEF.md`. Nothing committed or pushed.

**Decisions**

- **Flags, not forks.** Every capability that is disabled, simulated or needs an account is a `FEATURE_*` flag, default OFF
  (`backend/app/core/features.py`). Unknown or malformed flags, and flags ON without configuration, fail startup.
  Full table: `docs/feature-flags.md`.
- **OIDC flag is additive.** The existing `AUTH_MODE=oidc` path is unchanged when the flag is OFF (an existing test relies on
  that). With `FEATURE_OIDC_JWKS` ON it also requires `kid`, an asymmetric algorithm and `iat`.
- **RLS uses a restricted role.** Migration `0002` creates `scgip_app` (NOLOGIN, not owner, not superuser) and enables RLS
  with `tenant_id = current_setting('app.tenant_id')`. With the flag on, each transaction runs `SET LOCAL ROLE scgip_app` and
  sets the tenant with `set_config(..., true)`. Superusers and the owner bypass RLS, so the flag must be on for the policies
  to matter. The migration is idempotent and harmless when the flag is off.
- **Azure embeddings are synchronous.** The call sites are synchronous (`embed(text)`), so the adapter is too. It blocks the
  worker thread during a request. That is a known cost of the flag; an async call path would be the fix.
- **Resume is a review decision, not a re-run.** `POST /v1/workflows/runs/{id}/resume` moves `awaiting_review` to `completed`
  (a transition that already existed in the state machine). It re-runs no node and makes no ERP call. Replays return the
  completed run with no new transition.
- **Rate-limit store is pluggable.** The Redis store fails open on errors and logs a warning. That is a deliberate trade-off
  (documented) so that a Redis outage does not become an API outage.
- **Production hides docs and metrics.** `/docs`, `/openapi.json` and `/metrics` return 404 in production unless their
  public flags are on.
- **Dependencies upgraded to clear known vulnerabilities.** The image had 41 known findings in 8 packages (LangChain 0.3,
  LangGraph 0.2, starlette 0.46, pytest 8.4). Ranges moved to LangChain 1.x, LangGraph 1.x, FastAPI 0.136+ and pytest 9.
  The full suite passed unchanged afterwards (128 tests). `backend/requirements.lock` regenerated from the image.
  Tests did not need changes beyond the ones listed in `docs/test-report.md`.
- **Compose hardening.** Read-only root filesystems with tmpfs for writable paths, no-new-privileges, dropped capabilities,
  resource limits, and an optional Redis service under the `shared-rate-limit` profile. Dockerfiles use a fixed non-root UID
  and retry pip (the Docker network to the package index stalled during builds).
- **Bicep.** Managed identity per Container App, Key Vault with RBAC and purge protection, secrets referenced by identity,
  PostgreSQL with VECTOR allow-listed and TLS required, Azure OpenAI with key auth disabled. `bicep build` is clean. Not
  deployed. The key-auth adapter and Entra ID auth need to be reconciled before the OpenAI flag is used in Azure.

**Bugs found and fixed while verifying the UI**

- Risk workflow page crashed: the risk-events list omitted `linked_nodes`, which the page reads. The list now includes them.
  Regression test: `backend/tests/e2e/test_workflow_resume.py::test_risk_list_carries_linked_nodes_for_the_ui`.
- Swagger UI at `/api/docs` was blank: the web Content-Security-Policy blocked the Swagger CDN and inline init script, and
  `/openapi.json` was not proxied. Only those two paths now get a narrow policy.

**Not done in this pass (honest gaps)**

- No Azure deployment, no `az` CLI run, no container scan (scout needs a login; trivy absent).
- CI workflow not executed. Ruff and pip-audit are not pinned in CI.
- MCP and background code do not set the tenant context, so RLS does not protect them.
- No TLS to the local Postgres; the `sslmode=` URL form with the asyncpg driver is unverified.
- Threat model (`docs/threat-model.md`) was not updated for phase 2; the new controls are listed in `docs/feature-flags.md`.
