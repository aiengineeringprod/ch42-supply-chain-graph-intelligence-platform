"""Allowlisted tool registry. A tool exists only if registered here; every call is schema-validated,
policy-checked (in code), time-boxed and audited. MCP tools delegate to this registry, so the same rules apply."""
from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Literal

from pydantic import BaseModel, ValidationError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import Forbidden, Unprocessable
from app.core.policy import Principal, get_policy
from app.core.telemetry import TOOL_FAILURES

SideEffect = Literal["read", "local_write", "external_mutation"]
Handler = Callable[[Principal, AsyncSession, BaseModel, str], Awaitable[dict]]


@dataclass(frozen=True)
class ToolSpec:
    name: str
    description: str
    input_model: type[BaseModel]
    policy_action: str
    side_effect: SideEffect
    handler: Handler
    timeout_seconds: float = 5.0
    requires_approval: bool = False
    idempotent: bool = True


class ToolRegistry:
    def __init__(self) -> None:
        self._specs: dict[str, ToolSpec] = {}

    def register(self, spec: ToolSpec) -> None:
        if spec.name in self._specs:
            raise ValueError(f"duplicate tool {spec.name}")
        if spec.side_effect == "external_mutation" and not spec.requires_approval:
            raise ValueError(f"{spec.name}: external mutations must require approval")
        self._specs[spec.name] = spec

    def get(self, name: str) -> ToolSpec:
        spec = self._specs.get(name)
        if spec is None:
            TOOL_FAILURES.labels(tool=name, reason="not_allowlisted").inc()
            raise Forbidden(f"tool '{name}' is not on the allowlist")
        return spec

    def names(self) -> list[str]:
        return sorted(self._specs)

    def specs(self) -> list[ToolSpec]:
        return [self._specs[n] for n in self.names()]

    async def invoke(self, name: str, args: dict, principal: Principal, session: AsyncSession,
                     correlation_id: str = "") -> dict:
        spec = self.get(name)
        try:
            parsed = spec.input_model.model_validate(args)
        except ValidationError as exc:
            TOOL_FAILURES.labels(tool=name, reason="invalid_input").inc()
            raise Unprocessable(f"invalid input for {name}: {exc.errors()[0]['msg']}") from exc
        decision = get_policy().decide(principal, spec.policy_action)
        if not decision.allowed:
            raise Forbidden(decision.reason)
        try:
            return await asyncio.wait_for(spec.handler(principal, session, parsed, correlation_id), spec.timeout_seconds)
        except TimeoutError:
            TOOL_FAILURES.labels(tool=name, reason="timeout").inc()
            raise


REGISTRY = ToolRegistry()


def _load_tools() -> None:
    # Imported for side effects: each tool group registers its specs once.
    from app.tools import graph_tools, procurement_tools  # noqa: F401


def get_registry() -> ToolRegistry:
    _load_tools()  # idempotent: modules register their specs once on first import
    return REGISTRY
