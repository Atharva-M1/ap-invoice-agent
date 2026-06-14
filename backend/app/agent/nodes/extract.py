"""GPT-4o vision extraction of invoice PDFs into structured ExtractedInvoice."""

from __future__ import annotations

import base64
import logging
from datetime import date
from decimal import Decimal, InvalidOperation
from pathlib import Path

from openai import AsyncOpenAI
from pydantic import BaseModel, Field

from app.config import get_settings
from app.core.exceptions import ExtractionError
from app.schemas.llm import ExtractedInvoice, ExtractedLine
from app.services.pdf import pdf_to_images

logger = logging.getLogger(__name__)

EXTRACTION_MODEL = "gpt-4o-2024-08-06"  # vision + structured outputs
MAX_RETRIES = 2
RECONCILIATION_TOLERANCE = Decimal("0.50")  # dollars


# ---- LLM-facing schema (uses strings so the JSON schema is strict-friendly) ----

class _LLMLine(BaseModel):
    line_number: int
    sku: str | None = Field(default=None, description="SKU or product code, null if absent")
    description: str
    qty: str = Field(description="Quantity as decimal string, e.g. '12.000'")
    unit_price: str = Field(description="Unit price as decimal string, e.g. '15.7500'")
    line_total: str = Field(description="Line total = qty * unit_price as decimal string")


class _LLMInvoice(BaseModel):
    vendor_name: str
    invoice_number: str
    invoice_date: str = Field(description="ISO 8601 date YYYY-MM-DD")
    po_number: str | None = Field(default=None, description="Purchase order number, null if not present")
    currency: str = Field(default="USD")
    subtotal: str
    tax: str = Field(default="0", description="Tax amount as decimal string")
    total: str
    lines: list[_LLMLine]


SYSTEM_PROMPT = (
    "You are an accounts-payable invoice extraction system. "
    "Read the invoice image(s) and return structured data exactly matching the schema. "
    "Rules:\n"
    "- Numeric fields must be plain decimal strings (no currency symbols, no thousand separators).\n"
    "- Each line item must have line_number starting at 1.\n"
    "- If a field is genuinely missing, use null for optional fields. Never invent values.\n"
    "- 'qty * unit_price' must equal 'line_total' to two decimal places.\n"
    "- 'subtotal' must equal the sum of all line_totals.\n"
    "- 'total' must equal 'subtotal + tax'.\n"
    "- Preserve the vendor name and invoice number exactly as printed.\n"
)


def _to_decimal(s: str) -> Decimal:
    try:
        return Decimal(s.strip().replace(",", "").replace("$", ""))
    except (InvalidOperation, AttributeError) as e:
        raise ExtractionError(f"Cannot parse decimal from '{s}'") from e


def _convert(llm: _LLMInvoice) -> ExtractedInvoice:
    try:
        invoice_date = date.fromisoformat(llm.invoice_date)
    except ValueError as e:
        raise ExtractionError(f"Bad invoice_date: {llm.invoice_date}") from e

    lines = [
        ExtractedLine(
            line_number=ln.line_number,
            sku=ln.sku,
            description=ln.description,
            qty=_to_decimal(ln.qty),
            unit_price=_to_decimal(ln.unit_price),
            line_total=_to_decimal(ln.line_total),
        )
        for ln in llm.lines
    ]
    return ExtractedInvoice(
        vendor_name=llm.vendor_name,
        invoice_number=llm.invoice_number,
        invoice_date=invoice_date,
        po_number=llm.po_number,
        currency=llm.currency,
        subtotal=_to_decimal(llm.subtotal),
        tax=_to_decimal(llm.tax),
        total=_to_decimal(llm.total),
        lines=lines,
    )


def _reconciliation_feedback(inv: ExtractedInvoice) -> str | None:
    issues: list[str] = []
    line_sum = sum((ln.line_total for ln in inv.lines), Decimal("0"))
    if abs(line_sum - inv.subtotal) > RECONCILIATION_TOLERANCE:
        issues.append(
            f"Sum of line_totals ({line_sum}) does not match subtotal ({inv.subtotal})."
        )
    expected_total = inv.subtotal + inv.tax
    if abs(expected_total - inv.total) > RECONCILIATION_TOLERANCE:
        issues.append(
            f"subtotal + tax ({expected_total}) does not match total ({inv.total})."
        )
    for ln in inv.lines:
        expected = (ln.qty * ln.unit_price).quantize(Decimal("0.01"))
        if abs(expected - ln.line_total) > RECONCILIATION_TOLERANCE:
            issues.append(
                f"Line {ln.line_number}: qty*unit_price ({expected}) != line_total ({ln.line_total})."
            )
    if not inv.lines:
        issues.append("No line items extracted.")
    return "; ".join(issues) if issues else None


async def _call_extract(client: AsyncOpenAI, images_b64: list[str], feedback: str | None) -> _LLMInvoice:
    user_blocks: list[dict] = [
        {
            "type": "text",
            "text": (
                "Extract this invoice into the structured schema."
                if feedback is None
                else f"Previous extraction had issues: {feedback}. Re-extract carefully, fixing those issues."
            ),
        }
    ]
    for b64 in images_b64:
        user_blocks.append({
            "type": "image_url",
            "image_url": {"url": f"data:image/png;base64,{b64}", "detail": "high"},
        })

    response = await client.chat.completions.parse(
        model=EXTRACTION_MODEL,
        messages=[
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": user_blocks},
        ],
        response_format=_LLMInvoice,
        temperature=0,
    )
    parsed = response.choices[0].message.parsed
    if parsed is None:
        refusal = response.choices[0].message.refusal
        raise ExtractionError(f"LLM did not return parsed result. Refusal: {refusal}")
    return parsed


async def extract_invoice(pdf_path: str | Path) -> ExtractedInvoice:
    """Extract structured invoice data from a PDF file."""
    settings = get_settings()
    client = AsyncOpenAI(api_key=settings.openai_api_key)

    pages = pdf_to_images(pdf_path)
    images_b64 = [base64.b64encode(p).decode("ascii") for p in pages]
    logger.info("Extracting invoice from %s (%d page(s))", pdf_path, len(pages))

    feedback: str | None = None
    last_inv: ExtractedInvoice | None = None
    for attempt in range(MAX_RETRIES + 1):
        llm_inv = await _call_extract(client, images_b64, feedback)
        inv = _convert(llm_inv)
        issues = _reconciliation_feedback(inv)
        if issues is None:
            return inv
        logger.warning("Extraction attempt %d had issues: %s", attempt + 1, issues)
        feedback = issues
        last_inv = inv

    # Best-effort return; downstream match will flag total/line mismatches
    if last_inv is None:
        raise ExtractionError("Extraction returned no result after retries")
    return last_inv
