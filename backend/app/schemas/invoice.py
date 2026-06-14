from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Any
from uuid import UUID

from pydantic import BaseModel


class InvoiceRead(BaseModel):
    id: UUID
    invoice_number: str
    vendor_id: UUID | None
    po_id: UUID | None
    raw_pdf_path: str
    extracted_data: dict[str, Any] | None
    status: str
    total_amount: Decimal | None
    currency: str | None
    uploaded_at: datetime
    processed_at: datetime | None
    trace_id: str | None

    class Config:
        from_attributes = True
