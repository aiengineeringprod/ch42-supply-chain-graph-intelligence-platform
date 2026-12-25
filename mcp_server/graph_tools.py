"""MCP tool group: graph and risk. Read tools plus impact.assess (local write, no external effect)."""
from __future__ import annotations

from typing import Annotated

from pydantic import Field

from mcp_server.common import call_tool


async def graph_snapshot(snapshot_id: Annotated[str | None, Field(description="UUID, or omit for latest")] = None) -> dict:
    """Read a graph snapshot: nodes and edges with type, status, confidence and validity. Read-only."""
    return await call_tool("graph.snapshot", {"snapshot_id": snapshot_id})


async def entity_resolve(text: Annotated[str, Field(min_length=2, max_length=500)],
                         limit: Annotated[int, Field(ge=1, le=20)] = 5) -> dict:
    """Resolve free text to graph entities with confidence. Read-only."""
    return await call_tool("entity.resolve", {"text": text, "limit": limit})


async def dependency_paths(product_key: Annotated[str, Field(min_length=1, max_length=120)],
                           max_depth: Annotated[int, Field(ge=1, le=6)] = 5) -> dict:
    """Bounded upstream dependency paths for a product. Read-only."""
    return await call_tool("graph.dependency_paths", {"product_key": product_key, "max_depth": max_depth})


async def risk_list(limit: Annotated[int, Field(ge=1, le=100)] = 20) -> dict:
    """List recent risk events. Read-only."""
    return await call_tool("risk.list", {"limit": limit})


async def impact_assess(origin_node_id: str | None = None, risk_event_id: str | None = None,
                        max_depth: Annotated[int, Field(ge=1, le=6)] = 5) -> dict:
    """Propagate disruption downstream and store the assessment. Local write only; no external effect."""
    return await call_tool("impact.assess", {"origin_node_id": origin_node_id, "risk_event_id": risk_event_id,
                                             "max_depth": max_depth})


TOOLS = [graph_snapshot, entity_resolve, dependency_paths, risk_list, impact_assess]
