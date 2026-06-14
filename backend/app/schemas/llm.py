"""Pydantic schemas the LLM must return (structured outputs)."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from pydantic import BaseModel, Field


class ExtractedLine(BaseModel):
    line_number: int
    sku: str | None = None
    description: str
    qty: Decimal
    unit_price: Decimal
    line_total: Decimal


class ExtractedInvoice(BaseModel):
    vendor_name: str
    invoice_number: str
    invoice_date: date
    po_number: str | None = None
    currency: str = "USD"
    subtotal: Decimal
    tax: Decimal = Field(default=Decimal("0"))
    total: Decimal
    lines: list[ExtractedLine]


class ClassifiedException(BaseModel):
    """Output of the exception-classification node."""
    primary_exception_type: str  # matches match_outcome enum
    severity: str  # low|medium|high
    justification: str
