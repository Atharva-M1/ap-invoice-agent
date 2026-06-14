"""Unit tests for the deterministic 3-way match node.

Uses in-memory ORM instances (no DB inserts) plus a fake session for duplicate check.
"""

from __future__ import annotations

import uuid
from datetime import UTC, date, datetime
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import pytest

from app.agent.nodes.match import three_way_match
from app.schemas.llm import ExtractedInvoice, ExtractedLine


def make_vendor(approved: bool = True, name: str = "Acme Co") -> SimpleNamespace:
    return SimpleNamespace(
        id=uuid.uuid4(), name=name, is_approved=approved, risk_tier="low",
        tax_id="TAX-1", payment_terms_days=30, created_at=datetime.now(UTC),
    )


def make_po_line(line_number: int, sku: str, qty: str, price: str) -> SimpleNamespace:
    qty_d = Decimal(qty); price_d = Decimal(price)
    return SimpleNamespace(
        id=uuid.uuid4(),
        po_id=uuid.uuid4(),
        line_number=line_number,
        sku=sku,
        description=f"item {sku}",
        qty_ordered=qty_d,
        unit_price=price_d,
        line_total=(qty_d * price_d).quantize(Decimal("0.01")),
    )


def make_po(lines: list[SimpleNamespace], vendor_id: uuid.UUID, total: Decimal | None = None) -> SimpleNamespace:
    total = total or sum((ln.qty_ordered * ln.unit_price for ln in lines), Decimal("0"))
    return SimpleNamespace(
        id=uuid.uuid4(),
        po_number="PO-2026-99999",
        vendor_id=vendor_id,
        status="open",
        total_amount=total,
        currency="USD",
        issued_at=datetime(2026, 1, 1, tzinfo=UTC),
        created_at=datetime.now(UTC),
        lines=lines,
    )


def make_grn(po_id, line_qty_pairs: list[tuple[uuid.UUID, str]]) -> SimpleNamespace:
    return SimpleNamespace(
        id=uuid.uuid4(),
        po_id=po_id,
        grn_number="GRN-1",
        received_at=datetime(2026, 1, 2, tzinfo=UTC),
        received_lines=[{"po_line_id": str(lid), "qty_received": q} for lid, q in line_qty_pairs],
    )


def extracted_from(po: SimpleNamespace, *, price_pct: float = 0.0, qty_mult: float = 1.0,
                    invoice_number: str = "INV-1", po_number: str | None = None,
                    vendor_name: str = "Acme Co") -> ExtractedInvoice:
    lines = []
    subtotal = Decimal("0")
    for ln in po.lines:
        qty = (ln.qty_ordered * Decimal(str(qty_mult))).quantize(Decimal("0.001"))
        unit_price = (ln.unit_price * (Decimal("1") + Decimal(str(price_pct / 100)))).quantize(Decimal("0.0001"))
        line_total = (qty * unit_price).quantize(Decimal("0.01"))
        lines.append(ExtractedLine(
            line_number=ln.line_number, sku=ln.sku, description=ln.description,
            qty=qty, unit_price=unit_price, line_total=line_total,
        ))
        subtotal += line_total
    return ExtractedInvoice(
        vendor_name=vendor_name,
        invoice_number=invoice_number,
        invoice_date=date(2026, 6, 1),
        po_number=po_number if po_number is not None else po.po_number,
        currency="USD",
        subtotal=subtotal,
        tax=Decimal("0"),
        total=subtotal,
        lines=lines,
    )


@pytest.fixture(autouse=True)
def no_duplicate():
    with patch("app.agent.nodes.match.check_duplicate_invoice", new=AsyncMock(return_value=False)):
        yield


@pytest.fixture(autouse=True)
def fake_session():
    with patch("app.agent.nodes.match.SessionLocal") as fake:
        cm = AsyncMock()
        cm.__aenter__ = AsyncMock(return_value=AsyncMock())
        cm.__aexit__ = AsyncMock(return_value=None)
        fake.return_value = cm
        yield


