"""CLI: run the agent on a single PDF.

Usage:
  python -m app.agent.run_one path/to/invoice.pdf
"""

from __future__ import annotations

import asyncio
import sys
import uuid
from pathlib import Path

from sqlalchemy import select

from app.agent.graph import run_agent
from app.core.logging import configure_logging
from app.db.models import AuditLog, Invoice
from app.db.session import SessionLocal


async def _create_uploaded_row(pdf_path: Path) -> str:
    async with SessionLocal() as session:
        inv = Invoice(
            invoice_number=f"PENDING-{uuid.uuid4().hex[:8]}",
            raw_pdf_path=str(pdf_path.resolve()),
            status="extracting",
        )
        session.add(inv)
        await session.flush()
        session.add(AuditLog(
            entity_type="invoice", entity_id=inv.id,
            action="uploaded", actor="cli", payload={"path": str(pdf_path)},
        ))
        await session.commit()
        return str(inv.id)


async def main(pdf_arg: str) -> int:
    configure_logging()
    pdf_path = Path(pdf_arg)
    if not pdf_path.exists():
        print(f"ERROR: PDF not found: {pdf_path}", file=sys.stderr)
        return 1

    invoice_id = await _create_uploaded_row(pdf_path)
    print(f"Created invoice {invoice_id}; running agent...")
    result = await run_agent(invoice_id, str(pdf_path))

    print("\n--- Result ---")
    print(f"Invoice ID : {result['invoice_id']}")
    print(f"Outcome    : {result['outcome']}")
    print(f"Decision   : {result['decision']}")
    print(f"Confidence : {result['confidence']}")
    print(f"Trace URL  : {result['trace_url'] or '(langfuse disabled)'}")
    print(f"Justification:\n  {result['justification']}")
    return 0


if __name__ == "__main__":
    if len(sys.argv) != 2:
        print(__doc__, file=sys.stderr)
        sys.exit(2)
    sys.exit(asyncio.run(main(sys.argv[1])))
