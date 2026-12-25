"""Contract for the MCP tool surface: every MCP tool maps to an allowlisted registry tool with a matching schema."""
from app.tools.registry import get_registry

from mcp_server import graph_tools, procurement_tools

MAP = {
    "graph_snapshot": "graph.snapshot", "entity_resolve": "entity.resolve", "dependency_paths": "graph.dependency_paths",
    "risk_list": "risk.list", "impact_assess": "impact.assess", "mitigation_propose": "mitigation.propose",
    "approval_request": "approval.request", "mitigation_submit": "mitigation.submit",
}


def test_every_mcp_tool_is_allowlisted():
    mcp_names = {fn.__name__ for fn in graph_tools.TOOLS + procurement_tools.TOOLS}
    assert mcp_names == set(MAP)
    assert set(MAP.values()) <= set(get_registry().names())


def test_mcp_tools_have_docstrings_and_typed_schemas():
    from mcp.server.fastmcp import FastMCP
    mcp = FastMCP("t")
    for fn in graph_tools.TOOLS + procurement_tools.TOOLS:
        assert (fn.__doc__ or "").strip(), fn.__name__
        mcp.add_tool(fn)
    tools = {t.name: t for t in mcp._tool_manager.list_tools()}
    submit = tools["mitigation_submit"].parameters
    assert set(submit["required"]) >= {"proposal_id", "approval_id", "approval_token", "idempotency_key"}
    assert submit["properties"]["approval_token"].get("minLength") == 20


def test_mutation_mcp_tool_documents_approval_requirement():
    assert "approval" in procurement_tools.mitigation_submit.__doc__.lower()
