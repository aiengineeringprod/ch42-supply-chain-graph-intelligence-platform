"""MCP tool group: procurement. mitigation.submit is the only external mutation and requires a single-use approval."""
from __future__ import annotations

from typing import Annotated, Any

from pydantic import Field

from mcp_server.common import call_tool


async def mitigation_propose(action_type: Annotated[str, Field(pattern="^(reroute_supply|expedite_shipment)$")],
                             target_node_id: str, params: dict[str, Any] | None = None) -> dict:
    """Create a mitigation proposal. Local write; nothing is sent to an ERP."""
    return await call_tool("mitigation.propose", {"action_type": action_type, "target_node_id": target_node_id,
                                                  "params": params or {}})


async def approval_request(proposal_id: str, reason: Annotated[str, Field(min_length=3, max_length=500)]) -> dict:
    """Request approval for a proposal. Approvers decide out of band in the API."""
    return await call_tool("approval.request", {"proposal_id": proposal_id, "reason": reason})


async def mitigation_submit(proposal_id: str, approval_id: str,
                            approval_token: Annotated[str, Field(min_length=20, max_length=200)],
                            idempotency_key: Annotated[str, Field(min_length=8, max_length=128)]) -> dict:
    """EXTERNAL MUTATION. Submit an approved proposal. Needs the single-use approval token bound to the exact action
    and an idempotency key. A timeout returns unknown_outcome; reconcile instead of resubmitting."""
    return await call_tool("mitigation.submit", {"proposal_id": proposal_id, "approval_id": approval_id,
                                                 "approval_token": approval_token, "idempotency_key": idempotency_key})


TOOLS = [mitigation_propose, approval_request, mitigation_submit]
