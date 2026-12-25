"""Risk intake, entity linking (Entity Resolution Agent), ingestion pipeline runs, and similarity search."""
from __future__ import annotations

import uuid
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.entity_resolution_agent import (
    DEFAULT_THRESHOLD,
    EntityResolutionResult,
    resolve,
)
from app.agents.risk_signal_agent import classify
from app.core.policy import Principal
from app.db import models as m
from app.db.repositories import DocumentRepo, GraphRepo, IngestionRepo, RiskRepo
from app.domain.schemas import RiskEventIn
from app.embeddings import embed
from app.ingestion.pipeline import chunk, embed_chunks, load_text_files
from app.llm.client import get_llm
from app.services.audit import record
from app.services.common import canonical_hash


def utcnow() -> datetime:
    return datetime.now(UTC)


async def link_candidates(session: AsyncSession, tenant: uuid.UUID, text: str, *, limit: int = 5,
                          threshold: float = DEFAULT_THRESHOLD) -> EntityResolutionResult:
    """Explicit name mentions score 0.9+; otherwise vector similarity over node embeddings."""
    repo = GraphRepo(session, tenant)
    lowered = text.lower()
    scored: dict[uuid.UUID, tuple[str, str, str, str, float]] = {}
    for node, sim in await repo.search_nodes(embed(text), None, 30):
        scored[node.id] = (str(node.id), node.external_key, node.kind, node.name, sim)
    all_nodes = (await session.execute(select(m.GraphNode).where(m.GraphNode.tenant_id == tenant))).scalars().all()
    for node in all_nodes:
        if node.name.lower() in lowered or node.external_key.lower() in lowered:
            prev = scored.get(node.id, (str(node.id), node.external_key, node.kind, node.name, 0.0))
            scored[node.id] = (prev[0], prev[1], prev[2], prev[3], max(prev[4], 0.92))
    return resolve(text, list(scored.values()), threshold=threshold, limit=limit)


async def create_risk_event(session: AsyncSession, principal: Principal, payload: RiskEventIn, correlation_id: str) -> dict:
    tenant = uuid.UUID(principal.tenant_id)
    repo = RiskRepo(session, tenant)
    text = f"{payload.title}. {payload.description}"
    evidence = await repo.add_evidence(kind=payload.source_kind, ref=payload.source_ref,
                                       content_hash=canonical_hash(payload.model_dump(mode="json")),
                                       event_time=payload.event_time)
    signal = classify(payload.title, payload.description, payload.severity, payload.event_time, utcnow(), get_llm())
    risk = await repo.add_risk_event(title=payload.title, kind=payload.kind, severity=payload.severity,
                                     description=payload.description, event_time=payload.event_time,
                                     source_id=evidence.id, embedding=embed(text), created_by=principal.subject)
    linked = await link_candidates(session, tenant, text)
    for c in linked.candidates[:3]:
        await repo.add_link(risk.id, uuid.UUID(c.node_id), c.confidence)
    await record(session, principal, tenant_id=tenant, action="risk.create", resource_type="risk_event",
                 resource_id=risk.id, decision="allow", outcome="succeeded", correlation_id=correlation_id,
                 details={"kind": payload.kind, "severity": payload.severity, "links": len(linked.candidates[:3]),
                          "prompt_injection_suspected": signal.prompt_injection_suspected})
    return {
        "id": str(risk.id), "title": risk.title, "kind": risk.kind, "severity": risk.severity,
        "event_time": risk.event_time.isoformat(), "signal_label": signal.label,
        "prompt_injection_suspected": signal.prompt_injection_suspected,
        "linked_nodes": [c.model_dump(mode="json") | {"match_status": "suggested", "evidence_ref": ref}
                         for c, ref in zip(linked.candidates[:3], linked.evidence_refs[:3])],
        "untrusted_content_note": "Event text is untrusted data. It never authorises actions.",
    }


async def run_ingestion(session: AsyncSession, principal: Principal, correlation_id: str) -> dict:
    tenant = uuid.UUID(principal.tenant_id)
    runs = IngestionRepo(session, tenant)
    run = await runs.start("supplier_notices")
    loaded_count = chunk_count = 0
    try:
        docs = DocumentRepo(session, tenant)
        for item, chunks in embed_chunks(chunk(load_text_files())):
            existing = (await session.execute(select(m.EvidenceSource).where(
                m.EvidenceSource.tenant_id == tenant, m.EvidenceSource.content_hash == item.content_hash))).scalars().first()
            if existing is not None:
                continue
            kind = "supplier_notice" if item.title.startswith("supplier") else (
                "geo_feed" if item.title.startswith("geo") else "logistics_feed")
            ev = await RiskRepo(session, tenant).add_evidence(kind=kind, ref=item.ref, content_hash=item.content_hash, event_time=None)
            chunk_count += await docs.add_chunks(ev.id, item.title, chunks)
            loaded_count += 1
        run.status, run.documents_loaded, run.chunks_written, run.finished_at = "succeeded", loaded_count, chunk_count, utcnow()
    except Exception as exc:
        run.status, run.error, run.finished_at = "failed", str(exc)[:500], utcnow()
        await session.flush()
        raise
    await record(session, principal, tenant_id=tenant, action="ingestion.run", resource_type="ingestion_run",
                 resource_id=run.id, decision="allow", outcome="succeeded", correlation_id=correlation_id,
                 details={"documents_loaded": loaded_count, "chunks_written": chunk_count})
    return {"id": str(run.id), "status": run.status, "documents_loaded": loaded_count, "chunks_written": chunk_count}


async def search_documents(session: AsyncSession, principal: Principal, query: str, limit: int) -> list[dict]:
    tenant = uuid.UUID(principal.tenant_id)
    hits = await DocumentRepo(session, tenant).search(embed(query), limit)
    return [{"title": d.title, "chunk_index": d.chunk_index, "score": round(s, 4),
             "content": d.content[:400]} for d, s in hits]
