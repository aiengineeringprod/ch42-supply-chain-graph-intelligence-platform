"""Resume endpoint for runs that stop at awaiting_review: completes the run, is idempotent, refuses other states."""
import uuid

from tests.conftest import ACME, bearer, make_token, risk_id_by_title


async def _awaiting_run(client, analyst):
    risk = await risk_id_by_title(client, analyst, "Fire notice")
    run = (await client.post("/v1/workflows/runs", headers=bearer(analyst), json={"risk_event_id": risk})).json()
    assert run["status"] == "awaiting_review"
    return run


async def test_resume_completes_awaiting_run_and_is_idempotent(client):
    analyst = await make_token(client, "analyst", ACME, subject=f"resume-{uuid.uuid4().hex[:6]}@test.example")
    run = await _awaiting_run(client, analyst)
    first = await client.post(f"/v1/workflows/runs/{run['id']}/resume", headers=bearer(analyst))
    assert first.status_code == 200 and first.json()["status"] == "completed"
    second = await client.post(f"/v1/workflows/runs/{run['id']}/resume", headers=bearer(analyst))
    assert second.status_code == 200 and second.json()["status"] == "completed"
    detail = (await client.get(f"/v1/workflows/runs/{run['id']}", headers=bearer(analyst))).json()
    resumes = [t for t in detail["transitions"] if t["to"] == "completed"]
    assert len(resumes) == 1  # the replay added no transition


async def test_resume_of_completed_run_twice_keeps_single_transition(client):
    analyst = await make_token(client, "analyst", ACME, subject=f"resume2-{uuid.uuid4().hex[:6]}@test.example")
    run = await _awaiting_run(client, analyst)
    await client.post(f"/v1/workflows/runs/{run['id']}/resume", headers=bearer(analyst))
    again = (await client.post(f"/v1/workflows/runs/{run['id']}/resume", headers=bearer(analyst))).json()
    assert again["version"] == (await client.get(f"/v1/workflows/runs/{run['id']}", headers=bearer(analyst))).json()["version"]


async def test_resume_requires_auth_and_policy(client):
    unknown = await client.post(f"/v1/workflows/runs/{uuid.uuid4()}/resume")
    assert unknown.status_code == 401
    viewer = await make_token(client, "viewer", ACME)
    assert (await client.post(f"/v1/workflows/runs/{uuid.uuid4()}/resume", headers=bearer(viewer))).status_code == 403


async def test_resume_unknown_run_is_not_found(client):
    analyst = await make_token(client, "analyst", ACME)
    assert (await client.post(f"/v1/workflows/runs/{uuid.uuid4()}/resume", headers=bearer(analyst))).status_code == 404


async def test_resume_cancelled_run_is_conflict(client):
    analyst = await make_token(client, "analyst", ACME, subject=f"resume3-{uuid.uuid4().hex[:6]}@test.example")
    run = await _awaiting_run(client, analyst)
    assert (await client.post(f"/v1/workflows/runs/{run['id']}/cancel", headers=bearer(analyst))).status_code == 200
    assert (await client.post(f"/v1/workflows/runs/{run['id']}/resume", headers=bearer(analyst))).status_code == 409


async def test_risk_list_carries_linked_nodes_for_the_ui(client):
    """Regression: the Risk page reads linked_nodes.length on every list row; the list must always provide it."""
    analyst = await make_token(client, "analyst", ACME)
    items = (await client.get("/v1/risk-events?limit=100", headers=bearer(analyst))).json()["items"]
    assert items, "seed data provides risk events"
    for item in items:
        assert isinstance(item["linked_nodes"], list)
        for node in item["linked_nodes"]:
            assert {"node_id", "key", "kind", "name", "confidence", "match_status", "evidence_ref"} <= set(node)
