"""Shared typed contract for agent outputs. Every output is versioned and carries evidence and confidence."""
from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field

SCHEMA_VERSION = "1.0"


class AgentOutput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    schema_version: str = SCHEMA_VERSION
    agent_name: str
    confidence: float = Field(ge=0.0, le=1.0)
    evidence_refs: list[str] = Field(default_factory=list)
    inferred: bool = False
    notes: list[str] = Field(default_factory=list)
