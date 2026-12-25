"""Failure injection: ERP timeout after write (unknown outcome), reconcile without blind retry, duplicate delivery,
permanent rejection, database outage on readiness, and read-only adapter refusal."""
import uuid

import pytest
from app.services.erp_adapter import ErpSandboxAdapter, PermanentAdapterError

from tests.conftest import ACME, bearer, make_token, node_ids


async def _approved_proposal(client, tag: str, target="component:CMP-102", units=7):
    pm = await make_token(client, "procurement_manager", ACME, subject=f"pm-{tag}@test.example")
    an = await make_token(client, "analyst", ACME, subject=f"an-{tag}@test.example")
    nodes = await node_ids(client, pm)
    prop = (await client.post("/v1/mitigations", headers=bearer(an), json={
        "action_type": "reroute_supply", "target_node_id": nodes[target],
        "params": {"from_supplier": "SUP-005", "to_supplier": "SUP-008", "units": units}})).json()
    appr = (await client.post("/v1/approvals", headers=bearer(an),
                              json={"proposal_id": prop["id"], "reason": "failure test"})).json()
    tok = (await client.post(f"/v1/approvals/{appr['id']}/decision", headers=bearer(pm),
                             json={"decision": "approve", "reason": "approved for test"})).json()["approval_token"]
    return pm, prop["id"], appr["id"], tok


async def test_timeout_after_write_is_unknown_outcome_and_reconciles(client, monkeypatch):
    tag = uuid.uuid4().hex[:8]
    pm, pid, aid, tok = await _approved_proposal(client, tag, units=7)
    key = f"key-timeout-{tag}"
    monkeypatch.setenv("ERP_FAULT_MODE", "timeout_after_write")
    monkeypatch.setenv("ERP_TIMEOUT_SECONDS", "0.3")
    r = await client.post(f"/v1/mitigations/{pid}/submit", headers={**bearer(pm), "Idempotency-Key": key,
                                                                   "X-Approval-Id": aid, "X-Approval-Token": tok})
    assert r.status_code == 202 and r.json()["status"] == "unknown_outcome"
    # Same request again must not execute again; it replays the recorded unknown outcome.
    again = await client.post(f"/v1/mitigations/{pid}/submit", headers={**bearer(pm), "Idempotency-Key": key,
                                                                       "X-Approval-Id": aid, "X-Approval-Token": tok})
    assert again.status_code == 202 and again.json().get("idempotent_replay") is True
    monkeypatch.setenv("ERP_FAULT_MODE", "none")
    rec = await client.post(f"/v1/mitigations/{pid}/reconcile", headers=bearer(pm))
    assert rec.status_code == 200 and rec.json()["status"] == "succeeded"
    assert rec.json()["external_ref"].startswith("SIM-PO-")
    assert (await client.get(f"/v1/mitigations/{pid}", headers=bearer(pm))).json()["status"] == "succeeded"


async def test_reconcile_rejects_non_unknown_outcome(client):
    pm, pid, _aid, _tok = await _approved_proposal(client, uuid.uuid4().hex[:8], units=8)
    assert (await client.post(f"/v1/mitigations/{pid}/reconcile", headers=bearer(pm))).status_code == 409


async def test_duplicate_delivery_with_same_key_is_not_executed_twice(client):
    pm, pid, aid, tok = await _approved_proposal(client, uuid.uuid4().hex[:8], units=9)
    h = {**bearer(pm), "Idempotency-Key": f"key-dup-{uuid.uuid4().hex[:8]}", "X-Approval-Id": aid, "X-Approval-Token": tok}
    first = await client.post(f"/v1/mitigations/{pid}/submit", headers=h)
    second = await client.post(f"/v1/mitigations/{pid}/submit", headers=h)
    assert first.status_code == 200 and second.status_code == 200
    assert first.json()["external_ref"] == second.json()["external_ref"]
    assert second.json()["idempotent_replay"] is True


async def test_permanent_rejection_marks_failed(client, monkeypatch):
    pm, pid, aid, tok = await _approved_proposal(client, uuid.uuid4().hex[:8], units=10)
    monkeypatch.setenv("ERP_FAULT_MODE", "permanent")
    r = await client.post(f"/v1/mitigations/{pid}/submit", headers={
        **bearer(pm), "Idempotency-Key": f"key-perm-{uuid.uuid4().hex[:6]}", "X-Approval-Id": aid, "X-Approval-Token": tok})
    monkeypatch.setenv("ERP_FAULT_MODE", "none")
    assert r.status_code == 422 and r.json()["status"] == "failed"


async def test_database_outage_reports_not_ready(monkeypatch):
    from app.db import session as sess

    def broken():
        raise RuntimeError("database unreachable")
    monkeypatch.setattr(sess, "get_sessionmaker", broken)
    assert await sess.check_database() is False


async def test_read_only_adapter_refuses_writes():
    adapter = ErpSandboxAdapter(session=None, tenant_id=uuid.uuid4(), write_mode="disabled")
    with pytest.raises(PermanentAdapterError):
        await adapter.submit("key-readonly-01", {})
