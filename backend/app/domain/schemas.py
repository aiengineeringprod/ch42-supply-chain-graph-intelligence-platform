"""Pydantic v2 domain and API schemas. Agent outputs carry schema_version, evidence and confidence."""
from __future__ import annotations

from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

NodeKind = Literal["supplier", "component", "facility", "route", "port", "product", "purchase_order", "shipment"]
EdgeType = Literal["SUPPLIES", "ALTERNATIVE_SUPPLIER", "USED_IN", "ASSEMBLES", "FULFILLS", "SHIPPED_VIA", "FEEDS", "DELIVERS_TO"]
EdgeStatus = Literal["confirmed", "inferred"]
ActionType = Literal["reroute_supply", "expedite_shipment"]
RiskKind = Literal["weather", "geopolitical", "supplier_alert", "logistics", "quality"]


class Base(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class Provenance(Base):
    source_kind: Literal["erp_extract", "supplier_notice", "weather_feed", "geo_feed", "logistics_feed", "fixture", "analyst"]
    source_ref: str = Field(min_length=1, max_length=255)
    ingested_at: datetime
    event_time: datetime | None = None


class NodeIn(Base):
    key: str = Field(min_length=1, max_length=120)
    kind: NodeKind
    name: str = Field(min_length=1, max_length=255)
    attributes: dict[str, Any] = Field(default_factory=dict)


class EdgeIn(Base):
    source: str
    target: str
    type: EdgeType
    status: EdgeStatus = "confirmed"
    confidence: float = Field(ge=0.0, le=1.0)
    valid_from: datetime
    valid_to: datetime | None = None


class GraphImportIn(Base):
    source_name: str = Field(min_length=1, max_length=255)
    nodes: list[NodeIn] = Field(max_length=5000)
    edges: list[EdgeIn] = Field(max_length=20000)
    provenance: Provenance


class GraphImportOut(Base):
    snapshot_id: UUID
    version: int
    node_count: int
    edge_count: int
    rejected: list[str] = Field(default_factory=list)


class SnapshotOut(Base):
    id: UUID
    version: int
    source_name: str
    status: str
    node_count: int
    edge_count: int
    created_at: datetime


class Page(Base):
    items: list[Any]
    limit: int
    offset: int
    total: int


class EntityResolveIn(Base):
    text: str = Field(min_length=2, max_length=500)
    kind: NodeKind | None = None
    limit: int = Field(default=5, ge=1, le=20)


class EntityCandidate(Base):
    node_id: UUID
    key: str
    kind: str
    name: str
    confidence: float
    match_status: Literal["suggested", "confirmed"] = "suggested"
    evidence_ref: str


class EntityResolveOut(Base):
    schema_version: str = "1.0"
    query: str
    candidates: list[EntityCandidate]
    threshold: float


class EntityCorrectionIn(Base):
    node_id: UUID
    reason: str = Field(min_length=3, max_length=500)


class EdgeCorrectionIn(Base):
    status: EdgeStatus | None = None
    confidence: float | None = Field(default=None, ge=0.0, le=1.0)
    reason: str = Field(min_length=3, max_length=500)


class RiskEventIn(Base):
    title: str = Field(min_length=3, max_length=200)
    kind: RiskKind
    severity: int = Field(ge=1, le=5)
    description: str = Field(min_length=3, max_length=4000)
    event_time: datetime
    source_kind: Literal["supplier_notice", "weather_feed", "geo_feed", "logistics_feed"] = "supplier_notice"
    source_ref: str = Field(min_length=1, max_length=255)


class RiskEventOut(Base):
    id: UUID
    title: str
    kind: str
    severity: int
    event_time: datetime
    linked_nodes: list[EntityCandidate]
    untrusted_content_note: str


class ImpactIn(Base):
    origin_node_id: UUID | None = None
    risk_event_id: UUID | None = None
    max_depth: int = Field(default=5, ge=1, le=6)
    as_of: datetime | None = None


class ScenarioIn(Base):
    component_node_id: UUID
    disrupted_supplier_node_id: UUID
    required_units: int = Field(ge=1, le=1_000_000)
    max_lead_time_days: int = Field(default=30, ge=1, le=365)
    as_of: datetime | None = None


class MitigationIn(Base):
    action_type: ActionType
    target_node_id: UUID
    params: dict[str, Any] = Field(default_factory=dict)
    impact_assessment_id: UUID | None = None
    scenario_id: UUID | None = None


class ApprovalRequestIn(Base):
    proposal_id: UUID
    reason: str = Field(min_length=3, max_length=500)


class ApprovalDecisionIn(Base):
    decision: Literal["approve", "reject"]
    reason: str = Field(min_length=3, max_length=500)


class WorkflowRunIn(Base):
    risk_event_id: UUID
    max_depth: int = Field(default=5, ge=1, le=6)


class IngestionRunIn(Base):
    source: Literal["supplier_notices"] = "supplier_notices"
