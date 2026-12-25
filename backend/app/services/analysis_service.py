"""Impact propagation, dependency paths and what-if scenarios. Traversal is bounded (depth and row caps)."""
from __future__ import annotations

import uuid
from datetime import UTC, datetime

from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.impact_analysis_agent import PathStep, analyze
from app.agents.scenario_planner_agent import Candidate, plan
from app.core.config import get_settings
from app.core.errors import NotFound, Unprocessable
from app.core.policy import BuiltinPolicyEngine, Principal
from app.db import models as m
from app.db.repositories import GraphRepo, ImpactRepo, RiskRepo, ScenarioRepo
from app.domain.schemas import ImpactIn, ScenarioIn
from app.services.audit import record
from app.services.common import require


def _now() -> datetime:
    return datetime.now(UTC)


async def _latest_snapshot(repo: GraphRepo):
    snap = await repo.latest_snapshot()
    if snap is None:
        raise NotFound("no graph snapshot imported for this tenant")
    return snap


async def _step_map(repo: GraphRepo, rows: list[dict], origin: m.GraphNode) -> dict[str, PathStep]:
    ids = {origin.id}
    for r in rows:
        ids.update(r["path"])
    nodes = await repo.nodes_by_ids(list(ids))
    steps = {str(origin.id): PathStep(node_id=str(origin.id), kind=origin.kind, key=origin.external_key, name=origin.name)}
    for nid, n in nodes.items():
        steps[str(nid)] = PathStep(node_id=str(nid), kind=n.kind, key=n.external_key, name=n.name)
    return steps


async def run_impact(session: AsyncSession, principal: Principal, payload: ImpactIn, correlation_id: str):
    tenant = uuid.UUID(principal.tenant_id)
    repo = GraphRepo(session, tenant)
    snap = await _latest_snapshot(repo)
    if payload.origin_node_id is not None:
        origin = require(await repo.get_node(payload.origin_node_id), "origin node")
        risk_id = None
    elif payload.risk_event_id is not None:
        risk = require(await RiskRepo(session, tenant).get_risk_event(payload.risk_event_id), "risk event")
        links = sorted(await RiskRepo(session, tenant).links_for(risk.id), key=lambda l: -l.confidence)
        if not links:
            raise Unprocessable("risk event has no linked graph entity; link it before impact analysis")
        origin = require(await repo.get_node(links[0].node_id), "origin node")
        risk_id = risk.id
    else:
        raise Unprocessable("provide origin_node_id or risk_event_id")
    as_of = payload.as_of or _now()
    rows = await repo.traverse(snap.id, origin.id, downstream=True, max_depth=payload.max_depth, as_of=as_of,
                               max_rows=get_settings().max_traversal_rows)
    steps = await _step_map(repo, rows, origin)
    edges = {str(e.id): e for e in await repo.edges_for_snapshot(snap.id)}
    edge_types, edge_status = {}, {}
    for r in rows:
        key = ",".join(str(e) for e in r["edge_path"])
        edge_types[key] = [edges[str(e)].edge_type for e in r["edge_path"] if str(e) in edges]
        edge_status[key] = list(r["status_path"])
    result = analyze(steps[str(origin.id)], rows, steps, edge_types, edge_status)
    assessment = await ImpactRepo(session, tenant).add(
        snapshot_id=snap.id, origin_node_id=origin.id, risk_event_id=risk_id,
        result=result.model_dump(mode="json"), confidence=result.confidence, created_by=principal.subject)
    await record(session, principal, tenant_id=tenant, action="impact.assess", resource_type="impact_assessment",
                 resource_id=assessment.id, decision="allow", outcome="succeeded", correlation_id=correlation_id,
                 details={"origin": origin.external_key, "blast_radius": result.blast_radius})
    return assessment, result


