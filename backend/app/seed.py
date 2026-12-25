"""Idempotent demo seeding from deterministic synthetic fixtures. Never contacts external systems."""
from __future__ import annotations

import json
import uuid
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy import select

from app.core.policy import Principal
from app.db import models as m
from app.db.session import get_sessionmaker
from app.domain.schemas import EdgeIn, GraphImportIn, NodeIn, Provenance
from app.services import graph_service

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"
TENANTS = {"acme-manufacturing": "Acme Manufacturing (synthetic)", "globex-logistics": "Globex Logistics (synthetic)"}
TENANT_IDS = {"acme-manufacturing": uuid.UUID("11111111-1111-4111-8111-111111111111"),
              "globex-logistics": uuid.UUID("22222222-2222-4222-8222-222222222222")}


def _import_payload(data: dict) -> GraphImportIn:
    valid_from = datetime.fromisoformat(data["valid_from"])
    nodes = [NodeIn(key=n["key"], kind=n["kind"], name=n["name"], attributes=n.get("attributes", {})) for n in data["nodes"]]
    edges = [EdgeIn(source=e["source"], target=e["target"], type=e["type"], status=e.get("status", "confirmed"),
                    confidence=e["confidence"], valid_from=valid_from,
                    valid_to=datetime.fromisoformat(e["valid_to"]) if e.get("valid_to") else None)
             for e in data["edges"]]
    return GraphImportIn(source_name=data["source_name"], nodes=nodes, edges=edges,
                         provenance=Provenance(source_kind="fixture", source_ref=f"fixture://{data['source_name']}",
                                               ingested_at=datetime.now(UTC), event_time=valid_from))


async def seed_demo_data() -> None:
    maker = get_sessionmaker()
    async with maker() as session:
        for slug, name in TENANTS.items():
            tid = TENANT_IDS[slug]
            if await session.get(m.Tenant, tid) is None:
                session.add(m.Tenant(id=tid, slug=slug, name=name))
        await session.commit()

    for fname, slug in (("supply_chain_demo.json", "acme-manufacturing"), ("tenant_b_small.json", "globex-logistics")):
        data = json.loads((FIXTURES / fname).read_text(encoding="utf-8"))
        async with maker() as session:
            existing = await session.scalar(select(m.GraphSnapshot.id).where(m.GraphSnapshot.tenant_id == TENANT_IDS[slug]).limit(1))
            if existing is not None:
                continue
            principal = Principal(subject="seed@fixtures.local", tenant_id=str(TENANT_IDS[slug]), roles=frozenset({"analyst"}))
            await graph_service.import_graph(session, principal, _import_payload(data), correlation_id="seed")
            await session.commit()

    from app.domain.schemas import RiskEventIn
    from app.services import risk_service
    async with maker() as session:
        acme = TENANT_IDS["acme-manufacturing"]
        has_risks = await session.scalar(select(m.RiskEvent.id).where(m.RiskEvent.tenant_id == acme).limit(1))
        if has_risks is None:
            principal = Principal(subject="seed@fixtures.local", tenant_id=str(acme), roles=frozenset({"analyst"}))
            for r in json.loads((FIXTURES / "risk_events.json").read_text(encoding="utf-8")):
                payload = RiskEventIn(title=r["title"], kind=r["kind"], severity=r["severity"], description=r["description"],
                                      event_time=datetime.fromisoformat(r["event_time"]), source_kind=r["source_kind"],
                                      source_ref=r["source_ref"])
                await risk_service.create_risk_event(session, principal, payload, correlation_id="seed")
            await session.commit()
