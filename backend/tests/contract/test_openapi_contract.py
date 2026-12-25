"""Contract: the OpenAPI document is generated, exposes every documented resource, and matches the committed snapshot
of paths and methods. Regenerate with: python -m tests.contract.snapshot (only for intentional API changes)."""
import json
from pathlib import Path

from app.main import app

SNAPSHOT = Path(__file__).with_name("openapi_paths.json")
REQUIRED = {
    ("post", "/v1/graph/imports"), ("get", "/v1/graph/snapshots/{snapshot_id}"),
    ("post", "/v1/entities/resolve"), ("post", "/v1/risk-events"), ("post", "/v1/impact-assessments"),
    ("post", "/v1/scenarios"), ("get", "/v1/products/{product_key}/dependency-paths"),
    ("post", "/v1/mitigations/{proposal_id}/submit"), ("post", "/v1/mitigations/{proposal_id}/reconcile"),
    ("post", "/v1/approvals/{approval_id}/decision"), ("post", "/v1/workflows/runs"), ("get", "/v1/audit-events"),
    ("post", "/v1/auth/dev-token"), ("get", "/readyz"), ("get", "/healthz"),
}


def _pairs(doc):
    return sorted([(m, p) for p, ops in doc["paths"].items() for m in ops if m in {"get", "post", "put", "patch", "delete"}])


def test_openapi_has_required_endpoints_and_problem_responses():
    doc = app.openapi()
    pairs = set(_pairs(doc))
    assert REQUIRED <= pairs, REQUIRED - pairs
    submit = doc["paths"]["/v1/mitigations/{proposal_id}/submit"]["post"]
    assert {"400", "401", "403", "404", "409", "422"} <= set(submit["responses"])
    assert doc["info"]["title"].startswith("Supply Chain")


def test_openapi_matches_committed_snapshot():
    snap = json.loads(SNAPSHOT.read_text())
    assert _pairs(app.openapi()) == [tuple(x) for x in snap], "API surface changed; update snapshot intentionally"
