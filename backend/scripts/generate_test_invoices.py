"""Generate 30 synthetic invoice PDFs + golden_labels.json for evaluation.

Categories (from PLAN.md §8):
  - 15 clean match           -> auto_approve / clean_match
  - 3 price variance (<=2%)  -> auto_approve / clean_match (within tolerance)
  - 3 price variance (3-8%)  -> route_clerk / price_variance
  - 3 qty short              -> route_manager / qty_short
  - 3 missing GRN            -> route_manager / missing_grn
  - 2 unauthorized vendor    -> reject / unauthorized_vendor
  - 1 missing PO             -> reject / missing_po

Pulls real seeded POs from the DB for categories that need a valid PO.
"""

from __future__ import annotations

import asyncio
import json
import random
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.pagesizes import LETTER
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.platypus import (
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.db.models import GoodsReceipt, POLine, PurchaseOrder, Vendor
from app.db.session import SessionLocal

SEED = 7
OUT_DIR = Path("tests/eval/golden_invoices")
LABELS_PATH = Path("tests/eval/golden_labels.json")


async def fetch_pos_with_grn(limit: int) -> list[tuple[PurchaseOrder, Vendor, list[POLine], list[GoodsReceipt]]]:
    """POs that are open + have at least one GRN covering all lines fully."""
    out = []
    async with SessionLocal() as session:
        stmt = (
            select(PurchaseOrder)
            .where(PurchaseOrder.status == "open")
            .options(selectinload(PurchaseOrder.lines), selectinload(PurchaseOrder.grns))
        )
        result = await session.execute(stmt)
        for po in result.scalars():
            if not po.lines:
                continue
            # Only POs with a full-coverage GRN (sum of qty_received per line >= qty_ordered)
            line_totals: dict[str, Decimal] = {}
            for grn in po.grns:
                for rl in grn.received_lines:
                    line_totals[rl["po_line_id"]] = line_totals.get(
                        rl["po_line_id"], Decimal("0")
                    ) + Decimal(rl["qty_received"])
            if not all(line_totals.get(str(l.id), Decimal("0")) >= l.qty_ordered for l in po.lines):
                continue
            vendor = await session.get(Vendor, po.vendor_id)
            if not vendor or not vendor.is_approved:
                continue
            out.append((po, vendor, list(po.lines), list(po.grns)))
            if len(out) >= limit:
                break
    return out


async def fetch_pos_without_grn(limit: int) -> list[tuple[PurchaseOrder, Vendor, list[POLine]]]:
    out = []
    async with SessionLocal() as session:
        stmt = (
            select(PurchaseOrder)
            .where(PurchaseOrder.status == "open")
            .options(selectinload(PurchaseOrder.lines), selectinload(PurchaseOrder.grns))
        )
        result = await session.execute(stmt)
        for po in result.scalars():
            if po.grns or not po.lines:
                continue
            vendor = await session.get(Vendor, po.vendor_id)
            if not vendor or not vendor.is_approved:
                continue
            out.append((po, vendor, list(po.lines)))
            if len(out) >= limit:
                break
    return out


async def fetch_unauthorized_vendors_with_pos(limit: int) -> list[tuple[Vendor, list[POLine]]]:
    """Unauthorized vendors don't have POs in seed. Synthesize fake PO# but real-looking lines."""
    out = []
    async with SessionLocal() as session:
        stmt = select(Vendor).where(Vendor.is_approved.is_(False))
        result = await session.execute(stmt)
        unauth = list(result.scalars())[:limit]
        # Pull a few real lines from real POs to use as templates
        line_result = await session.execute(select(POLine).limit(20))
        template_lines = list(line_result.scalars())
        for v in unauth:
            out.append((v, template_lines))
    return out


def render_invoice_pdf(
    out_path: Path,
    *,
    vendor_name: str,
    vendor_address: str,
    invoice_number: str,
    invoice_date: date,
    po_number: str | None,
    lines: list[dict],
    subtotal: Decimal,
    tax: Decimal,
    total: Decimal,
    currency: str = "USD",
) -> None:
    doc = SimpleDocTemplate(
        str(out_path),
        pagesize=LETTER,
        leftMargin=0.6 * inch,
        rightMargin=0.6 * inch,
        topMargin=0.6 * inch,
        bottomMargin=0.6 * inch,
    )
    styles = getSampleStyleSheet()
    story = []

    story.append(Paragraph("<b><font size=18>INVOICE</font></b>", styles["Title"]))
    story.append(Spacer(1, 0.15 * inch))

    header_data = [
        [Paragraph(f"<b>{vendor_name}</b><br/>{vendor_address}", styles["Normal"]),
         Paragraph(
             f"<b>Invoice #:</b> {invoice_number}<br/>"
             f"<b>Date:</b> {invoice_date.isoformat()}<br/>"
             f"<b>PO #:</b> {po_number or 'N/A'}<br/>"
             f"<b>Currency:</b> {currency}",
             styles["Normal"],
         )],
    ]
    header_table = Table(header_data, colWidths=[3.5 * inch, 3.5 * inch])
    header_table.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP")]))
    story.append(header_table)
    story.append(Spacer(1, 0.25 * inch))

    line_rows = [["#", "SKU", "Description", "Qty", "Unit Price", "Line Total"]]
    for ln in lines:
        line_rows.append([
            str(ln["line_number"]),
            ln["sku"],
            ln["description"],
            f"{ln['qty']:.2f}",
            f"${ln['unit_price']:.2f}",
            f"${ln['line_total']:.2f}",
        ])
    line_table = Table(
        line_rows,
        colWidths=[0.4 * inch, 1.0 * inch, 3.1 * inch, 0.7 * inch, 0.9 * inch, 0.9 * inch],
    )
    line_table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1f2937")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 9),
        ("ALIGN", (3, 1), (-1, -1), "RIGHT"),
        ("GRID", (0, 0), (-1, -1), 0.25, colors.grey),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.whitesmoke, colors.white]),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
    ]))
    story.append(line_table)
    story.append(Spacer(1, 0.25 * inch))

    totals_rows = [
        ["Subtotal", f"${subtotal:.2f}"],
        ["Tax", f"${tax:.2f}"],
        ["Total", f"${total:.2f}"],
    ]
    totals_table = Table(totals_rows, colWidths=[1.2 * inch, 1.2 * inch], hAlign="RIGHT")
    totals_table.setStyle(TableStyle([
        ("FONTNAME", (0, -1), (-1, -1), "Helvetica-Bold"),
        ("LINEABOVE", (0, -1), (-1, -1), 0.75, colors.black),
        ("ALIGN", (1, 0), (1, -1), "RIGHT"),
        ("FONTSIZE", (0, 0), (-1, -1), 10),
    ]))
    story.append(totals_table)
    story.append(Spacer(1, 0.4 * inch))
    story.append(Paragraph("Thank you for your business.", styles["Italic"]))

    doc.build(story)


