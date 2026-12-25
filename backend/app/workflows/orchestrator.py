"""LangGraph orchestrator for the primary workflow (PRD section 7).

risk intake -> validate_request -> resolve_entities (Entity Resolution Agent) -> validate_graph
-> classify_risk (Risk Signal Agent) -> impact_analysis (Impact Analysis Agent)
   -> plan_scenario (Scenario Planner Agent) -> draft_mitigation (Procurement Action Agent, proposal only)
   -> await_review (human gate: status awaiting_review)

The orchestrator owns run state: every node result is checkpointed to workflow_runs.state, every status change
goes through the validated state machine, nodes have timeouts, and cancellation is checked between nodes.
Nothing here executes an external side effect.
"""
from __future__ import annotations

import asyncio
import time
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import TypedDict

from langgraph.graph import END, START, StateGraph
from opentelemetry import trace
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.graph_construction_agent import validate_edges
from app.agents.procurement_action_agent import draft_reroute
from app.agents.risk_signal_agent import classify
from app.core.config import get_settings
from app.core.errors import Conflict, NotFound
from app.core.logging import get_logger
from app.core.policy import Principal
from app.core.telemetry import AGENT_TRANSITIONS, TOOL_FAILURES, WORKFLOW_DURATION
from app.db import models as m
from app.db.repositories import GraphRepo, RiskRepo, WorkflowRepo
from app.domain.schemas import MitigationIn
from app.domain.states import WorkflowStatus, ensure_workflow_transition
from app.llm.client import LLMClient, get_llm
from app.services import analysis_service, procurement_service, risk_service
from app.services.common import current_trace_id

log = get_logger("scgip.workflow")
NODE_TIMEOUT_SECONDS = 10.0


class WorkflowFailure(Exception):
    """classification: 'permanent' or 'retryable' (never auto-retried here) or 'unknown_outcome'."""

    def __init__(self, message: str, classification: str = "permanent"):
        super().__init__(message)
        self.classification = classification


class WorkflowCancelled(Exception):
    pass


class WorkflowState(TypedDict, total=False):
    run_id: str
    risk_event_id: str
    snapshot_id: str
    max_depth: int
    origin_node_id: str | None
    origin_key: str | None
    resolution: dict
    graph_validation: dict
    signal: dict
    impact_id: str | None
    impact: dict | None
    scenarios: list[dict]
    proposal_ids: list[str]
    notes: list[str]
    trace: list[str]


@dataclass
class Deps:
    session: AsyncSession
    principal: Principal
    correlation_id: str
    llm: LLMClient


async def _checkpoint(deps: Deps, run_id: str, state: WorkflowState, node: str, status: str | None = None) -> None:
    snap_state = {k: v for k, v in state.items() if k != "trace"}
    await deps.session.execute(update(m.WorkflowRun).where(m.WorkflowRun.id == uuid.UUID(run_id)).values(
        state=snap_state, current_node=node, updated_at=datetime.now(UTC)))
    await deps.session.flush()


async def _ensure_not_cancelled(deps: Deps, run_id: str) -> None:
    status = await deps.session.scalar(select(m.WorkflowRun.status).where(m.WorkflowRun.id == uuid.UUID(run_id)))
    if status == WorkflowStatus.CANCELLED.value:
        raise WorkflowCancelled()


