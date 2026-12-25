# API reference

Generated from the live OpenAPI document (`/openapi.json`); interactive Swagger UI at `/docs` (API port 8042, or `http://localhost:3042/api/docs` through the web proxy).

## Conventions

- **Auth:** `Authorization: Bearer <token>`. Obtain a demo token from `POST /v1/auth/dev-token` (AUTH_MODE=dev only; refused in production). Public: `/healthz`, `/readyz`, `/metrics`, `/v1/auth/dev-token`, `/docs`, `/openapi.json`.
- **Tenant isolation:** every resource is scoped to the caller's tenant. Cross-tenant ids return **404**.
- **Errors:** RFC 9457 `application/problem+json` with `type`, `title`, `status`, `detail`, `instance`, `correlation_id`. Status semantics: 400 missing/invalid headers, 401 unauthenticated, 403 policy denied or invalid approval, 404 not found in tenant, 409 state conflict / replay / approval reuse, 422 validation or ERP rejection, 429 rate limited, 503 dependency unavailable (readiness), 500 generic (no internals).
- **Correlation:** send `X-Correlation-ID` (optional); it is echoed on every response and in audit rows.
- **Idempotency:** `POST /v1/mitigations/{id}/submit` requires `Idempotency-Key` (8+ chars). Same key + same request replays the stored outcome; same key + different request returns 409.
- **Pagination:** list endpoints take `limit` (1-100, default 20) and `offset`, and return `{items, limit, offset, total}`.
- **Money:** integer minor units with currency (`value_minor`, `unit_price_minor`, `currency`). Unit prices are returned only to `procurement_manager`.
- **Times:** UTC ISO-8601. **Ids:** UUID (graph nodes also have human keys such as `SUP-001`).

## Endpoints

| Method | Path | Tags | Summary | Responses |
|---|---|---|---|---|
| `GET` | `/healthz` | operations | Liveness probe | 200, 403, 422 |
| `GET` | `/readyz` | operations | Readiness probe (checks PostgreSQL) | 200, 403, 422 |
| `GET` | `/metrics` | operations | Prometheus metrics | 200, 403, 422 |
| `GET` | `/v1/dashboard/summary` | operations | Tenant dashboard counters | 200, 403, 422 |
| `GET` | `/v1/tools` | operations | Tool allowlist with schemas, side effects and approval requirements | 200, 403, 422 |
| `POST` | `/v1/auth/dev-token` | auth | Issue a demo token (dev issuer only) | 200, 403, 422 |
| `GET` | `/v1/auth/me` | auth | Current principal | 200, 403, 422 |
| `POST` | `/v1/graph/imports` | graph | Import a validated graph snapshot | 200, 403, 422 |
| `GET` | `/v1/graph/snapshots` | graph | List graph snapshots (paginated) | 200, 403, 422 |
| `GET` | `/v1/graph/snapshots/{snapshot_id}` | graph | Get a snapshot with nodes and edges | 200, 403, 422 |
| `GET` | `/v1/graph/snapshots/{a}/diff/{b}` | graph | Compare two snapshot versions | 200, 403, 422 |
| `POST` | `/v1/graph/edges/{edge_id}/corrections` | graph | Correct an edge status or confidence (versioned) | 200, 403, 422 |
| `GET` | `/v1/graph/edges/{edge_id}/revisions` | graph | Versioned audit history of an edge | 200, 403, 422 |
| `POST` | `/v1/entities/resolve` | entities | Resolve free text to graph entities | 200, 403, 422 |
| `POST` | `/v1/entities/confirmations` | entities | Confirm an entity match (analyst correction, audited) | 200, 403, 422 |
| `POST` | `/v1/risk-events` | risk and ingestion | Ingest a risk event and link it to graph entities | 200, 403, 422 |
| `GET` | `/v1/risk-events` | risk and ingestion | List risk events (paginated) | 200, 403, 422 |
| `POST` | `/v1/ingestion/runs` | risk and ingestion | Run the document ingestion pipeline into pgvector | 200, 403, 422 |
| `GET` | `/v1/ingestion/runs` | risk and ingestion | List ingestion runs | 200, 403, 422 |
| `GET` | `/v1/documents/search` | risk and ingestion | Semantic search over ingested documents (pgvector cosine) | 200, 403, 422 |
| `POST` | `/v1/impact-assessments` | impact | Propagate disruption downstream (bounded CTE) | 200, 403, 422 |
| `GET` | `/v1/impact-assessments/{impact_id}` | impact | Get a stored impact assessment | 200, 403, 422 |
| `GET` | `/v1/products/{product_key}/dependency-paths` | impact | Upstream dependency paths for a product | 200, 403, 422 |
| `POST` | `/v1/scenarios` | scenarios | Run a what-if supplier scenario | 200, 403, 422 |
| `GET` | `/v1/scenarios/{scenario_id}` | scenarios | Get a stored scenario | 200, 403, 422 |
| `POST` | `/v1/mitigations` | procurement | Create a mitigation proposal (no external effect) | 200, 403, 422 |
| `GET` | `/v1/mitigations` | procurement | List mitigation proposals (paginated) | 200, 403, 422 |
| `GET` | `/v1/mitigations/{proposal_id}` | procurement | Get a mitigation proposal | 200, 403, 422 |
| `POST` | `/v1/approvals` | procurement | Request approval for a proposed mitigation | 200, 403, 422 |
| `GET` | `/v1/approvals` | procurement | List approvals | 200, 403, 422 |
| `POST` | `/v1/approvals/{approval_id}/decision` | procurement | Approve or reject (procurement_manager, not the requester) | 200, 403, 422 |
| `POST` | `/v1/mitigations/{proposal_id}/submit` | procurement | Submit an approved mitigation to the ERP (idempotent) | 200, 403, 422 |
| `POST` | `/v1/mitigations/{proposal_id}/reconcile` | procurement | Resolve an unknown outcome against the ERP record | 200, 403, 422 |
| `POST` | `/v1/workflows/runs` | workflows | Start the primary workflow for a risk event | 200, 403, 422 |
| `GET` | `/v1/workflows/runs` | workflows | List workflow runs (paginated) | 200, 403, 422 |
| `GET` | `/v1/workflows/runs/{run_id}` | workflows | Get a run with its transition history | 200, 403, 422 |
| `POST` | `/v1/workflows/runs/{run_id}/cancel` | workflows | Cancel a run that is queued, running or awaiting review | 200, 403, 422 |
| `POST` | `/v1/workflows/runs/{run_id}/resume` | workflows | Complete a run awaiting review. Idempotent: a completed run is returned unchanged; no node re-runs and no ERP call happens | 200, 403, 404, 409 |
| `GET` | `/v1/audit-events` | audit | List audit events (paginated, newest first) | 200, 403, 422 |

