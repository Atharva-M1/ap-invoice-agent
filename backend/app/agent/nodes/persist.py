"""Persist agent results: invoices row update + match_results insert + audit log."""

from __future__ import annotations

import logging
from datetime import UTC, datetime
from decimal import Decimal
from uuid import UUID

from sqlalchemy import select

from app.agent.state import AgentState
from app.db.models import AuditLog, Invoice, MatchResult
from app.db.session import SessionLocal

logger = logging.getLogger(__name__)

DECISION_TO_STATUS = {
    "auto_approve": "auto_approved",
    "route_clerk": "pending_review",
    "route_manager": "pending_review",
    "reject": "rejected",
}


async def persist(state: AgentState) -> AgentState:
    invoice_id = UUID(state["invoice_id"])
    extracted = state["extracted"]
    report = state["match_report"]
    decision = state["decision"]
    outcome = state["match_outcome"]
    confidence = state.get("confidence", 0.8)
    justification = state.get("justification", "")
    trace_id = state.get("trace_id")

    new_status = DECISION_TO_STATUS.get(decision, "pending_review")

    async with SessionLocal() as session:
        invoice = await session.get(Invoice, invoice_id)
        if invoice is None:
            raise RuntimeError(f"Invoice {invoice_id} not found")

        invoice.status = new_status
        invoice.processed_at = datetime.now(UTC)
        invoice.total_amount = extracted.total
        invoice.currency = extracted.currency
        invoice.invoice_number = extracted.invoice_number
        if report.vendor_id:
            invoice.vendor_id = report.vendor_id
        if report.po_id:
            invoice.po_id = report.po_id
        invoice.extracted_data = extracted.model_dump(mode="json")
        if trace_id:
            invoice.trace_id = trace_id

        # Upsert match_result
        existing_mr = await session.execute(
            select(MatchResult).where(MatchResult.invoice_id == invoice_id)
        )
        mr = existing_mr.scalar_one_or_none()
        exceptions_payload = [e.model_dump(mode="json") for e in report.exceptions]
        if mr is None:
            mr = MatchResult(
                invoice_id=invoice_id,
                match_outcome=outcome,
                exceptions=exceptions_payload,
                decision=decision,
                confidence=Decimal(str(round(float(confidence), 3))),
                justification=justification,
            )
            session.add(mr)
        else:
            mr.match_outcome = outcome
            mr.exceptions = exceptions_payload
            mr.decision = decision
            mr.confidence = Decimal(str(round(float(confidence), 3)))
            mr.justification = justification

        session.add(AuditLog(
            entity_type="invoice",
            entity_id=invoice_id,
            action=f"agent_{decision}",
            actor="agent",
            payload={
                "outcome": outcome,
                "confidence": float(confidence),
                "trace_id": trace_id,
                "exception_count": len(report.exceptions),
            },
        ))

        await session.commit()

    logger.info("persist: invoice=%s status=%s decision=%s", invoice_id, new_status, decision)
    return state
