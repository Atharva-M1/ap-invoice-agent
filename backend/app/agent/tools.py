"""Typed DB lookup tools used by agent nodes (no raw SQL)."""

from __future__ import annotations

from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.db.models import GoodsReceipt, Invoice, PurchaseOrder, Vendor


async def find_vendor_by_name(session: AsyncSession, name: str) -> Vendor | None:
    if not name:
        return None
    # Exact (case-insensitive) match first
    stmt = select(Vendor).where(func.lower(Vendor.name) == name.lower())
    result = await session.execute(stmt)
    vendor = result.scalar_one_or_none()
    if vendor is not None:
        return vendor
    # Fall back to ILIKE substring
    stmt = select(Vendor).where(Vendor.name.ilike(f"%{name}%")).limit(1)
    result = await session.execute(stmt)
    return result.scalar_one_or_none()


async def find_po_by_number(session: AsyncSession, po_number: str) -> PurchaseOrder | None:
    if not po_number:
        return None
    stmt = (
        select(PurchaseOrder)
        .where(PurchaseOrder.po_number == po_number)
        .options(selectinload(PurchaseOrder.lines))
    )
    result = await session.execute(stmt)
    return result.scalar_one_or_none()


async def list_grns_for_po(session: AsyncSession, po_id: UUID) -> list[GoodsReceipt]:
    stmt = select(GoodsReceipt).where(GoodsReceipt.po_id == po_id)
    result = await session.execute(stmt)
    return list(result.scalars())


async def check_duplicate_invoice(
    session: AsyncSession, vendor_id: UUID | None, invoice_number: str
) -> bool:
    if vendor_id is None or not invoice_number:
        return False
    stmt = select(Invoice.id).where(
        Invoice.vendor_id == vendor_id,
        Invoice.invoice_number == invoice_number,
        Invoice.status.notin_(["uploaded", "extracting", "failed"]),
    )
    result = await session.execute(stmt)
    return result.first() is not None
