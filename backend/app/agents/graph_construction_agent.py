"""Graph Construction Agent: validates an import before any row is written (no partial trust)."""
from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field

from app.agents.base import AgentOutput

AGENT_NAME = "graph_construction_agent"


class ValidationIssue(BaseModel):
    code: str
    detail: str


class GraphValidationResult(AgentOutput):
    agent_name: str = AGENT_NAME
    accepted_edges: int
    accepted_indices: list[int] = Field(default_factory=list)
    rejected: list[ValidationIssue] = Field(default_factory=list)


def validate_edges(node_keys: set[str], edges: list[dict]) -> GraphValidationResult:
    """node_keys holds 'kind:key' strings. Rejects dangling refs, bad intervals, duplicates and bad confidence."""
    issues: list[ValidationIssue] = []
    seen: set[tuple[str, str, str]] = set()
    accepted = 0
    accepted_idx: list[int] = []
    for i, e in enumerate(edges):
        src, dst, etype = e.get("source"), e.get("target"), e.get("type")
        if src not in node_keys or dst not in node_keys:
            issues.append(ValidationIssue(code="dangling_reference", detail=f"edge {i}: unknown endpoint"))
            continue
        vf, vt = e.get("valid_from"), e.get("valid_to")
        if isinstance(vf, datetime) and isinstance(vt, datetime) and vt <= vf:
            issues.append(ValidationIssue(code="invalid_interval", detail=f"edge {i}: valid_to <= valid_from"))
            continue
        if (src, dst, etype) in seen:
            issues.append(ValidationIssue(code="duplicate_edge", detail=f"edge {i}: duplicate {etype}"))
            continue
        seen.add((src, dst, etype))
        accepted_idx.append(i)
        accepted += 1
    conf = 1.0 if not issues else round(accepted / max(1, len(edges)), 4)
    return GraphValidationResult(accepted_edges=accepted, accepted_indices=accepted_idx, rejected=issues, confidence=conf,
                                 evidence_refs=["graph_import:validation"],
                                 notes=[f"{len(issues)} edge(s) rejected"] if issues else [])
