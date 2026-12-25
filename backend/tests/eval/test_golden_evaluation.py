"""Evaluation against versioned golden cases (golden_cases.json, deterministic seed data). Prints metrics and
asserts minimum quality bars. Metrics are recorded in docs/test-report.md."""
import json
from pathlib import Path

from tests.conftest import ACME, bearer, make_token, node_ids

GOLDEN = Path(__file__).with_name("golden_cases.json")


async def test_entity_resolution_golden(client):
    cases = json.loads(GOLDEN.read_text())["entity_resolution"]
    token = await make_token(client, "analyst", ACME)
    hits = top1 = 0
    for case in cases:
        out = (await client.post("/v1/entities/resolve", headers=bearer(token),
                                 json={"text": case["query"], "limit": 3})).json()
        keys = [f"{c['kind']}:{c['key']}" for c in out["candidates"]]
        hits += case["expected"] in keys
        top1 += keys[:1] == [case["expected"]]
    print(f"\nEVAL entity_resolution recall@3={hits / len(cases):.3f} top1={top1 / len(cases):.3f} n={len(cases)}")
    assert hits / len(cases) >= 0.8


async def test_impact_golden_known_dependency_paths(client):
    cases = json.loads(GOLDEN.read_text())["impact"]
    token = await make_token(client, "analyst", ACME)
    nodes = await node_ids(client, token)
    tp = fp = fn = exact = 0
    for case in cases:
        out = (await client.post("/v1/impact-assessments", headers=bearer(token),
                                 json={"origin_node_id": nodes[case["origin"]], "max_depth": 5})).json()["result"]
        got = set(out["affected_products"]) | set(out["affected_orders"])
        want = set(case["products"]) | set(case["orders"])
        tp += len(got & want)
        fp += len(got - want)
        fn += len(want - got)
        exact += got == want
    precision = tp / (tp + fp) if tp + fp else 0.0
    recall = tp / (tp + fn) if tp + fn else 0.0
    print(f"\nEVAL impact precision={precision:.3f} recall={recall:.3f} exact_match={exact}/{len(cases)}")
    assert precision == 1.0 and recall == 1.0


async def test_scenario_feasibility_golden(client):
    token = await make_token(client, "procurement_manager", ACME)
    nodes = await node_ids(client, token)
    out = (await client.post("/v1/scenarios", headers=bearer(token), json={
        "component_node_id": nodes["component:CMP-100"], "disrupted_supplier_node_id": nodes["supplier:SUP-001"],
        "required_units": 300, "max_lead_time_days": 30})).json()
    print(f"\nEVAL scenario recommended={out['result']['recommended_supplier_key']} feasible={out['feasible']}")
    assert out["result"]["recommended_supplier_key"] == "SUP-002"
