# Supply Chain Graph Intelligence Platform

Companion project for Chapter 42 of *Mastering Agentic AI Engineering*. A graph-grounded agentic system that models suppliers, components, facilities, ports, routes, products, purchase orders and shipments in PostgreSQL. It explains disruption propagation with bounded recursive traversal and pgvector similarity, runs what-if supplier scenarios, and drafts mitigations that cannot change anything until a human approves them.

**Status: demonstration.** Synthetic fixtures only. No real supplier, ERP or customer system is contacted. Not production-ready (see [Known limitations](#known-limitations)).

## Quick start (Docker Compose)

Requirements: Docker with compose v2. Nothing else is needed on the host.

```bash
cp .env.example .env            # development placeholders only; never commit .env
docker compose up -d --build    # postgres (pgvector), api, mcp, web; all have healthchecks
docker compose ps               # wait until all four show "healthy"
```

| Service | URL | Notes |
|---|---|---|
| Web UI | http://localhost:3042 | React app; use the Role selector in the top bar |
| API | http://localhost:8042 | Health: `/healthz`, readiness: `/readyz` |
| Swagger UI | http://localhost:8042/docs | Also at http://localhost:3042/api/docs |
| MCP (streamable HTTP) | http://localhost:9042/mcp | Allowlisted tools, see [API reference](docs/api.md) |
| PostgreSQL | localhost:5542 | user/db `scgip`, password from `.env` |

The API container runs `alembic upgrade head` before starting, then loads the synthetic demo data (`SEED_DEMO=true`). No ORM auto-create is used.

Stop and reset:

```bash
docker compose down        # keep data
docker compose down -v     # remove the database volume too
```

## Screenshots

Captured from the running stack with `scripts/capture_screenshots.py` (Playwright).

**Domain workflow**

| Dashboard | Graph Explorer |
|---|---|
| ![Dashboard](docs/screenshots/01-dashboard.png) | ![Graph Explorer](docs/screenshots/02-graph-explorer.png) |
| Risk Events & Workflow | Impact & Scenarios |
| ![Risk workflow](docs/screenshots/03-risk-workflow.png) | ![Impact and scenarios](docs/screenshots/04-impact-scenarios.png) |
| Approvals & Gate | Mitigations |
| ![Approval gate](docs/screenshots/05-approval-gate.png) | ![Mitigations](docs/screenshots/06-mitigations.png) |
| Audit | Ingestion & Search |
| ![Audit](docs/screenshots/07-audit.png) | ![Ingestion and search](docs/screenshots/08-ingestion-search.png) |

**Knowledge Base**

| Term glossary | About this Project |
|---|---|
| ![Glossary](docs/screenshots/09-kb-term-glossary.png) | ![About](docs/screenshots/10-kb-about-project.png) |
| Tools & Frameworks | Explain the Code |
| ![Tools](docs/screenshots/11-kb-tools-frameworks.png) | ![Code tour](docs/screenshots/12-kb-explain-code.png) |
| API Reference | Check My Understanding |
| ![API reference](docs/screenshots/13-kb-api-reference.png) | ![Check my understanding](docs/screenshots/14-kb-check-understanding.png) |

**Swagger UI**

![Swagger UI](docs/screenshots/15-swagger-ui.png)

## What you can do in the demo

1. **Dashboard.** Counters for the current tenant and an architecture strip.
2. **Graph Explorer.** The supply graph for the latest snapshot. Confirmed edges are solid, inferred edges dashed.
3. **Risk Events & Workflow.** Start the primary LangGraph workflow for a risk event and watch the node progress.
4. **Impact & Scenarios.** Propagate a disruption downstream (bounded to 6 levels), read the explainable paths, and compare alternate suppliers under capacity, lead-time and inventory constraints.
5. **Approvals & Gate.** Request approval, decide as a procurement manager who is not the requester, then submit once. The token is shown once and is single-use.
6. **Mitigations.** Proposal states (`proposed`, `approved`, `executing`, `succeeded`, `failed`, `unknown_outcome`) and reconciliation for unknown outcomes.
7. **Audit.** Append-only trail with actor, action, decision, outcome, approval id and correlation id.
8. **Ingestion & Search.** Run the document ingestion pipeline into pgvector and search the chunks.

Demo roles (Role selector): `viewer` (read, impact only), `analyst` (propose and request approval), `procurement_manager` (decide and submit).

## Architecture

Full diagrams (components, primary workflow sequence, data model) are in [docs/architecture.md](docs/architecture.md), written in Mermaid.

- **Modular monolith.** One FastAPI process (API, LangGraph orchestrator, services), one FastMCP process, one PostgreSQL 16 + pgvector database, one nginx web container.
- **Agents.** One module each in `backend/app/agents/`: entity resolution, graph construction, risk signal, impact analysis, scenario planner, procurement action. Each returns a versioned Pydantic output with evidence references and confidence.
- **Tools.** One allowlisted registry (`backend/app/tools/registry.py`). API and MCP calls both go through it, so schema validation, policy and audit apply to both.
- **Ingestion.** Load, chunk (LangChain `RecursiveCharacterTextSplitter`), embed, write to pgvector.

## Security boundaries

- Tenant isolation in every repository query. Cross-tenant identifiers return 404.
- Policy is enforced in code (services and tool registry), not in prompts. Default deny for unknown actions.
- LLM output and supplier text are untrusted data. Instruction-like text is flagged and ignored. LLM output never authorises an action.
- Mutations to the ERP require a single-use approval token bound to the exact action, plus an `Idempotency-Key`. Requesters cannot approve their own requests.
- The ERP adapter is a sandbox that writes only to this database. Production configuration refuses any other mode.
- The dev token issuer is labelled and refused when `APP_ENV=production`.
- Unit prices are shown only to procurement managers.

Threat model (STRIDE, mapped to controls and tests): [docs/threat-model.md](docs/threat-model.md).

## Configuration

All settings come from environment variables (see `.env.example`). Secrets are never committed. `.env` is git-ignored.

| Variable | Default | Purpose |
|---|---|---|
| `APP_ENV` | `development` | `production` enables fail-closed checks (see below) |
| `AUTH_MODE` | `dev` | `dev` issues demo tokens; `oidc` validates tokens against `OIDC_JWKS_URL` |
| `JWT_SECRET`, `JWT_ISSUER`, `JWT_AUDIENCE` | dev values | HS256 demo signing; change for any shared environment |
| `SEED_DEMO` | `true` | load synthetic fixtures at startup (refused in production) |
| `EMBEDDING_PROVIDER` | `hash` | informational; the embedder is selected by `FEATURE_AZURE_OPENAI_EMBEDDINGS` |
| `ERP_WRITE_MODE` | `sandbox` | `disabled` is required in production |
| `ERP_FAULT_MODE` | `none` | `timeout_after_write`, `permanent` for failure drills (non-production) |
| `ERP_TIMEOUT_SECONDS` | `2` | timeout that turns a submit into `unknown_outcome` |
| `RATE_LIMIT_PER_MINUTE` | `600` | per bearer token (or client address) |

### Feature flags

Capabilities that are disabled, simulated, or need an external account are `FEATURE_<NAME>` flags. All default OFF. A
malformed or unknown flag stops the API at startup, and a flag that is ON without its required configuration also stops
it. The full table (default, what it enables, what it requires, what remains unverified) is in
**[docs/feature-flags.md](docs/feature-flags.md)**.

| Flag | Enables | Needs when ON |
|---|---|---|
| `FEATURE_OIDC_JWKS` | stricter JWKS validation (kid, RS256/ES256, iat) | `AUTH_MODE=oidc`, `OIDC_JWKS_URL` |
| `FEATURE_AZURE_OPENAI_EMBEDDINGS` | Azure OpenAI embeddings for ingestion and search | `AZURE_OPENAI_ENDPOINT`, `AZURE_OPENAI_API_KEY` |
| `FEATURE_AZURE_OPENAI_CHAT` | Azure OpenAI chat behind the LLM interface (label only) | endpoint, key, `AZURE_OPENAI_CHAT_DEPLOYMENT` |
| `FEATURE_OTEL_EXPORTER` | OTLP span export | `OTEL_EXPORTER_OTLP_ENDPOINT` |
| `FEATURE_RLS` | PostgreSQL row-level security per tenant transaction | migration `0002` (automatic) |
| `FEATURE_SHARED_RATE_LIMIT` | Redis-backed rate limit shared by replicas | `REDIS_URL` and `--profile shared-rate-limit` |
| `FEATURE_REQUIRE_DB_TLS` | refuse a `DATABASE_URL` without a TLS setting | TLS setting in `DATABASE_URL` |
| `FEATURE_PUBLIC_DOCS` | serve `/docs` and `/openapi.json` in production | `APP_ENV=production` |
| `FEATURE_PUBLIC_METRICS` | serve `/metrics` in production | `APP_ENV=production` |

Example: enable row-level security and the shared rate limit on the local stack.

```bash
echo 'FEATURE_RLS=on' >> .env
echo 'FEATURE_SHARED_RATE_LIMIT=on' >> .env
docker compose --profile shared-rate-limit up -d --build
```

### Production mode

`APP_ENV=production` refuses to start with: the demo issuer (`AUTH_MODE=dev`), a weak or default `JWT_SECRET`, the
development database password, `SEED_DEMO=true`, `ERP_WRITE_MODE` other than `disabled`, or `ERP_FAULT_MODE` other than
`none`. In production `/docs`, `/openapi.json` and `/metrics` are hidden unless `FEATURE_PUBLIC_DOCS` or
`FEATURE_PUBLIC_METRICS` is on.

**This project is not production ready.** See **[docs/production-readiness.md](docs/production-readiness.md)** for the
item-by-item status and what still needs a real environment.

## API

Every endpoint is documented in [docs/api.md](docs/api.md) (method, path, summary, responses, error semantics, examples), and the live contract is at `/docs` and `/openapi.json`. Quick example:

```bash
TOKEN=$(curl -s -X POST http://localhost:8042/v1/auth/dev-token -H 'content-type: application/json' \
  -d '{"subject":"analyst@acme.example","tenant":"acme-manufacturing","role":"analyst"}' | python3 -c 'import sys,json;print(json.load(sys.stdin)["access_token"])')
curl -s "http://localhost:8042/v1/risk-events?limit=5" -H "authorization: Bearer $TOKEN"
```

Errors use RFC 9457 `application/problem+json` and include a `correlation_id`.

## Tests

Tests run in the containers against the real PostgreSQL + pgvector database.

```bash
docker compose run --rm api pytest                                # backend: unit, integration, contract, security, failure, eval, e2e
docker compose run --rm -e FEATURE_RLS=on api pytest              # same suite with row-level security switched on
docker compose run --rm mcp pytest -o asyncio_mode=auto mcp_server/tests   # MCP tool contract
cd frontend && npm install && npm test && npm run build           # UI: vitest component tests and build
python3 scripts/load_test.py --requests 1000 --concurrency 20     # local load measurement (stack must be running)
```

Phase 2 counts: backend 128 passed (was 62), MCP 3 passed, frontend 26 passed. Exact commands and results, the audit and
lint output, and the load numbers are in [docs/test-report.md](docs/test-report.md).

## Documentation

- [docs/architecture.md](docs/architecture.md): Mermaid architecture, sequence and data model diagrams
- [docs/api.md](docs/api.md): every endpoint and the MCP tool list
- [docs/threat-model.md](docs/threat-model.md): STRIDE summary mapped to controls and tests
- [docs/test-report.md](docs/test-report.md): commands run and exact counts, audits, load numbers
- [docs/feature-flags.md](docs/feature-flags.md): every flag, default, requirements and unverified parts
- [docs/production-readiness.md](docs/production-readiness.md): checklist, status and what remains (not production ready)
- [docs/build-log.md](docs/build-log.md): phases, decisions, limitations, remaining risks (phase 2 entry included)
- In the app: Knowledge Base (glossary, about, tools and frameworks, code tour, API reference, check my understanding)

## Azure

`deploy/azure/main.bicep` defines Container Apps for api, mcp and web (each with its own managed identity), Key Vault
(RBAC, purge protection, public access disabled) that the apps read secrets from by identity, PostgreSQL Flexible Server
with `azure.extensions=VECTOR` and TLS required, and an Azure OpenAI embedding deployment with key auth disabled.
Validate with `bicep build deploy/azure/main.bicep` (it passes with no warnings). **It has not been deployed**, and the Azure
CLI was not available to run `az bicep build`. The CI workflow in `.github/workflows/ci.yml` runs the same test commands;
it has not been run.

## Known limitations

- Demo data is synthetic. The default embedder is deterministic hashing, not semantic; entity matching is strongest on
  explicit names. The Azure embedding flag is implemented and mock-tested, not measured on real text.
- Workflows run synchronously inside the request. Pause and resume are partial: `awaiting_review` can be resumed to
  completion (no node re-runs), cancelled or timed out.
- Row-level security applies to API requests with the flag on. MCP and background code do not set a tenant.
- The Redis rate limit fails open on store errors. OIDC is verified with local keys and a mocked key lookup only.
- Container image scan not run; CI not run; no Azure deployment; no penetration test, privacy review or runbook.
- **Not production ready.** See [docs/production-readiness.md](docs/production-readiness.md) for the full status.