def _node(name: str, deps: Deps, fn):
    """Wrap a node: cancellation check, timeout, span, metrics, transition record and checkpoint."""
    async def wrapper(state: WorkflowState) -> dict:
        run_id = state["run_id"]
        await _ensure_not_cancelled(deps, run_id)
        started = time.perf_counter()
        with trace.get_tracer("scgip.workflow").start_as_current_span(f"node.{name}") as sp:
            sp.set_attribute("workflow_id", run_id)
            sp.set_attribute("agent_name", name)
            try:
                update_state = await asyncio.wait_for(fn(state), timeout=NODE_TIMEOUT_SECONDS)
            except TimeoutError as exc:
                AGENT_TRANSITIONS.labels(node=name, outcome="timeout").inc()
                TOOL_FAILURES.labels(tool=name, reason="timeout").inc()
                raise WorkflowFailure(f"node {name} timed out", "retryable") from exc
            except WorkflowFailure:
                AGENT_TRANSITIONS.labels(node=name, outcome="failed").inc()
                raise
        AGENT_TRANSITIONS.labels(node=name, outcome="ok").inc()
        new_state: WorkflowState = {**state, **update_state}
        trail = list(state.get("trace", [])) + [name]
        new_state["trace"] = trail
        repo = WorkflowRepo(deps.session, uuid.UUID(deps.principal.tenant_id))
        await repo.add_transition(uuid.UUID(run_id), None, "running", name,
                                  {"duration_ms": round((time.perf_counter() - started) * 1000, 2),
                                   "trace_id": current_trace_id()})
        await _checkpoint(deps, run_id, new_state, name)
        log.info("node completed", extra={"extra_fields": {"agent_name": name}, "workflow_id": run_id,
                                          "trace_id": current_trace_id(), "correlation_id": deps.correlation_id})
        return update_state
    return wrapper