## Request and response schemas

Schemas are defined in `backend/app/domain/schemas.py` and the routers; the complete JSON Schema is at `/openapi.json`.

### Example: impact assessment

```bash
TOKEN=$(curl -s -X POST http://localhost:8042/v1/auth/dev-token -H 'content-type: application/json' \
  -d '{"subject":"analyst@acme.example","tenant":"acme-manufacturing","role":"analyst"}' | python3 -c 'import sys,json;print(json.load(sys.stdin)["access_token"])')
curl -s -X POST http://localhost:8042/v1/impact-assessments -H "authorization: Bearer $TOKEN" -H 'content-type: application/json' \
  -d '{"origin_node_id":"<supplier node id from GET /v1/graph/snapshots/{id}>","max_depth":5}'
```

### Example: approval-gated submit

```bash
curl -s -X POST http://localhost:8042/v1/mitigations/$PID/submit -H "authorization: Bearer $PM_TOKEN" \
  -H 'Idempotency-Key: submit-20261225-0001' -H "X-Approval-Id: $APPROVAL_ID" -H "X-Approval-Token: $APPROVAL_TOKEN"
```

## MCP tools

The MCP server (`http://localhost:9042/mcp`, streamable HTTP) exposes these allowlisted tools. Each delegates to the same registry as the API (`backend/app/tools/registry.py`), so schema validation, policy and audit apply.

| MCP tool | Registry tool | Side effect | Notes |
|---|---|---|---|
| `graph_snapshot` | `graph.snapshot` | read | latest snapshot if id omitted |
| `entity_resolve` | `entity.resolve` | read | confidence-scored candidates |
| `dependency_paths` | `graph.dependency_paths` | read | bounded upstream paths |
| `risk_list` | `risk.list` | read | recent risk events |
| `impact_assess` | `impact.assess` | local write | persists assessment; no external effect |
| `mitigation_propose` | `mitigation.propose` | local write | proposal only |
| `approval_request` | `approval.request` | local write | approvers decide in the API |
| `mitigation_submit` | `mitigation.submit` | **external mutation** | requires single-use approval token, Idempotency-Key, procurement_manager |