async def dependency_paths(session: AsyncSession, principal: Principal, product_key: str, max_depth: int = 6) -> dict:
    """Upstream paths from a product to its suppliers, facilities and ports (multi-tier, bounded)."""
    tenant = uuid.UUID(principal.tenant_id)
    repo = GraphRepo(session, tenant)
    snap = await _latest_snapshot(repo)
    product = await repo.node_by_key("product", product_key)
    if product is None:
        raise NotFound("product not found")
    rows = await repo.traverse(snap.id, product.id, downstream=False, max_depth=max_depth, as_of=_now(),
                               max_rows=get_settings().max_traversal_rows)
    steps = await _step_map(repo, rows, product)
    edges = {str(e.id): e for e in await repo.edges_for_snapshot(snap.id)}
    paths = []
    for r in rows:
        if r["depth"] < 2:
            continue
        ordered = [steps[str(n)] for n in reversed(r["path"]) if str(n) in steps]
        paths.append({
            "terminal": {"kind": steps[str(r["path"][-1])].kind, "key": steps[str(r["path"][-1])].key},
            "depth": r["depth"], "confidence": round(r["confidence"], 4),
            "inferred": "inferred" in r["status_path"],
            "steps": [s.model_dump() for s in ordered],
            "edge_types": [edges[str(e)].edge_type for e in reversed(r["edge_path"]) if str(e) in edges],
        })
    paths.sort(key=lambda p: (p["terminal"]["kind"], -p["confidence"], p["terminal"]["key"]))
    await record(session, principal, tenant_id=tenant, action="graph.dependency_paths", resource_type="product",
                 resource_id=product.id, decision="allow", outcome="succeeded", details={"paths": len(paths)})
    return {"product": {"id": str(product.id), "key": product.external_key, "name": product.name},
            "max_depth": max_depth, "bounded": True, "paths": paths}


async def run_scenario(session: AsyncSession, principal: Principal, payload: ScenarioIn, correlation_id: str):
    tenant = uuid.UUID(principal.tenant_id)
    repo = GraphRepo(session, tenant)
    snap = await _latest_snapshot(repo)
    component = require(await repo.get_node(payload.component_node_id), "component")
    if component.kind != "component":
        raise Unprocessable("component_node_id must reference a component")
    disrupted = require(await repo.get_node(payload.disrupted_supplier_node_id), "disrupted supplier")
    if disrupted.kind != "supplier":
        raise Unprocessable("disrupted_supplier_node_id must reference a supplier")
    as_of = payload.as_of or _now()
    cands: list[Candidate] = []
    for e in await repo.edges_for_snapshot(snap.id):
        if e.dst_id != component.id or e.edge_type not in ("SUPPLIES", "ALTERNATIVE_SUPPLIER"):
            continue
        if not (e.valid_from <= as_of and (e.valid_to is None or e.valid_to > as_of)):
            continue
        sup = await repo.get_node(e.src_id)
        if sup is None or sup.kind != "supplier":
            continue
        a, c = sup.attributes, component.attributes
        cands.append(Candidate(
            supplier_key=sup.external_key, supplier_name=sup.name,
            capacity_units_per_week=int(a.get("capacity_units_per_week", 0)),
            lead_time_days=int(a.get("lead_time_days", 999)),
            on_hand_units=int(c.get("on_hand_units", 0)), daily_demand_units=int(c.get("daily_demand_units", 0)),
            unit_price_minor=a.get("unit_price_minor"), currency=a.get("currency"),
            inferred=e.status == "inferred", edge_confidence=e.confidence,
        ))
    include_price = BuiltinPolicyEngine().decide(principal, "price.read").allowed
    result = plan(component.external_key, disrupted.external_key, payload.required_units,
                  payload.max_lead_time_days, cands, include_price=include_price)
    scenario = await ScenarioRepo(session, tenant).add(
        snapshot_id=snap.id, component_node_id=component.id,
        constraints={"required_units": payload.required_units, "max_lead_time_days": payload.max_lead_time_days,
                     "disrupted_supplier": disrupted.external_key},
        result=result.model_dump(mode="json"), feasible=result.feasible, created_by=principal.subject)
    await record(session, principal, tenant_id=tenant, action="scenario.run", resource_type="scenario",
                 resource_id=scenario.id, decision="allow", outcome="succeeded", correlation_id=correlation_id,
                 details={"component": component.external_key, "feasible": result.feasible})
    return scenario, result


async def get_scenario(session: AsyncSession, principal: Principal, scenario_id: uuid.UUID) -> m.Scenario:
    return require(await ScenarioRepo(session, uuid.UUID(principal.tenant_id)).get(scenario_id), "scenario")


async def get_impact(session: AsyncSession, principal: Principal, impact_id: uuid.UUID) -> m.ImpactAssessment:
    return require(await ImpactRepo(session, uuid.UUID(principal.tenant_id)).get(impact_id), "impact assessment")
