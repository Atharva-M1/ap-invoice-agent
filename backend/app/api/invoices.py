"""Invoice CRUD + processing + reviewer actions."""

from __future__ import annotations

import logging
from datetime import UTC, datetime
from pathlib import Path
from typing import Annotated
from uuid import UUID

from fastapi import (
    APIRouter,
    BackgroundTasks,
    Depends,
    File,
    HTTPException,
    Query,
    UploadFile,
)
from fastapi.responses import FileResponse
from pydantic import BaseModel
from sqlalchemy import desc, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.agent.graph import run_agent
from app.api.deps import get_db
from app.config import get_settings
from app.db.models import AuditLog, Invoice, MatchResult, Vendor
from app.services.storage import save_invoice_bytes

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/invoices", tags=["invoices"])


# ---------- response models -------------------------------------------------

class InvoiceSummary(BaseModel):
    id: UUID
    invoice_number: str
    vendor_id: UUID | None
    vendor_name: str | None = None
    po_id: UUID | None
    status: str
    total_amount: float | None
    currency: str | None
    uploaded_at: datetime
    processed_at: datetime | None
    match_outcome: str | None = None
    decision: str | None = None


class InvoiceListResponse(BaseModel):
    items: list[InvoiceSummary]
    total: int
    page: int
    page_size: int


class MatchResultRead(BaseModel):
    match_outcome: str
    decision: str
    confidence: float
    justification: str
    exceptions: list[dict]
    created_at: datetime


class InvoiceDetail(InvoiceSummary):
    raw_pdf_path: str
    extracted_data: dict | None
    trace_id: str | None
    trace_url: str | None
    match_result: MatchResultRead | None
    audit: list[dict]


class ActionRequest(BaseModel):
    actor: str
    note: str | None = None


class RejectRequest(BaseModel):
    actor: str
    reason: str


# ---------- helpers ---------------------------------------------------------

def _trace_url(trace_id: str | None) -> str | None:
    if not trace_id:
        return None
    return f"{get_settings().langfuse_host}/trace/{trace_id}"


def _to_summary(inv: Invoice, vendor_name: str | None, match: MatchResult | None) -> InvoiceSummary:
    return InvoiceSummary(
        id=inv.id,
        invoice_number=inv.invoice_number,
        vendor_id=inv.vendor_id,
        vendor_name=vendor_name,
        po_id=inv.po_id,
        status=inv.status,
        total_amount=float(inv.total_amount) if inv.total_amount is not None else None,
        currency=inv.currency,
        uploaded_at=inv.uploaded_at,
        processed_at=inv.processed_at,
        match_outcome=match.match_outcome if match else None,
        decision=match.decision if match else None,
    )


# ---------- endpoints -------------------------------------------------------

@router.post("", response_model=InvoiceSummary, status_code=201)
async def upload_invoice(
    background: BackgroundTasks,
    file: Annotated[UploadFile, File(...)],
    auto_process: bool = Query(default=True, description="Kick off agent processing immediately"),
    db: AsyncSession = Depends(get_db),
):
    if not file.filename or not file.filename.lower().endswith(".pdf"):
        raise HTTPException(status_code=400, detail="Only PDF files accepted")
    data = await file.read()
    if not data:
        raise HTTPException(status_code=400, detail="Empty file")

    stored_path = save_invoice_bytes(data)
    inv = Invoice(
        invoice_number=f"PENDING-{stored_path.stem[:8]}",
        raw_pdf_path=str(stored_path),
        status="uploaded",
    )
    db.add(inv)
    await db.flush()
    db.add(AuditLog(
        entity_type="invoice", entity_id=inv.id, action="uploaded", actor="api",
        payload={"filename": file.filename, "size_bytes": len(data)},
    ))
    await db.commit()
    await db.refresh(inv)

    if auto_process:
        background.add_task(_run_agent_safe, str(inv.id), str(stored_path))
        inv.status = "extracting"
        db.add(inv)
        await db.commit()
        await db.refresh(inv)

    return _to_summary(inv, None, None)


async def _run_agent_safe(invoice_id: str, pdf_path: str) -> None:
    try:
        await run_agent(invoice_id, pdf_path)
    except Exception as exc:  # noqa: BLE001
        logger.exception("Agent failed for invoice %s", invoice_id)
        async with __import__("app.db.session", fromlist=["SessionLocal"]).SessionLocal() as session:
            inv = await session.get(Invoice, UUID(invoice_id))
            if inv:
                inv.status = "failed"
                session.add(AuditLog(
                    entity_type="invoice", entity_id=inv.id,
                    action="agent_failed", actor="agent",
                    payload={"error": repr(exc)},
                ))
                await session.commit()


@router.post("/{invoice_id}/process", response_model=InvoiceSummary)
async def process_invoice(
    invoice_id: UUID,
    background: BackgroundTasks,
    db: AsyncSession = Depends(get_db),
):
    inv = await db.get(Invoice, invoice_id)
    if not inv:
        raise HTTPException(404, "Invoice not found")
    if inv.status in {"extracting", "matching"}:
        raise HTTPException(409, f"Invoice already processing (status={inv.status})")
    inv.status = "extracting"
    db.add(AuditLog(
        entity_type="invoice", entity_id=inv.id,
        action="reprocess_requested", actor="api", payload={},
    ))
    await db.commit()
    await db.refresh(inv)
    background.add_task(_run_agent_safe, str(inv.id), inv.raw_pdf_path)
    return _to_summary(inv, None, None)


