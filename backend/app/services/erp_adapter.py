"""ERP write adapter. Default is a SANDBOX that writes only to erp_sandbox_records in this database.

Real ERP connectors are out of scope; ERP_WRITE_MODE=disabled (required in production) refuses every write.
Fault modes (non-production only) simulate permanent errors and timeouts after the write (unknown outcome).
"""
from __future__ import annotations

import asyncio
import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import ErpSandboxRecord


class PermanentAdapterError(Exception):
    """Non-retryable rejection from the target system."""


class ErpSandboxAdapter:
    def __init__(self, session: AsyncSession, tenant_id: uuid.UUID, *, write_mode: str = "sandbox",
                 fault_mode: str = "none"):
        self.s, self.t = session, tenant_id
        self.write_mode = write_mode
        self.fault_mode = fault_mode

    async def submit(self, idempotency_key: str, payload: dict) -> str:
        if self.write_mode != "sandbox":
            raise PermanentAdapterError("ERP writes are disabled for this environment (read-only adapter)")
        if self.fault_mode == "permanent":
            raise PermanentAdapterError("sandbox rejected the change (injected permanent fault)")
        existing = await self.lookup(idempotency_key)
        if existing is not None:  # the same key always maps to the same ERP record
            return existing.external_ref
        external_ref = f"SIM-PO-{uuid.uuid4().hex[:10].upper()}"
        self.s.add(ErpSandboxRecord(id=uuid.uuid4(), idempotency_key=idempotency_key, tenant_id=self.t,
                                    payload=payload, external_ref=external_ref))
        await self.s.flush()
        if self.fault_mode == "timeout_after_write":
            # The write has happened but the caller never hears back: the classic unknown outcome.
            await asyncio.sleep(3600)
        return external_ref

    async def lookup(self, idempotency_key: str) -> ErpSandboxRecord | None:
        from sqlalchemy import select
        return (await self.s.execute(select(ErpSandboxRecord).where(
            ErpSandboxRecord.idempotency_key == idempotency_key, ErpSandboxRecord.tenant_id == self.t))).scalar_one_or_none()