@pytest.mark.asyncio
async def test_clean_match():
    vendor = make_vendor(approved=True)
    lines = [make_po_line(1, "SKU-A", "10", "5.00"), make_po_line(2, "SKU-B", "4", "20.00")]
    po = make_po(lines, vendor.id)
    grns = [make_grn(po.id, [(lines[0].id, "10"), (lines[1].id, "4")])]
    extracted = extracted_from(po, vendor_name=vendor.name)

    state = {"extracted": extracted, "vendor": vendor, "po": po, "grns": grns}
    out = await three_way_match(state)
    report = out["match_report"]
    assert report.clean, f"expected clean match, got {report.exceptions}"
    assert out["match_outcome"] == "clean_match"


@pytest.mark.asyncio
async def test_price_variance_within_tolerance():
    vendor = make_vendor(approved=True)
    lines = [make_po_line(1, "SKU-A", "10", "10.00")]
    po = make_po(lines, vendor.id)
    grns = [make_grn(po.id, [(lines[0].id, "10")])]
    extracted = extracted_from(po, price_pct=1.5, vendor_name=vendor.name)  # within 2%

    out = await three_way_match({"extracted": extracted, "vendor": vendor, "po": po, "grns": grns})
    assert out["match_outcome"] == "clean_match"


@pytest.mark.asyncio
async def test_price_variance_over_tolerance_clerk_band():
    vendor = make_vendor(approved=True)
    lines = [make_po_line(1, "SKU-A", "10", "10.00")]
    po = make_po(lines, vendor.id)
    grns = [make_grn(po.id, [(lines[0].id, "10")])]
    extracted = extracted_from(po, price_pct=4.0, vendor_name=vendor.name)

    out = await three_way_match({"extracted": extracted, "vendor": vendor, "po": po, "grns": grns})
    assert out["match_outcome"] == "price_variance"


@pytest.mark.asyncio
async def test_qty_short():
    vendor = make_vendor(approved=True)
    lines = [make_po_line(1, "SKU-A", "10", "10.00")]
    po = make_po(lines, vendor.id)
    grns = [make_grn(po.id, [(lines[0].id, "5")])]  # received only 5 of 10
    extracted = extracted_from(po, vendor_name=vendor.name)  # invoicing for 10

    out = await three_way_match({"extracted": extracted, "vendor": vendor, "po": po, "grns": grns})
    assert out["match_outcome"] == "qty_short"


@pytest.mark.asyncio
async def test_missing_grn():
    vendor = make_vendor(approved=True)
    lines = [make_po_line(1, "SKU-A", "10", "10.00")]
    po = make_po(lines, vendor.id)
    extracted = extracted_from(po, vendor_name=vendor.name)

    out = await three_way_match({"extracted": extracted, "vendor": vendor, "po": po, "grns": []})
    assert out["match_outcome"] == "missing_grn"


@pytest.mark.asyncio
async def test_missing_po():
    vendor = make_vendor(approved=True)
    # Build extracted without a backing PO
    extracted = ExtractedInvoice(
        vendor_name=vendor.name,
        invoice_number="INV-X",
        invoice_date=date(2026, 6, 1),
        po_number="PO-DOES-NOT-EXIST",
        subtotal=Decimal("100.00"), tax=Decimal("0"), total=Decimal("100.00"),
        lines=[ExtractedLine(line_number=1, sku="SKU-A", description="x",
                              qty=Decimal("10"), unit_price=Decimal("10"), line_total=Decimal("100"))],
    )
    out = await three_way_match({"extracted": extracted, "vendor": vendor, "po": None, "grns": []})
    assert out["match_outcome"] == "missing_po"


@pytest.mark.asyncio
async def test_unauthorized_vendor():
    vendor = make_vendor(approved=False)
    extracted = ExtractedInvoice(
        vendor_name=vendor.name,
        invoice_number="INV-Y",
        invoice_date=date(2026, 6, 1),
        po_number="PO-NA",
        subtotal=Decimal("100.00"), tax=Decimal("0"), total=Decimal("100.00"),
        lines=[ExtractedLine(line_number=1, sku="SKU-A", description="x",
                              qty=Decimal("10"), unit_price=Decimal("10"), line_total=Decimal("100"))],
    )
    out = await three_way_match({"extracted": extracted, "vendor": vendor, "po": None, "grns": []})
    assert out["match_outcome"] == "unauthorized_vendor"
