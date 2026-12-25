"""Impact Analysis Agent: turns bounded traversal rows into explainable impact paths and blast radius."""
from __future__ import annotations

from pydantic import BaseModel, Field

from app.agents.base import AgentOutput

AGENT_NAME = "impact_analysis_agent"
TERMINAL_KINDS = ("product", "purchase_order", "shipment")


class PathStep(BaseModel):
    node_id: str
    kind: str
    key: str
    name: str


class ImpactPath(BaseModel):
    target_kind: str
    target_key: str
    depth: int
    confidence: float
    inferred: bool
    steps: list[PathStep]
    edge_types: list[str]


class ImpactResult(AgentOutput):
    agent_name: str = AGENT_NAME
    origin_key: str
    affected_products: list[str] = Field(default_factory=list)
    affected_orders: list[str] = Field(default_factory=list)
    affected_shipments: list[str] = Field(default_factory=list)
    blast_radius: int
    paths: list[ImpactPath] = Field(default_factory=list)


def analyze(origin: PathStep, rows: list[dict], nodes: dict[str, PathStep], edge_types: dict[str, list[str]],
            edge_status: dict[str, list[str]]) -> ImpactResult:
    """rows: traversal output with node_id, path (node ids), edge_path, status_path, confidence, depth.
    nodes maps node id -> PathStep; edge_types/edge_status are aligned with edge_path."""
    paths: list[ImpactPath] = []
    products: set[str] = set()
    orders: set[str] = set()
    shipments: set[str] = set()
    for r in rows:
        target = nodes.get(str(r["node_id"]))
        if target is None or target.kind not in TERMINAL_KINDS:
            continue
        steps = [nodes[str(n)] for n in r["path"] if str(n) in nodes]
        ekey = ",".join(str(e) for e in r["edge_path"])
        types = edge_types.get(ekey, [])
        statuses = edge_status.get(ekey, [])
        inferred = any(s == "inferred" for s in statuses) or False
        paths.append(ImpactPath(target_kind=target.kind, target_key=target.key, depth=int(r["depth"]),
                                confidence=round(float(r["confidence"]), 4), inferred=inferred, steps=steps,
                                edge_types=types))
        {"product": products, "purchase_order": orders, "shipment": shipments}[target.kind].add(target.key)
    paths.sort(key=lambda p: (p.target_kind, -p.confidence, p.depth, p.target_key))
    conf = min((p.confidence for p in paths), default=0.0)
    inferred_any = any(p.inferred for p in paths)
    notes = ["one or more paths rely on inferred relationships; confirm before acting"] if inferred_any else []
    return ImpactResult(
        origin_key=origin.key, affected_products=sorted(products), affected_orders=sorted(orders),
        affected_shipments=sorted(shipments), blast_radius=len(products) + len(orders) + len(shipments),
        paths=paths, confidence=round(conf, 4), inferred=inferred_any,
        evidence_refs=[f"path:{p.target_key}" for p in paths], notes=notes,
    )