def build_graph(deps: Deps):
    async def validate_request(state: WorkflowState) -> dict:
        tenant = uuid.UUID(deps.principal.tenant_id)
        risk = await RiskRepo(deps.session, tenant).get_risk_event(uuid.UUID(state["risk_event_id"]))
        if risk is None:
            raise WorkflowFailure("risk event not found in this tenant", "permanent")
        return {"notes": ["request validated and persisted before analysis"]}

    async def resolve_entities(state: WorkflowState) -> dict:
        tenant = uuid.UUID(deps.principal.tenant_id)
        risk = await RiskRepo(deps.session, tenant).get_risk_event(uuid.UUID(state["risk_event_id"]))
        res = await risk_service.link_candidates(deps.session, tenant, f"{risk.title}. {risk.description}")
        top = res.candidates[0] if res.candidates else None
        return {"resolution": res.model_dump(mode="json"), "origin_node_id": top.node_id if top else None,
                "origin_key": f"{top.kind}:{top.key}" if top else None}

    async def validate_graph(state: WorkflowState) -> dict:
        tenant = uuid.UUID(deps.principal.tenant_id)
        repo = GraphRepo(deps.session, tenant)
        edges = await repo.edges_for_snapshot(uuid.UUID(state["snapshot_id"]))
        nodes = await repo.nodes_by_ids(list({e.src_id for e in edges} | {e.dst_id for e in edges}))
        keys = {f"{n.kind}:{n.external_key}" for n in nodes.values()}
        dicts = [{"source": f"{nodes[e.src_id].kind}:{nodes[e.src_id].external_key}",
                  "target": f"{nodes[e.dst_id].kind}:{nodes[e.dst_id].external_key}", "type": e.edge_type,
                  "valid_from": e.valid_from, "valid_to": e.valid_to} for e in edges]
        res = validate_edges(keys, dicts)
        missing_provenance = sum(1 for e in edges if e.source_id is None)
        return {"graph_validation": {"accepted_edges": res.accepted_edges, "rejected": len(res.rejected),
                                     "missing_provenance": missing_provenance, "confidence": res.confidence}}

    async def classify_risk(state: WorkflowState) -> dict:
        tenant = uuid.UUID(deps.principal.tenant_id)
        risk = await RiskRepo(deps.session, tenant).get_risk_event(uuid.UUID(state["risk_event_id"]))
        sig = classify(risk.title, risk.description, risk.severity, risk.event_time, datetime.now(UTC), deps.llm)
        return {"signal": sig.model_dump(mode="json")}

    async def impact_analysis(state: WorkflowState) -> dict:
        if not state.get("origin_node_id"):
            return {"impact": None, "impact_id": None, "notes": ["no linked entity; analyst must link the event"]}
        from app.domain.schemas import ImpactIn
        assessment, result = await analysis_service.run_impact(
            deps.session, deps.principal, ImpactIn(origin_node_id=uuid.UUID(state["origin_node_id"]),
                                                   max_depth=state.get("max_depth", 5)),
            deps.correlation_id)
        return {"impact": result.model_dump(mode="json"), "impact_id": str(assessment.id)}

    def route_after_impact(state: WorkflowState) -> str:
        imp = state.get("impact")
        return "plan_scenario" if imp and imp.get("affected_products") else "await_review"

    async def plan_scenario(state: WorkflowState) -> dict:
        from app.domain.schemas import ScenarioIn
        tenant = uuid.UUID(deps.principal.tenant_id)
        repo = GraphRepo(deps.session, tenant)
        origin = uuid.UUID(state["origin_node_id"])
        origin_node = await repo.get_node(origin)
        if origin_node is None or origin_node.kind != "supplier":
            return {"scenarios": [], "notes": ["scenario planning runs for supplier disruptions; other origins are reviewed manually"]}
        components = [e.dst_id for e in await repo.edges_for_snapshot(uuid.UUID(state["snapshot_id"]))
                      if e.src_id == origin and e.edge_type == "SUPPLIES"]
        out = []
        for cid in components[:3]:
            scen, res = await analysis_service.run_scenario(
                deps.session, deps.principal,
                ScenarioIn(component_node_id=cid, disrupted_supplier_node_id=origin, required_units=100,
                           max_lead_time_days=30), deps.correlation_id)
            out.append({"scenario_id": str(scen.id), **res.model_dump(mode="json")})
        return {"scenarios": out}

    async def draft_mitigation(state: WorkflowState) -> dict:
        proposals = []
        for sc in state.get("scenarios", []):
            if not sc.get("feasible") or not sc.get("recommended_supplier_key"):
                continue
            tenant = uuid.UUID(deps.principal.tenant_id)
            comp = await GraphRepo(deps.session, tenant).node_by_key("component", sc["component_key"])
            draft = draft_reroute(sc["component_key"], sc["disrupted_supplier_key"], sc["recommended_supplier_key"],
                                  sc["required_units"], None, sc["confidence"], sc["evidence_refs"])
            proposal = await procurement_service.create_proposal(
                deps.session, deps.principal,
                MitigationIn(action_type="reroute_supply", target_node_id=comp.id,
                             params={"from_supplier": draft.params["from_supplier"],
                                     "to_supplier": draft.params["to_supplier"], "units": draft.params["units"]},
                             impact_assessment_id=uuid.UUID(state["impact_id"]) if state.get("impact_id") else None,
                             scenario_id=uuid.UUID(sc["scenario_id"])),
                deps.correlation_id, workflow_run_id=uuid.UUID(state["run_id"]))
            proposals.append(str(proposal.id))
        notes = [] if proposals else ["no feasible mitigation; proposals not created"]
        return {"proposal_ids": proposals, "notes": notes}

    async def await_review(state: WorkflowState) -> dict:
        return {}

    graph = StateGraph(WorkflowState)
    steps = {
        "validate_request": validate_request, "resolve_entities": resolve_entities,
        "validate_graph": validate_graph, "classify_risk": classify_risk, "impact_analysis": impact_analysis,
        "plan_scenario": plan_scenario, "draft_mitigation": draft_mitigation, "await_review": await_review,
    }
    for name, fn in steps.items():
        graph.add_node(name, _node(name, deps, fn))
    graph.add_edge(START, "validate_request")
    graph.add_edge("validate_request", "resolve_entities")
    graph.add_edge("resolve_entities", "validate_graph")
    graph.add_edge("validate_graph", "classify_risk")
    graph.add_edge("classify_risk", "impact_analysis")
    graph.add_conditional_edges("impact_analysis", route_after_impact,
                                {"plan_scenario": "plan_scenario", "await_review": "await_review"})
    graph.add_edge("plan_scenario", "draft_mitigation")
    graph.add_edge("draft_mitigation", "await_review")
    graph.add_edge("await_review", END)
    return graph.compile()


async def _set_status(session: AsyncSession, run: m.WorkflowRun, target: WorkflowStatus, node: str | None, detail: dict):
    ensure_workflow_transition(WorkflowStatus(run.status), target)
    prev = run.status
    run.status = target.value
    run.version += 1
    run.updated_at = datetime.now(UTC)
    await session.flush()
    await WorkflowRepo(session, run.tenant_id).add_transition(run.id, prev, target.value, node, detail)


