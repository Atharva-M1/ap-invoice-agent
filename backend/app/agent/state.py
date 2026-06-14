from __future__ import annotations

from typing import TypedDict
from uuid import UUID

from app.db.models import GoodsReceipt, PurchaseOrder, Vendor
from app.schemas.llm import ExtractedInvoice
from app.schemas.match import MatchReport


class AgentState(TypedDict, total=False):
    invoice_id: str
    pdf_path: str

    extracted: ExtractedInvoice | None
    vendor: Vendor | None
    po: PurchaseOrder | None
    grns: list[GoodsReceipt]

    match_report: MatchReport | None
    match_outcome: str | None
    decision: str | None
    confidence: float | None
    justification: str | None

    trace_id: str | None
    errors: list[str]
