"""Isolated policy interface. Built-in implementation; an OPA adapter could implement the same Protocol."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

from app.core.telemetry import POLICY_DENIALS

ROLES = ("viewer", "analyst", "procurement_manager")

# action -> roles allowed. Mutations are narrow on purpose.
ACTION_ROLES: dict[str, frozenset[str]] = {
    "graph.read": frozenset(ROLES),
    "graph.import": frozenset({"analyst", "procurement_manager"}),
    "graph.correct": frozenset({"analyst", "procurement_manager"}),
    "entity.resolve": frozenset(ROLES),
    "entity.correct": frozenset({"analyst", "procurement_manager"}),
    "risk.create": frozenset({"analyst", "procurement_manager"}),
    "risk.read": frozenset(ROLES),
    "impact.run": frozenset({"analyst", "procurement_manager", "viewer"}),
    "scenario.run": frozenset({"analyst", "procurement_manager"}),
    "price.read": frozenset({"procurement_manager"}),
    "mitigation.create": frozenset({"analyst", "procurement_manager"}),
    "mitigation.read": frozenset(ROLES),
    "approval.request": frozenset({"analyst", "procurement_manager"}),
    "approval.decide": frozenset({"procurement_manager"}),
    "mitigation.submit": frozenset({"procurement_manager"}),
    "mitigation.reconcile": frozenset({"procurement_manager"}),
    "workflow.run": frozenset({"analyst", "procurement_manager"}),
    "workflow.cancel": frozenset({"analyst", "procurement_manager"}),
    "audit.read": frozenset({"analyst", "procurement_manager"}),
    "ingestion.run": frozenset({"analyst", "procurement_manager"}),
}


@dataclass(frozen=True)
class Principal:
    subject: str
    tenant_id: str
    roles: frozenset[str]


@dataclass(frozen=True)
class Decision:
    allowed: bool
    reason: str


class PolicyEngine(Protocol):
    def decide(self, principal: Principal, action: str, *, same_actor_as: str | None = None) -> Decision: ...


class BuiltinPolicyEngine:
    def decide(self, principal: Principal, action: str, *, same_actor_as: str | None = None) -> Decision:
        allowed_roles = ACTION_ROLES.get(action)
        if allowed_roles is None:
            decision = Decision(False, f"action '{action}' is not defined in policy (deny by default)")
        elif not (principal.roles & allowed_roles):
            decision = Decision(False, f"role does not permit '{action}'")
        elif action == "approval.decide" and same_actor_as == principal.subject:
            decision = Decision(False, "separation of duties: requester cannot approve own request")
        else:
            decision = Decision(True, "allowed")
        if not decision.allowed:
            POLICY_DENIALS.labels(action=action).inc()
        return decision


_engine: PolicyEngine = BuiltinPolicyEngine()


def get_policy() -> PolicyEngine:
    return _engine
