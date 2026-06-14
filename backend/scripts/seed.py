"""Deterministic seed data: vendors, POs, PO lines, GRNs.

Run: python scripts/seed.py
Idempotent: truncates these tables first.
"""

from __future__ import annotations

import asyncio
import random
import uuid
from datetime import UTC, datetime, timedelta
from decimal import Decimal

from faker import Faker
from sqlalchemy import text

from app.db.models import GoodsReceipt, POLine, PurchaseOrder, Vendor
from app.db.session import SessionLocal

SEED = 42
NUM_VENDORS = 50
NUM_UNAPPROVED = 5
NUM_POS = 200
GRN_FULL_RATIO = 0.90
GRN_PARTIAL_RATIO = 0.05  # the remaining 5% have no GRN


async def reset_tables() -> None:
    async with SessionLocal() as session:
        await session.execute(text("TRUNCATE goods_receipts, po_lines, purchase_orders, vendors RESTART IDENTITY CASCADE"))
        await session.commit()


async def seed_vendors(faker: Faker, rng: random.Random) -> list[Vendor]:
    vendors: list[Vendor] = []
    for i in range(NUM_VENDORS):
        risk = rng.choices(["low", "medium", "high"], weights=[0.6, 0.3, 0.1])[0]
        is_approved = i >= NUM_UNAPPROVED  # first N are unauthorized
        v = Vendor(
            name=f"{faker.company()} {faker.company_suffix()}",
            tax_id=f"TAX-{rng.randint(10_000_000, 99_999_999)}",
            risk_tier=risk,
            payment_terms_days=rng.choice([15, 30, 45, 60]),
            is_approved=is_approved,
        )
        vendors.append(v)
    async with SessionLocal() as session:
        session.add_all(vendors)
        await session.commit()
        for v in vendors:
            await session.refresh(v)
    return vendors


async def seed_purchase_orders(vendors: list[Vendor], faker: Faker, rng: random.Random) -> list[PurchaseOrder]:
    approved = [v for v in vendors if v.is_approved]
    pos: list[PurchaseOrder] = []
    lines_buffer: list[tuple[uuid.UUID, list[POLine]]] = []  # (po_id, lines)
    base_date = datetime(2026, 1, 1, tzinfo=UTC)

    async with SessionLocal() as session:
        for i in range(NUM_POS):
            vendor = rng.choice(approved)
            po_number = f"PO-2026-{i + 1000:05d}"
            status = rng.choices(["open", "closed", "cancelled"], weights=[0.7, 0.25, 0.05])[0]
            issued_at = base_date + timedelta(days=rng.randint(0, 150))

            po = PurchaseOrder(
                id=uuid.uuid4(),
                po_number=po_number,
                vendor_id=vendor.id,
                status=status,
                total_amount=Decimal("0"),  # filled below
                currency="USD",
                issued_at=issued_at,
            )
            session.add(po)

            num_lines = rng.randint(2, 8)
            lines: list[POLine] = []
            total = Decimal("0")
            for ln in range(1, num_lines + 1):
                qty = Decimal(rng.randint(1, 50))
                unit_price = Decimal(f"{rng.uniform(5, 500):.4f}")
                line = POLine(
                    id=uuid.uuid4(),
                    po_id=po.id,
                    line_number=ln,
                    sku=f"SKU-{rng.randint(10_000, 99_999)}",
                    description=faker.bs().title(),
                    qty_ordered=qty,
                    unit_price=unit_price,
                )
                session.add(line)
                lines.append(line)
                total += (qty * unit_price).quantize(Decimal("0.01"))

            po.total_amount = total
            pos.append(po)
            lines_buffer.append((po.id, lines))

        await session.commit()
        for po in pos:
            await session.refresh(po)

    return pos


async def seed_goods_receipts(pos: list[PurchaseOrder], rng: random.Random) -> int:
    base_date = datetime(2026, 1, 5, tzinfo=UTC)
    count = 0

    async with SessionLocal() as session:
        for i, po in enumerate(pos):
            roll = rng.random()
            if roll < GRN_FULL_RATIO:
                strategy = "full"
            elif roll < GRN_FULL_RATIO + GRN_PARTIAL_RATIO:
                strategy = "partial"
            else:
                strategy = "none"

            if strategy == "none":
                continue

            # Load lines for this PO
            from sqlalchemy import select

            result = await session.execute(select(POLine).where(POLine.po_id == po.id))
            lines = list(result.scalars())
            if not lines:
                continue

            received_lines = []
            for line in lines:
                if strategy == "full":
                    qty_received = line.qty_ordered
                else:
                    qty_received = (line.qty_ordered * Decimal("0.7")).quantize(Decimal("0.001"))
                received_lines.append({
                    "po_line_id": str(line.id),
                    "qty_received": str(qty_received),
                })

            grn = GoodsReceipt(
                po_id=po.id,
                grn_number=f"GRN-2026-{i + 5000:05d}",
                received_at=base_date + timedelta(days=rng.randint(1, 60)),
                received_lines=received_lines,
            )
            session.add(grn)
            count += 1

        await session.commit()
    return count


async def main() -> None:
    rng = random.Random(SEED)
    faker = Faker()
    Faker.seed(SEED)

    print("Truncating tables...")
    await reset_tables()

    print("Seeding vendors...")
    vendors = await seed_vendors(faker, rng)
    approved = sum(1 for v in vendors if v.is_approved)
    print(f"  -> {len(vendors)} vendors ({approved} approved, {len(vendors) - approved} unauthorized)")

    print("Seeding purchase orders + lines...")
    pos = await seed_purchase_orders(vendors, faker, rng)
    print(f"  -> {len(pos)} POs")

    print("Seeding goods receipts...")
    grn_count = await seed_goods_receipts(pos, rng)
    print(f"  -> {grn_count} GRNs")

    print("Done.")


if __name__ == "__main__":
    asyncio.run(main())
