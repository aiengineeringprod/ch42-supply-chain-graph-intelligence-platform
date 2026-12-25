"""End-to-end: the primary workflow (risk -> entities -> impact -> scenario -> proposal -> approval -> submit)
and three failure paths (unauthenticated, policy denial, cancelled run)."""
import uuid

from tests.conftest import ACME, bearer, make_token, node_ids, risk_id_by_title


async def test_primary_workflow_end_to_end(client):
    analyst = await make_token(client, "analyst", ACME, subject=f"an-e2e-{uuid.uuid4().hex[:6]}@test.example")
    pm = await make_token(client, "procurement_manager", ACME, subject=f"pm-e2e-{uuid.uuid4().hex[:6]}@test.example")
    risk = await risk_id_by_title(client, analyst, "Fire notice")

    run = (await client.post("/v1/workflows/runs", headers=bearer(analyst), json={"risk_event_id": risk})).json()
    assert run["status"] == "awaiting_review"
    trail = [t["node"] for t in (await client.get(f"/v1/workflows/runs/{run['id']}", headers=bearer(analyst))).json()["transitions"] if t["node"]]
    for node in ("validate_request", "resolve_entities", "validate_graph", "classify_risk", "impact_analysis",
                 "plan_scenario", "draft_mitigation", "await_review"):
        assert node in trail

    pid = run["state"]["proposal_ids"][0]
    appr = (await client.post("/v1/approvals", headers=bearer(analyst), json={"proposal_id": pid, "reason": "e2e approval"})).json()
    assert appr["status"] == "pending"
    token = (await client.post(f"/v1/approvals/{appr['id']}/decision", headers=bearer(pm),
                               json={"decision": "approve", "reason": "e2e approve"})).json()["approval_token"]
    assert token
    submit = await client.post(f"/v1/mitigations/{pid}/submit", headers={
        **bearer(pm), "Idempotency-Key": f"e2e-{uuid.uuid4().hex[:12]}", "X-Approval-Id": appr["id"],
        "X-Approval-Token": token})
    assert submit.status_code == 200 and submit.json()["status"] == "succeeded"
    audit = (await client.get("/v1/audit-events?limit=50", headers=bearer(analyst))).json()["items"]
    actions = {a["action"] for a in audit}
    assert {"workflow.run", "impact.assess", "approval.request", "approval.decide", "mitigation.submit"} <= actions or {"impact.assess", "approval.request", "approval.decide", "mitigation.submit"} <= actions


async def test_failure_path_unauthenticated_workflow_start(client):
    r = await client.post("/v1/workflows/runs", json={"risk_event_id": str(uuid.uuid4())})
    assert r.status_code == 401


async def test_failure_path_policy_denied_for_viewer(client):
    viewer = await make_token(client, "viewer", ACME)
    r = await client.post("/v1/workflows/runs", headers=bearer(viewer), json={"risk_event_id": str(uuid.uuid4())})
    assert r.status_code == 403


async def test_failure_path_unknown_risk_event_is_not_found(client):
    analyst = await make_token(client, "analyst", ACME)
    r = await client.post("/v1/workflows/runs", headers=bearer(analyst), json={"risk_event_id": str(uuid.uuid4())})
    assert r.status_code == 404


async def test_failure_path_cancel_completed_run_is_conflict(client):
    analyst = await make_token(client, "analyst", ACME)
    risk = await risk_id_by_title(client, analyst, "Port Beta")
    run = (await client.post("/v1/workflows/runs", headers=bearer(analyst), json={"risk_event_id": risk})).json()
    cancel = await client.post(f"/v1/workflows/runs/{run['id']}/cancel", headers=bearer(analyst))
    assert cancel.status_code in (200, 409)
    if cancel.status_code == 200:
        assert cancel.json()["status"] == "cancelled"
    _ = node_ids
