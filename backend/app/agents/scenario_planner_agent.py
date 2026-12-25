"""Scenario Planner Agent: checks alternate suppliers against capacity, lead-time and inventory constraints."""
from __future__ import annotations

from pydantic import BaseModel, Field

from app.agents.base import AgentOutput

AGENT_NAME = "scenario_planner_agent"


class Candidate(BaseModel):
    supplier_key: str
    supplier_name: str
    capacity_units_per_week: int
    lead_time_days: int
    on_hand_units: int
    daily_demand_units: int
    unit_price_minor: int | None = None
    currency: str | None = None
    inferred: bool
    edge_confidence: float


class CandidateCheck(BaseModel):
    supplier_key: str
    supplier_name: str
    feasible: bool
    failed_constraints: list[str] = Field(default_factory=list)
    unit_price_minor: int | None = None
    currency: str | None = None
    edge_confidence: float
    inferred: bool


class ScenarioResult(AgentOutput):
    agent_name: str = AGENT_NAME
    component_key: str
    disrupted_supplier_key: str
    required_units: int
    max_lead_time_days: int
    checks: list[CandidateCheck] = Field(default_factory=list)
    recommended_supplier_key: str | None = None
    feasible: bool = False


def plan(component_key: str, disrupted_key: str, required_units: int, max_lead_time_days: int,
         candidates: list[Candidate], *, include_price: bool) -> ScenarioResult:
    """Deterministic constraint checks. Price is only returned when include_price is True (policy: price.read)."""
    checks: list[CandidateCheck] = []
    for c in candidates:
        if c.supplier_key == disrupted_key:
            continue
        failed = []
        if c.capacity_units_per_week < required_units:
            failed.append("capacity")
        if c.lead_time_days > max_lead_time_days:
            failed.append("lead_time")
        buffer_needed = c.daily_demand_units * c.lead_time_days
        if c.on_hand_units < buffer_needed:
            failed.append("inventory_buffer")
        checks.append(CandidateCheck(
            supplier_key=c.supplier_key, supplier_name=c.supplier_name, feasible=not failed,
            failed_constraints=failed,
            unit_price_minor=c.unit_price_minor if include_price else None,
            currency=c.currency if include_price else None,
            edge_confidence=c.edge_confidence, inferred=c.inferred,
        ))
    feasible = [c for c in checks if c.feasible]
    feasible.sort(key=lambda c: (c.inferred, -c.edge_confidence, c.supplier_key))
    recommended = feasible[0].supplier_key if feasible else None
    notes = [] if feasible else ["no alternate satisfies all constraints; escalate to analyst"]
    if not include_price:
        notes.append("unit prices are restricted to procurement_manager")
    return ScenarioResult(
        component_key=component_key, disrupted_supplier_key=disrupted_key, required_units=required_units,
        max_lead_time_days=max_lead_time_days, checks=checks, recommended_supplier_key=recommended,
        feasible=bool(feasible), confidence=feasible[0].edge_confidence if feasible else 0.0,
        inferred=bool(feasible and feasible[0].inferred), evidence_refs=[f"scenario:{component_key}"], notes=notes,
    )
