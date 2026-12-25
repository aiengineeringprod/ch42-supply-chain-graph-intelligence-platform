"""Entity Resolution Agent: matches free text to graph nodes while preserving confidence and provenance.

Pure function over candidate scores returned by the vector index. Suggestions only; humans confirm.
"""
from __future__ import annotations

from pydantic import BaseModel, Field

from app.agents.base import AgentOutput

AGENT_NAME = "entity_resolution_agent"
DEFAULT_THRESHOLD = 0.35


class ResolvedCandidate(BaseModel):
    node_id: str
    key: str
    kind: str
    name: str
    confidence: float = Field(ge=0.0, le=1.0)


class EntityResolutionResult(AgentOutput):
    agent_name: str = AGENT_NAME
    query: str
    threshold: float
    candidates: list[ResolvedCandidate] = Field(default_factory=list)


def resolve(query: str, scored: list[tuple[str, str, str, str, float]], *, threshold: float = DEFAULT_THRESHOLD,
            limit: int = 5) -> EntityResolutionResult:
    """scored: (node_id, key, kind, name, similarity in [-1, 1]). Similarity below threshold is dropped."""
    kept = []
    for node_id, key, kind, name, sim in sorted(scored, key=lambda r: r[4], reverse=True):
        conf = max(0.0, min(1.0, round(sim, 4)))
        if conf < threshold:
            continue
        kept.append(ResolvedCandidate(node_id=node_id, key=key, kind=kind, name=name, confidence=conf))
        if len(kept) >= limit:
            break
    top = kept[0].confidence if kept else 0.0
    notes = [] if kept else ["no candidate above threshold; analyst review required"]
    return EntityResolutionResult(query=query, threshold=threshold, candidates=kept, confidence=top,
                                  evidence_refs=[f"graph_node:{c.kind}:{c.key}" for c in kept], notes=notes)
