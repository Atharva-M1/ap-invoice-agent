"""Deterministic 3-way match: invoice <-> PO <-> GRN."""

from __future__ import annotations

import logging
from decimal import Decimal

from app.agent.state import AgentState
from app.agent.tools import check_duplicate_invoice
from app.config import get_settings
from app.db.session import SessionLocal
from app.schemas.match import LineException, MatchReport

logger = logging.getLogger(__name__)


def _aggregate_received(grns) -> dict[str, Decimal]:
    """Sum qty_received per po_line_id across all GRNs for a PO."""
    totals: dict[str, Decimal] = {}
    for grn in grns:
        for rl in grn.received_lines:
            line_id = str(rl["po_line_id"])
            qty = Decimal(str(rl["qty_received"]))
            totals[line_id] = totals.get(line_id, Decimal("0")) + qty
    return totals


def _pct_variance(actual: Decimal, expected: Decimal) -> Decimal:
    if expected == 0:
        return Decimal("0") if actual == 0 else Decimal("9999")
    return ((actual - expected) / expected * Decimal("100")).copy_abs()


async def three_way_match(state: AgentState) -> AgentState:
    settings = get_settings()
    extracted = state["extracted"]
    vendor = state.get("vendor")
    po = state.get("po")
    grns = state.get("grns", [])

    exceptions: list[LineException] = []
    max_price_var = Decimal("0")
    po_total = po.total_amount if po else Decimal("0")
    po_line_count = len(po.lines) if po else 0

    # ---- Vendor checks ----
    if vendor is None:
        exceptions.append(LineException(
            type="vendor_not_found",
            severity="high",
            details=f"Vendor '{extracted.vendor_name}' not in master data.",
        ))
    elif not vendor.is_approved:
        exceptions.append(LineException(
            type="unauthorized_vendor",
            severity="high",
            details=f"Vendor '{vendor.name}' is flagged as unauthorized (is_approved=false).",
        ))

    # ---- Duplicate check ----
    is_duplicate = False
    if vendor is not None:
        async with SessionLocal() as session:
            is_duplicate = await check_duplicate_invoice(session, vendor.id, extracted.invoice_number)
        if is_duplicate:
            exceptions.append(LineException(
                type="duplicate_invoice",
                severity="high",
                details=f"Invoice {extracted.invoice_number} already processed for this vendor.",
            ))

    # ---- PO presence ----
    if po is None:
        exceptions.append(LineException(
            type="missing_po",
            severity="high",
            details=(
                f"PO '{extracted.po_number}' not found."
                if extracted.po_number else "Invoice does not cite a PO number."
            ),
        ))
    else:
        # ---- GRN presence ----
        received_by_line = _aggregate_received(grns)
        if not grns:
            exceptions.append(LineException(
                type="missing_grn",
                severity="medium",
                details=f"No goods receipt recorded against PO {po.po_number}.",
            ))

        # ---- Line-by-line price + qty checks ----
        po_lines_by_sku = {ln.sku: ln for ln in po.lines}
        po_lines_by_line_no = {ln.line_number: ln for ln in po.lines}

        for inv_line in extracted.lines:
            po_line = None
            if inv_line.sku and inv_line.sku in po_lines_by_sku:
                po_line = po_lines_by_sku[inv_line.sku]
            elif inv_line.line_number in po_lines_by_line_no:
                po_line = po_lines_by_line_no[inv_line.line_number]

            if po_line is None:
                exceptions.append(LineException(
                    type="line_count_mismatch",
                    severity="medium",
                    line_number=inv_line.line_number,
                    sku=inv_line.sku,
                    details=f"Invoice line {inv_line.line_number} (SKU {inv_line.sku}) has no PO counterpart.",
                ))
                continue

            # Price variance
            var_pct = _pct_variance(inv_line.unit_price, po_line.unit_price)
            if var_pct > max_price_var:
                max_price_var = var_pct
            if var_pct > settings.match_price_tolerance_pct:
                exceptions.append(LineException(
                    type="price_variance",
                    severity="medium" if var_pct <= Decimal("5") else "high",
                    line_number=inv_line.line_number,
                    sku=po_line.sku,
                    details=(
                        f"Unit price ${inv_line.unit_price} vs PO ${po_line.unit_price} "
                        f"({var_pct:.2f}% variance)."
                    ),
                    expected=str(po_line.unit_price),
                    actual=str(inv_line.unit_price),
                ))

            # Qty vs received (qty_short = invoice > received)
            qty_received = received_by_line.get(str(po_line.id), Decimal("0"))
            if grns and inv_line.qty > qty_received:
                exceptions.append(LineException(
                    type="qty_short",
                    severity="high",
                    line_number=inv_line.line_number,
                    sku=po_line.sku,
                    details=(
                        f"Invoiced qty {inv_line.qty} exceeds received qty {qty_received}."
                    ),
                    expected=str(qty_received),
                    actual=str(inv_line.qty),
                ))
            # Qty over ordered (separate signal)
            if inv_line.qty > po_line.qty_ordered:
                # qty_short already raised for the GRN case; only raise qty_over if no GRN
                if not grns:
                    exceptions.append(LineException(
                        type="qty_over",
                        severity="medium",
                        line_number=inv_line.line_number,
                        sku=po_line.sku,
                        details=(
                            f"Invoiced qty {inv_line.qty} exceeds PO ordered qty {po_line.qty_ordered}."
                        ),
                        expected=str(po_line.qty_ordered),
                        actual=str(inv_line.qty),
                    ))

        # ---- Line count mismatch ----
        if len(extracted.lines) != len(po.lines):
            exceptions.append(LineException(
                type="line_count_mismatch",
                severity="low",
                details=f"Invoice has {len(extracted.lines)} lines, PO has {len(po.lines)}.",
            ))

    report = MatchReport(
        vendor_id=vendor.id if vendor else None,
        po_id=po.id if po else None,
        is_authorized_vendor=bool(vendor and vendor.is_approved),
        po_found=po is not None,
        has_grn=bool(grns),
        is_duplicate=is_duplicate,
        line_count_invoice=len(extracted.lines),
        line_count_po=po_line_count,
        invoice_total=extracted.total,
        po_total=po_total,
        max_price_variance_pct=max_price_var.quantize(Decimal("0.01")),
        exceptions=exceptions,
    )
    logger.info(
        "match: outcome=%s exceptions=%d max_price_var=%s%%",
        report.primary_outcome, len(exceptions), report.max_price_variance_pct,
    )
    return {**state, "match_report": report, "match_outcome": report.primary_outcome}
