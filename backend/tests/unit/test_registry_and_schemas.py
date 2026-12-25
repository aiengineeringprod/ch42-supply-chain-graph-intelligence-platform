import uuid

import pytest
from app.core.errors import Forbidden
from app.domain.schemas import GraphImportIn, ImpactIn
from app.tools.graph_tools import EntityInput, ImpactInput
from app.tools.registry import ToolRegistry, ToolSpec, get_registry
from pydantic import BaseModel, ValidationError


def test_allowlist_contains_exactly_the_expected_tools():
    names = get_registry().names()
    assert names == sorted(["entity.resolve", "graph.dependency_paths", "graph.snapshot", "impact.assess",
                            "approval.request", "mitigation.propose", "mitigation.submit", "risk.list"])


def test_only_mutation_tool_is_external_and_requires_approval():
    ext = [s for s in get_registry().specs() if s.side_effect == "external_mutation"]
    assert [s.name for s in ext] == ["mitigation.submit"] and ext[0].requires_approval


def test_unknown_tool_is_forbidden():
    with pytest.raises(Forbidden):
        get_registry().get("erp.delete_everything")


def test_registry_refuses_external_mutation_without_approval():
    class M(BaseModel):
        pass

    async def h(*a):
        return {}
    r = ToolRegistry()
    with pytest.raises(ValueError):
        r.register(ToolSpec("x.y", "d", M, "graph.read", "external_mutation", h, requires_approval=False))


def test_tool_input_rejects_extra_and_malformed_values():
    with pytest.raises(ValidationError):
        EntityInput(text="a", limit=999)
    with pytest.raises(ValidationError):
        ImpactInput(origin_node_id="not-a-uuid")


def test_graph_import_forbids_unknown_fields():
    with pytest.raises(ValidationError):
        GraphImportIn(source_name="s", nodes=[], edges=[], provenance={"source_kind": "fixture", "source_ref": "x",
                                                                       "ingested_at": "2026-01-01T00:00:00Z"}, extra=1)


def test_impact_depth_is_bounded():
    with pytest.raises(ValidationError):
        ImpactIn(origin_node_id=uuid.uuid4(), max_depth=50)
