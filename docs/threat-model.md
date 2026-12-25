# Threat model (STRIDE)

Scope: the local docker compose stack with synthetic fixtures, plus the Azure reference in `deploy/azure` (not deployed). Each row maps a threat to the control in code and the test that exercises it.

| STRIDE | Threat in this system | Control (where) | Test |
|---|---|---|---|
| Spoofing | Forged or expired bearer token; token from another issuer | JWT validation with issuer, audience, exp, required claims (`app/core/auth.py`); HS256 only in dev, OIDC/JWKS in production | `tests/security/test_api_security.py::test_missing_or_bad_token_is_401` |
| Spoofing | Demo issuer used in production | `AUTH_MODE=dev` and the dev-token route are refused when `APP_ENV=production` (`app/core/config.py`) | `tests/unit/test_domain.py::test_production_refuses_dev_issuer_and_fault_injection` |
| Tampering | Edit of a graph edge without trace | Corrections write `graph_edge_revisions` with before/after values and a reason; each correction is audited | `tests/integration/test_db_integration.py` (snapshot diff); `graph_service.correct_edge` |
| Tampering | Audit trail rewritten | `audit_events` has a `BEFORE UPDATE OR DELETE` trigger that raises (`alembic/versions/0001_initial_schema.py`) | `tests/integration/test_db_integration.py::test_audit_table_is_append_only_at_the_database` |
| Tampering | Proposal changed after approval | Approval stores `action_hash` over tenant, proposal, action, target, params and requester; submit recomputes it and returns 409 on mismatch | `tests/security/test_api_security.py::test_approval_token_is_bound_to_one_proposal_and_single_use` |
| Repudiation | Who approved and who submitted | Every decision and submit writes an audit row with actor, decision, outcome, approval id, trace id and correlation id | `tests/e2e/test_primary_workflow.py::test_primary_workflow_end_to_end` |
| Information disclosure | Cross-tenant read of suppliers or orders | Every repository query filters `tenant_id`; cross-tenant ids return 404 | `tests/security/test_api_security.py::test_cross_tenant_access_returns_404`; `tests/integration/test_db_integration.py::test_repositories_never_return_other_tenant_rows` |
| Information disclosure | Commercial pricing exposed to analysts | Unit prices are returned only when policy `price.read` allows (procurement manager); the scenario planner drops them otherwise | `tests/security/test_api_security.py::test_viewer_scenario_is_forbidden_and_price_is_restricted_for_others` |
| Information disclosure | Secrets or stack traces in logs or responses | JSON log redaction for sensitive keys and bearer tokens; RFC 9457 errors never include internals | `tests/unit/test_domain.py::test_log_redaction_masks_sensitive_keys_and_bearer_tokens`; `test_problem_responses_do_not_leak_internals` |
| Denial of service | Unbounded graph traversal | Depth cap 1 to 6, row cap, cycle check, per-node and per-tool timeouts | `tests/integration/test_db_integration.py::test_traversal_is_bounded_and_respects_validity_interval` |
| Denial of service | Request flooding | Sliding-window rate limit per token suffix or client address (in-process, 429 problem response); not distributed | `app/core/middleware.py` (no dedicated test in this release; see build log) |
| Elevation of privilege | Viewer or analyst submits to ERP | Policy in code (`app/core/policy.py`), enforced in service and tool layers, not only in routes; default deny for unknown actions | `tests/security/test_api_security.py::test_analyst_cannot_submit_or_approve`; `tests/unit/test_domain.py::test_policy_denies_unknown_actions_and_viewer_mutations` |
| Elevation of privilege | Requester approves own request | Separation of duties: `approval.decide` requires the approver to differ from the requester | `tests/security/test_api_security.py::test_requester_cannot_approve_own_request` |
| Elevation of privilege | Approval token reused or used for another proposal | Token stored as hash; approval bound to proposal; single-use via atomic `UPDATE ... WHERE status='approved'` | `test_approval_token_is_bound_to_one_proposal_and_single_use` |
| Unsafe agency | LLM output authorises or executes an action | LLM text is advisory; the Procurement Action Agent only drafts proposals; no code is generated or executed | `tests/unit/test_agents.py::test_procurement_agent_only_drafts_and_never_executes` |
| Unsafe agency | Prompt injection in a supplier notice | Event text wrapped in `<untrusted_content>` delimiters with spoofed markers removed; instruction-like text is flagged and ignored; the proposal stays `proposed` | `tests/unit/test_agents.py::test_risk_signal_flags_injection_and_ignores_it`; `tests/security/test_api_security.py::test_prompt_injection_in_supplier_notice_is_flagged_and_cannot_approve` |
| Unsafe agency | Tool outside the allowlist or malformed input | Registry allowlist; Pydantic schemas with `extra=forbid`; MCP tools delegate to the same registry | `tests/unit/test_registry_and_schemas.py`; `mcp_server/tests/test_mcp_contract.py` |
| Unsafe agency | Blind retry of a mutation after timeout | Timeout becomes `unknown_outcome` (202); replays return the recorded outcome; only reconciliation resolves it | `tests/failure/test_failure_injection.py::test_timeout_after_write_is_unknown_outcome_and_reconciles` |
| Unsafe agency | Real ERP written from the demo | `ERP_WRITE_MODE=sandbox` writes only to `erp_sandbox_records`; production refuses anything but `disabled` | `tests/failure/test_failure_injection.py::test_read_only_adapter_refuses_writes`; `tests/unit/test_domain.py` (production config) |

## Residual risks and gaps (honest list)

- The dev issuer uses a shared HS256 secret in the compose file. It is for demonstration only. Production must use OIDC (`AUTH_MODE=oidc`), which is implemented but not exercised against a real identity provider.
- PostgreSQL row-level security is not enabled. Tenant isolation is enforced in repositories and tested, but a future query that forgets the tenant filter would not be stopped by the database.
- The audit append-only trigger is enforced for every database role in the local stack. The Azure template does not yet split application and migration roles.
- The rate limiter is in-process, so it does not protect across replicas.
- MCP identity is a single service token (`MCP_ACCESS_TOKEN`, or a minted dev token in dev mode). Per-user MCP authorisation is not implemented.
- No penetration test, dependency vulnerability gate beyond the frontend `npm audit` run recorded by its build, or SBOM was produced in this pass.
