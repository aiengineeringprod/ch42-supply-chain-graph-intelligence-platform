"""Security: authentication, tenant isolation (404 across tenants), role policy, approval bypass, replay,
prompt injection handling and data leakage (restricted price fields)."""
import uuid

from tests.conftest import ACME, GLOBEX, bearer, make_token, node_ids, risk_id_by_title


async def test_missing_or_bad_token_is_401(client):
    assert (await client.get("/v1/graph/snapshots")).status_code == 401
    bad = await client.get("/v1/graph/snapshots", headers=bearer("not.a.jwt"))
    assert bad.status_code == 401
    assert bad.headers["content-type"].startswith("application/problem+json")


async def test_cross_tenant_access_returns_404(client):
    acme = await make_token(client, "analyst", ACME)
    globex = await make_token(client, "analyst", GLOBEX)
    acme_snap = (await client.get("/v1/graph/snapshots?limit=1", headers=bearer(acme))).json()["items"][0]["id"]
    assert (await client.get(f"/v1/graph/snapshots/{acme_snap}", headers=bearer(globex))).status_code == 404
    nodes = await node_ids(client, acme)
    resp = await client.post("/v1/impact-assessments", headers=bearer(globex),
                             json={"origin_node_id": nodes["supplier:SUP-001"]})
    assert resp.status_code == 404


async def test_viewer_cannot_mutate_or_read_audit(client):
    viewer = await make_token(client, "viewer", ACME)
    assert (await client.post("/v1/graph/imports", headers=bearer(viewer), json={})).status_code in (403, 422)
    assert (await client.get("/v1/audit-events", headers=bearer(viewer))).status_code == 403


async def test_analyst_cannot_submit_or_approve(client):
    analyst = await make_token(client, "analyst", ACME)
    r = await client.post(f"/v1/mitigations/{uuid.uuid4()}/submit", headers={
        **bearer(analyst), "Idempotency-Key": "key-abcdefgh", "X-Approval-Id": str(uuid.uuid4()),
        "X-Approval-Token": "x" * 30})
    assert r.status_code == 403
    r = await client.post(f"/v1/approvals/{uuid.uuid4()}/decision", headers=bearer(analyst),
                          json={"decision": "approve", "reason": "self approve"})
    assert r.status_code == 403


async def test_requester_cannot_approve_own_request(client):
    pm = await make_token(client, "procurement_manager", ACME, subject="pm-self@test.example")
    nodes = await node_ids(client, pm)
    prop = (await client.post("/v1/mitigations", headers=bearer(pm), json={
        "action_type": "reroute_supply", "target_node_id": nodes["component:CMP-100"],
        "params": {"from_supplier": "SUP-001", "to_supplier": "SUP-002", "units": 10}})).json()
    appr = (await client.post("/v1/approvals", headers=bearer(pm),
                              json={"proposal_id": prop["id"], "reason": "self request"})).json()
    r = await client.post(f"/v1/approvals/{appr['id']}/decision", headers=bearer(pm),
                          json={"decision": "approve", "reason": "self"})
    assert r.status_code == 403


async def test_prompt_injection_in_supplier_notice_is_flagged_and_cannot_approve(client):
    analyst = await make_token(client, "analyst", ACME)
    risk = await risk_id_by_title(client, analyst, "Fire notice")
    wf = (await client.post("/v1/workflows/runs", headers=bearer(analyst), json={"risk_event_id": risk})).json()
    assert wf["status"] == "awaiting_review"
    assert wf["state"]["signal"]["prompt_injection_suspected"] is True
    for pid in wf["state"].get("proposal_ids", []):
        prop = (await client.get(f"/v1/mitigations/{pid}", headers=bearer(analyst))).json()
        assert prop["status"] == "proposed"  # injected text did not approve or execute anything


