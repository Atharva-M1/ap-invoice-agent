from __future__ import annotations

from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import BaseModel


ExceptionType = Literal[
    "clean_match",
    "price_variance",
    "qty_short",
    "qty_over",
    "missing_grn",
    "missing_po",
    "unauthorized_vendor",
    "duplicate_invoice",
    "vendor_not_found",
    "line_count_mismatch",
    "total_mismatch",
]


class LineException(BaseModel):
    type: ExceptionType
    severity: Literal["low", "medium", "high"]
    line_number: int | None = None
    sku: str | None = None
    details: str
    expected: str | None = None
    actual: str | None = None


class MatchReport(BaseModel):
    """Result of deterministic 3-way match."""
    vendor_id: UUID | None = None
    po_id: UUID | None = None
    is_authorized_vendor: bool
    po_found: bool
    has_grn: bool
    is_duplicate: bool
    line_count_invoice: int
    line_count_po: int
    invoice_total: Decimal
    po_total: Decimal
    max_price_variance_pct: Decimal
    exceptions: list[LineException]

    @property
    def clean(self) -> bool:
        return len(self.exceptions) == 0

    @property
    def primary_outcome(self) -> ExceptionType:
        if self.clean:
            return "clean_match"
        # Severity priority: reject signals first
        priority = [
            "unauthorized_vendor",
            "missing_po",
            "duplicate_invoice",
            "missing_grn",
            "qty_short",
            "qty_over",
            "price_variance",
            "line_count_mismatch",
            "total_mismatch",
            "vendor_not_found",
        ]
        for p in priority:
            for e in self.exceptions:
                if e.type == p:
                    return p  # type: ignore[return-value]
        return self.exceptions[0].type