async def start_run(session: AsyncSession, principal: Principal, risk_event_id: uuid.UUID, max_depth: int,
                    correlation_id: str, llm: LLMClient | None = None) -> m.WorkflowRun:
    tenant = uuid.UUID(principal.tenant_id)
    risk = await RiskRepo(session, tenant).get_risk_event(risk_event_id)
    if risk is None:
        raise NotFound("risk event not found")
    snap = await GraphRepo(session, tenant).latest_snapshot()
    if snap is None:
        raise Conflict("no graph snapshot available; import a graph first")
    run = await WorkflowRepo(session, tenant).create_run(
        risk_event_id=risk.id, snapshot_id=snap.id, status="queued", state={}, created_by=principal.subject)
    await session.flush()
    await WorkflowRepo(session, tenant).add_transition(run.id, None, "queued", None, {"max_depth": max_depth})
    await _set_status(session, run, WorkflowStatus.RUNNING, None, {"trace_id": current_trace_id()})
    await session.commit()

    deps = Deps(session=session, principal=principal, correlation_id=correlation_id, llm=llm or get_llm())
    started = time.perf_counter()
    initial: WorkflowState = {"run_id": str(run.id), "risk_event_id": str(risk.id), "snapshot_id": str(snap.id),
                              "max_depth": max_depth, "trace": [], "notes": [], "scenarios": [], "proposal_ids": []}
    try:
        app_graph = build_graph(deps)
        final = await asyncio.wait_for(app_graph.ainvoke(initial), timeout=get_settings().erp_timeout_seconds * 15)
        run.state = {k: v for k, v in final.items() if k != "trace"}
        await _set_status(session, run, WorkflowStatus.AWAITING_REVIEW, "await_review", {"trace": final.get("trace", [])})
        status = "awaiting_review"
    except TimeoutError:
        await session.rollback()
        run = await WorkflowRepo(session, tenant).get_run(run.id)
        await _set_status(session, run, WorkflowStatus.TIMED_OUT, run.current_node, {"reason": "run timeout"})
        status = "timed_out"
    except WorkflowCancelled:
        await session.rollback()
        run = await WorkflowRepo(session, tenant).get_run(run.id)
        status = "cancelled"
    except WorkflowFailure as exc:
        await session.rollback()
        run = await WorkflowRepo(session, tenant).get_run(run.id)
        run.error = str(exc)[:500]
        await _set_status(session, run, WorkflowStatus.FAILED, run.current_node,
                          {"classification": exc.classification, "reason": str(exc)})
        status = "failed"
    WORKFLOW_DURATION.labels(status=status).observe(time.perf_counter() - started)
    await session.commit()
    return await WorkflowRepo(session, tenant).get_run(run.id)


async def cancel_run(session: AsyncSession, principal: Principal, run_id: uuid.UUID) -> m.WorkflowRun:
    tenant = uuid.UUID(principal.tenant_id)
    run = await WorkflowRepo(session, tenant).get_run(run_id)
    if run is None:
        raise NotFound("workflow run not found")
    if run.status not in (WorkflowStatus.AWAITING_REVIEW.value, WorkflowStatus.QUEUED.value, WorkflowStatus.RUNNING.value):
        raise Conflict(f"run is {run.status} and cannot be cancelled")
    await _set_status(session, run, WorkflowStatus.CANCELLED, run.current_node, {"by": principal.subject})
    await session.commit()
    return run


async def resume_run(session: AsyncSession, principal: Principal, run_id: uuid.UUID) -> m.WorkflowRun:
    """Complete a run that stopped at awaiting_review. Idempotent: a completed run is returned unchanged.

    No node is re-executed and no external side effect happens here. Resuming only records the review
    decision on the checkpointed state (awaiting_review -> completed). Other states are refused with 409.
    """
    tenant = uuid.UUID(principal.tenant_id)
    run = await WorkflowRepo(session, tenant).get_run(run_id)
    if run is None:
        raise NotFound("workflow run not found")
    if run.status == WorkflowStatus.COMPLETED.value:
        return run
    if run.status != WorkflowStatus.AWAITING_REVIEW.value:
        raise Conflict(f"run is {run.status}; only a run awaiting review can be resumed")
    await _set_status(session, run, WorkflowStatus.COMPLETED, "await_review",
                      {"by": principal.subject, "action": "resume", "trace_id": current_trace_id()})
    await session.commit()
    return run