@router.get("", response_model=InvoiceListResponse)
async def list_invoices(
    status_: Annotated[str | None, Query(alias="status")] = None,
    vendor_id: UUID | None = None,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
):
    stmt = (
        select(Invoice, Vendor.name, MatchResult)
        .outerjoin(Vendor, Vendor.id == Invoice.vendor_id)
        .outerjoin(MatchResult, MatchResult.invoice_id == Invoice.id)
        .order_by(desc(Invoice.uploaded_at))
    )
    count_stmt = select(func.count(Invoice.id))
    if status_:
        stmt = stmt.where(Invoice.status == status_)
        count_stmt = count_stmt.where(Invoice.status == status_)
    if vendor_id:
        stmt = stmt.where(Invoice.vendor_id == vendor_id)
        count_stmt = count_stmt.where(Invoice.vendor_id == vendor_id)

    total = (await db.execute(count_stmt)).scalar_one()
    stmt = stmt.offset((page - 1) * page_size).limit(page_size)
    result = await db.execute(stmt)
    rows = result.all()
    items = [_to_summary(inv, vname, mr) for inv, vname, mr in rows]
    return InvoiceListResponse(items=items, total=total, page=page, page_size=page_size)


@router.get("/{invoice_id}", response_model=InvoiceDetail)
async def get_invoice(invoice_id: UUID, db: AsyncSession = Depends(get_db)):
    stmt = (
        select(Invoice)
        .where(Invoice.id == invoice_id)
        .options(selectinload(Invoice.match_result))
    )
    inv = (await db.execute(stmt)).scalar_one_or_none()
    if inv is None:
        raise HTTPException(404, "Invoice not found")

    vendor_name = None
    if inv.vendor_id:
        v = await db.get(Vendor, inv.vendor_id)
        vendor_name = v.name if v else None

    audit_stmt = (
        select(AuditLog)
        .where(AuditLog.entity_type == "invoice", AuditLog.entity_id == invoice_id)
        .order_by(AuditLog.created_at)
    )
    audit_rows = list((await db.execute(audit_stmt)).scalars())
    audit_payload = [
        {
            "action": a.action,
            "actor": a.actor,
            "payload": a.payload,
            "created_at": a.created_at.isoformat(),
        }
        for a in audit_rows
    ]

    mr = inv.match_result
    mr_read: MatchResultRead | None = None
    if mr is not None:
        mr_read = MatchResultRead(
            match_outcome=mr.match_outcome,
            decision=mr.decision,
            confidence=float(mr.confidence),
            justification=mr.justification,
            exceptions=mr.exceptions,
            created_at=mr.created_at,
        )

    summary = _to_summary(inv, vendor_name, mr)
    return InvoiceDetail(
        **summary.model_dump(),
        raw_pdf_path=inv.raw_pdf_path,
        extracted_data=inv.extracted_data,
        trace_id=inv.trace_id,
        trace_url=_trace_url(inv.trace_id),
        match_result=mr_read,
        audit=audit_payload,
    )


@router.get("/{invoice_id}/pdf")
async def get_invoice_pdf(invoice_id: UUID, db: AsyncSession = Depends(get_db)):
    inv = await db.get(Invoice, invoice_id)
    if inv is None:
        raise HTTPException(404, "Invoice not found")
    path = Path(inv.raw_pdf_path)
    if not path.exists():
        raise HTTPException(404, "PDF file missing on disk")
    return FileResponse(path, media_type="application/pdf", filename=f"{inv.invoice_number}.pdf")


@router.post("/{invoice_id}/approve", response_model=InvoiceSummary)
async def approve_invoice(
    invoice_id: UUID, body: ActionRequest, db: AsyncSession = Depends(get_db)
):
    inv = await db.get(Invoice, invoice_id)
    if inv is None:
        raise HTTPException(404, "Invoice not found")
    if inv.status not in {"pending_review", "auto_approved"}:
        raise HTTPException(409, f"Cannot approve invoice with status {inv.status}")
    inv.status = "approved"
    inv.processed_at = inv.processed_at or datetime.now(UTC)
    db.add(AuditLog(
        entity_type="invoice", entity_id=inv.id, action="approved",
        actor=body.actor, payload={"note": body.note},
    ))
    await db.commit()
    await db.refresh(inv)

    v = await db.get(Vendor, inv.vendor_id) if inv.vendor_id else None
    mr = (await db.execute(
        select(MatchResult).where(MatchResult.invoice_id == inv.id)
    )).scalar_one_or_none()
    return _to_summary(inv, v.name if v else None, mr)


@router.post("/{invoice_id}/reject", response_model=InvoiceSummary)
async def reject_invoice(
    invoice_id: UUID, body: RejectRequest, db: AsyncSession = Depends(get_db)
):
    inv = await db.get(Invoice, invoice_id)
    if inv is None:
        raise HTTPException(404, "Invoice not found")
    if inv.status in {"approved"}:
        raise HTTPException(409, f"Cannot reject invoice with status {inv.status}")
    inv.status = "rejected"
    inv.processed_at = inv.processed_at or datetime.now(UTC)
    db.add(AuditLog(
        entity_type="invoice", entity_id=inv.id, action="rejected",
        actor=body.actor, payload={"reason": body.reason},
    ))
    await db.commit()
    await db.refresh(inv)

    v = await db.get(Vendor, inv.vendor_id) if inv.vendor_id else None
    mr = (await db.execute(
        select(MatchResult).where(MatchResult.invoice_id == inv.id)
    )).scalar_one_or_none()
    return _to_summary(inv, v.name if v else None, mr)