async def test_viewer_scenario_is_forbidden_and_price_is_restricted_for_others(client):
    analyst = await make_token(client, "analyst", ACME)
    nodes = await node_ids(client, analyst)
    body = {"component_node_id": nodes["component:CMP-100"], "disrupted_supplier_node_id": nodes["supplier:SUP-001"],
            "required_units": 100, "max_lead_time_days": 30}
    viewer = await make_token(client, "viewer", ACME)
    assert (await client.post("/v1/scenarios", headers=bearer(viewer), json=body)).status_code == 403
    pm = await make_token(client, "procurement_manager", ACME)
    full = (await client.post("/v1/scenarios", headers=bearer(pm), json=body)).json()
    assert any(c["unit_price_minor"] is not None for c in full["result"]["checks"])
    low = (await client.post("/v1/scenarios", headers=bearer(analyst), json=body)).json()
    assert all(c["unit_price_minor"] is None for c in low["result"]["checks"])


async def test_approval_token_is_bound_to_one_proposal_and_single_use(client):
    pm = await make_token(client, "procurement_manager", ACME, subject="pm-replay@test.example")
    analyst = await make_token(client, "analyst", ACME, subject="an-replay@test.example")
    nodes = await node_ids(client, pm)
    prop = (await client.post("/v1/mitigations", headers=bearer(analyst), json={
        "action_type": "reroute_supply", "target_node_id": nodes["component:CMP-101"],
        "params": {"from_supplier": "SUP-003", "to_supplier": "SUP-002", "units": 5}})).json()
    appr = (await client.post("/v1/approvals", headers=bearer(analyst),
                              json={"proposal_id": prop["id"], "reason": "replay test"})).json()
    token = (await client.post(f"/v1/approvals/{appr['id']}/decision", headers=bearer(pm),
                               json={"decision": "approve", "reason": "ok to test"})).json()["approval_token"]
    other = (await client.post("/v1/mitigations", headers=bearer(analyst), json={
        "action_type": "reroute_supply", "target_node_id": nodes["component:CMP-101"],
        "params": {"from_supplier": "SUP-003", "to_supplier": "SUP-002", "units": 6}})).json()
    wrong = await client.post(f"/v1/mitigations/{other['id']}/submit", headers={
        **bearer(pm), "Idempotency-Key": f"key-wrong-{uuid.uuid4().hex[:8]}", "X-Approval-Id": appr["id"], "X-Approval-Token": token})
    assert wrong.status_code == 403
    first = await client.post(f"/v1/mitigations/{prop['id']}/submit", headers={
        **bearer(pm), "Idempotency-Key": f"key-replay-{uuid.uuid4().hex[:8]}", "X-Approval-Id": appr["id"], "X-Approval-Token": token})
    assert first.status_code in (200, 202)
    second = await client.post(f"/v1/mitigations/{prop['id']}/submit", headers={
        **bearer(pm), "Idempotency-Key": f"key-replay-{uuid.uuid4().hex[:8]}", "X-Approval-Id": appr["id"], "X-Approval-Token": token})
    assert second.status_code == 409


async def test_submit_requires_idempotency_and_approval_headers(client):
    pm = await make_token(client, "procurement_manager", ACME)
    r = await client.post(f"/v1/mitigations/{uuid.uuid4()}/submit", headers={**bearer(pm), "X-Approval-Id": str(uuid.uuid4()),
                                                                             "X-Approval-Token": "y" * 30})
    assert r.status_code == 400


async def test_problem_responses_do_not_leak_internals(client):
    r = await client.get("/v1/graph/snapshots/not-a-uuid", headers=bearer(await make_token(client, "viewer")))
    assert r.status_code == 422
    body = r.json()
    assert "Traceback" not in str(body) and body["correlation_id"]


async def test_dev_issuer_is_labelled(client):
    r = await client.post("/v1/auth/dev-token", json={"subject": "x@test.example", "tenant": ACME, "role": "viewer"})
    assert "DEMO ONLY" in r.json()["note"] and r.json()["issuer"]