def lines_from_po(po_lines: list[POLine], *, price_adjust_pct: float = 0.0, qty_adjust: Decimal | None = None) -> tuple[list[dict], Decimal, Decimal, Decimal]:
    out_lines = []
    subtotal = Decimal("0")
    for line in po_lines:
        qty = line.qty_ordered if qty_adjust is None else qty_adjust
        unit_price = (line.unit_price * (Decimal("1") + Decimal(str(price_adjust_pct / 100)))).quantize(Decimal("0.0001"))
        line_total = (qty * unit_price).quantize(Decimal("0.01"))
        out_lines.append({
            "line_number": line.line_number,
            "sku": line.sku,
            "description": line.description,
            "qty": qty,
            "unit_price": unit_price,
            "line_total": line_total,
        })
        subtotal += line_total
    tax = Decimal("0.00")
    total = subtotal + tax
    return out_lines, subtotal.quantize(Decimal("0.01")), tax, total.quantize(Decimal("0.01"))


async def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    rng = random.Random(SEED)

    clean_pos = await fetch_pos_with_grn(15 + 3 + 3 + 3)  # need for clean + small-var + over-var + qty-short
    no_grn_pos = await fetch_pos_without_grn(3)
    unauthorized = await fetch_unauthorized_vendors_with_pos(2)

    if len(clean_pos) < 24:
        raise RuntimeError(f"Need >=24 POs with full GRN; got {len(clean_pos)}. Re-run seed?")
    if len(no_grn_pos) < 3:
        raise RuntimeError(f"Need >=3 POs without GRN; got {len(no_grn_pos)}. Re-run seed?")
    if len(unauthorized) < 2:
        raise RuntimeError("Need >=2 unauthorized vendors. Re-run seed?")

    labels: dict[str, dict] = {}
    counter = 1
    invoice_date_base = date(2026, 6, 1)

    def next_filename() -> tuple[str, Path]:
        nonlocal counter
        name = f"invoice_{counter:03d}.pdf"
        counter += 1
        return name, OUT_DIR / name

    # 15 clean
    for i in range(15):
        po, vendor, po_lines, _ = clean_pos[i]
        lines, subtotal, tax, total = lines_from_po(po_lines)
        name, path = next_filename()
        render_invoice_pdf(
            path,
            vendor_name=vendor.name,
            vendor_address=f"{rng.randint(100, 9999)} Market St, San Francisco, CA",
            invoice_number=f"INV-{rng.randint(10000, 99999)}",
            invoice_date=invoice_date_base + timedelta(days=i),
            po_number=po.po_number,
            lines=lines,
            subtotal=subtotal,
            tax=tax,
            total=total,
        )
        labels[name] = {
            "expected_decision": "auto_approve",
            "expected_outcome": "clean_match",
            "expected_line_items": len(lines),
            "expected_total": float(total),
            "expected_po_number": po.po_number,
            "expected_vendor_name": vendor.name,
            "category": "clean_match",
        }

    # 3 small price variance (≤2%) -> within tolerance -> auto_approve / clean_match
    for i in range(3):
        po, vendor, po_lines, _ = clean_pos[15 + i]
        pct = rng.uniform(0.5, 1.8)
        lines, subtotal, tax, total = lines_from_po(po_lines, price_adjust_pct=pct)
        name, path = next_filename()
        render_invoice_pdf(
            path,
            vendor_name=vendor.name,
            vendor_address=f"{rng.randint(100, 9999)} Broadway, New York, NY",
            invoice_number=f"INV-{rng.randint(10000, 99999)}",
            invoice_date=invoice_date_base + timedelta(days=20 + i),
            po_number=po.po_number,
            lines=lines,
            subtotal=subtotal,
            tax=tax,
            total=total,
        )
        labels[name] = {
            "expected_decision": "auto_approve",
            "expected_outcome": "clean_match",
            "expected_line_items": len(lines),
            "expected_total": float(total),
            "expected_po_number": po.po_number,
            "expected_vendor_name": vendor.name,
            "category": "price_variance_within_tolerance",
            "applied_price_pct": round(pct, 2),
        }

    # 3 over-tolerance price variance (3-8%) -> route_clerk if <=5% AND total<$10K, else route_manager.
    # Our seed POs tend to be large, so most route to manager. We label dynamically.
    for i in range(3):
        po, vendor, po_lines, _ = clean_pos[18 + i]
        pct = rng.uniform(3.5, 4.8)  # within the 3-8% band
        lines, subtotal, tax, total = lines_from_po(po_lines, price_adjust_pct=pct)
        expected_decision = "route_clerk" if (total < Decimal("10000")) else "route_manager"
        name, path = next_filename()
        render_invoice_pdf(
            path,
            vendor_name=vendor.name,
            vendor_address=f"{rng.randint(100, 9999)} Lake Shore Dr, Chicago, IL",
            invoice_number=f"INV-{rng.randint(10000, 99999)}",
            invoice_date=invoice_date_base + timedelta(days=30 + i),
            po_number=po.po_number,
            lines=lines,
            subtotal=subtotal,
            tax=tax,
            total=total,
        )
        labels[name] = {
            "expected_decision": expected_decision,
            "expected_outcome": "price_variance",
            "expected_line_items": len(lines),
            "expected_total": float(total),
            "expected_po_number": po.po_number,
            "expected_vendor_name": vendor.name,
            "category": "price_variance_over_tolerance",
            "applied_price_pct": round(pct, 2),
        }

    # 3 qty short: invoice qty > received qty (we bumped qty over PO qty so it exceeds receipt)
    for i in range(3):
        po, vendor, po_lines, _ = clean_pos[21 + i]
        # Invoice for qty_ordered * 1.5 -> exceeds receipt (which is at qty_ordered)
        adjusted_lines = []
        for ln in po_lines:
            adjusted_lines.append(POLine(
                id=ln.id,
                po_id=ln.po_id,
                line_number=ln.line_number,
                sku=ln.sku,
                description=ln.description,
                qty_ordered=(ln.qty_ordered * Decimal("1.5")).quantize(Decimal("0.001")),
                unit_price=ln.unit_price,
            ))
        lines, subtotal, tax, total = lines_from_po(adjusted_lines)
        name, path = next_filename()
        render_invoice_pdf(
            path,
            vendor_name=vendor.name,
            vendor_address=f"{rng.randint(100, 9999)} Peachtree St, Atlanta, GA",
            invoice_number=f"INV-{rng.randint(10000, 99999)}",
            invoice_date=invoice_date_base + timedelta(days=40 + i),
            po_number=po.po_number,
            lines=lines,
            subtotal=subtotal,
            tax=tax,
            total=total,
        )
        labels[name] = {
            "expected_decision": "route_manager",
            "expected_outcome": "qty_short",
            "expected_line_items": len(lines),
            "expected_total": float(total),
            "expected_po_number": po.po_number,
            "expected_vendor_name": vendor.name,
            "category": "qty_short",
        }

    # 3 missing GRN
    for i in range(3):
        po, vendor, po_lines = no_grn_pos[i]
        lines, subtotal, tax, total = lines_from_po(po_lines)
        name, path = next_filename()
        render_invoice_pdf(
            path,
            vendor_name=vendor.name,
            vendor_address=f"{rng.randint(100, 9999)} Beacon St, Boston, MA",
            invoice_number=f"INV-{rng.randint(10000, 99999)}",
            invoice_date=invoice_date_base + timedelta(days=50 + i),
            po_number=po.po_number,
            lines=lines,
            subtotal=subtotal,
            tax=tax,
            total=total,
        )
        labels[name] = {
            "expected_decision": "route_manager",
            "expected_outcome": "missing_grn",
            "expected_line_items": len(lines),
            "expected_total": float(total),
            "expected_po_number": po.po_number,
            "expected_vendor_name": vendor.name,
            "category": "missing_grn",
        }

    # 2 unauthorized vendor (use real-looking PO# but vendor is_approved=false)
    for i in range(2):
        vendor, template_lines = unauthorized[i]
        sample_lines = rng.sample(template_lines, k=min(3, len(template_lines)))
        adjusted = [POLine(
            id=l.id,
            po_id=l.po_id,
            line_number=idx + 1,
            sku=l.sku,
            description=l.description,
            qty_ordered=l.qty_ordered,
            unit_price=l.unit_price,
        ) for idx, l in enumerate(sample_lines)]
        lines, subtotal, tax, total = lines_from_po(adjusted)
        fake_po_number = f"PO-2026-{rng.randint(90000, 99999)}"  # bogus
        name, path = next_filename()
        render_invoice_pdf(
            path,
            vendor_name=vendor.name,
            vendor_address=f"{rng.randint(100, 9999)} Sunset Blvd, Los Angeles, CA",
            invoice_number=f"INV-{rng.randint(10000, 99999)}",
            invoice_date=invoice_date_base + timedelta(days=60 + i),
            po_number=fake_po_number,
            lines=lines,
            subtotal=subtotal,
            tax=tax,
            total=total,
        )
        labels[name] = {
            "expected_decision": "reject",
            "expected_outcome": "unauthorized_vendor",
            "expected_line_items": len(lines),
            "expected_total": float(total),
            "expected_po_number": fake_po_number,
            "expected_vendor_name": vendor.name,
            "category": "unauthorized_vendor",
        }

    # 1 missing PO: real-ish vendor, fake PO number
    po, vendor, po_lines, _ = clean_pos[0]
    sample_lines = rng.sample(po_lines, k=min(3, len(po_lines)))
    adjusted = [POLine(
        id=l.id, po_id=l.po_id, line_number=idx + 1,
        sku=l.sku, description=l.description,
        qty_ordered=l.qty_ordered, unit_price=l.unit_price,
    ) for idx, l in enumerate(sample_lines)]
    lines, subtotal, tax, total = lines_from_po(adjusted)
    fake_po_number = f"PO-2026-{rng.randint(80000, 89999)}"
    name, path = next_filename()
    render_invoice_pdf(
        path,
        vendor_name=vendor.name,
        vendor_address=f"{rng.randint(100, 9999)} Bay St, Toronto, ON",
        invoice_number=f"INV-{rng.randint(10000, 99999)}",
        invoice_date=invoice_date_base + timedelta(days=65),
        po_number=fake_po_number,
        lines=lines,
        subtotal=subtotal,
        tax=tax,
        total=total,
    )
    labels[name] = {
        "expected_decision": "reject",
        "expected_outcome": "missing_po",
        "expected_line_items": len(lines),
        "expected_total": float(total),
        "expected_po_number": fake_po_number,
        "expected_vendor_name": vendor.name,
        "category": "missing_po",
    }

    LABELS_PATH.write_text(json.dumps(labels, indent=2, sort_keys=True))
    print(f"Generated {counter - 1} PDFs into {OUT_DIR}")
    print(f"Labels written to {LABELS_PATH}")


if __name__ == "__main__":
    asyncio.run(main())
