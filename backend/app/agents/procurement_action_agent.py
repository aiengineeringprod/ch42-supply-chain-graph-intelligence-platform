"""Procurement Action Agent: drafts mitigation PROPOSALS only. It never submits anything to an ERP."""
from __future__ import annotations

from pydantic import Field

from app.agents.base import AgentOutput

AGENT_NAME = "procurement_action_agent"


class MitigationDraft(AgentOutput):
    agent_name: str = AGENT_NAME
    action_type: str
    target_key: str
    params: dict = Field(default_factory=dict)
    requires_approval: bool = True
    executes_immediately: bool = False


def draft_reroute(component_key: str, from_supplier: str, to_supplier: str, units: int, purchase_order_key: str | None,
                  confidence: float, evidence: list[str]) -> MitigationDraft:
    return MitigationDraft(
        action_type="reroute_supply", target_key=component_key,
        params={"from_supplier": from_supplier, "to_supplier": to_supplier, "units": units,
                "purchase_order": purchase_order_key},
        confidence=round(confidence, 4), evidence_refs=evidence,
        inferred=True, notes=["proposal only; requires procurement approval before any ERP change"],
    )
