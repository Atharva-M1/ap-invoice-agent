"""Use gpt-4o-mini to classify exception severity + write a human-readable justification."""

from __future__ import annotations

import json
import logging

from openai import AsyncOpenAI

from app.agent.state import AgentState
from app.config import get_settings
from app.schemas.llm import ClassifiedException

logger = logging.getLogger(__name__)

CLASSIFY_MODEL = "gpt-4o-mini-2024-07-18"

SYSTEM_PROMPT = (
    "You are an accounts-payable exception triage assistant. "
    "Given a structured match report listing exceptions found during a 3-way match (invoice vs PO vs GRN), "
    "return JSON with:\n"
    "- primary_exception_type: one of "
    "[price_variance, qty_short, qty_over, missing_grn, missing_po, unauthorized_vendor, "
    "duplicate_invoice, vendor_not_found, line_count_mismatch, total_mismatch]\n"
    "- severity: one of [low, medium, high]\n"
    "- justification: 1-3 sentences explaining what's wrong and what a reviewer should check.\n"
    "Be precise. Do not invent issues. Use the deterministic match report as ground truth."
)


async def classify_exception(state: AgentState) -> AgentState:
    report = state["match_report"]
    extracted = state["extracted"]

    if report.clean:
        return {
            **state,
            "justification": "All deterministic checks passed within tolerance.",
            "confidence": 0.99,
        }

    settings = get_settings()
    client = AsyncOpenAI(api_key=settings.openai_api_key)

    payload = {
        "invoice_number": extracted.invoice_number,
        "vendor_name": extracted.vendor_name,
        "po_number": extracted.po_number,
        "invoice_total": str(extracted.total),
        "match_report": {
            "is_authorized_vendor": report.is_authorized_vendor,
            "po_found": report.po_found,
            "has_grn": report.has_grn,
            "is_duplicate": report.is_duplicate,
            "max_price_variance_pct": str(report.max_price_variance_pct),
            "exceptions": [
                {
                    "type": e.type,
                    "severity": e.severity,
                    "line_number": e.line_number,
                    "sku": e.sku,
                    "details": e.details,
                    "expected": e.expected,
                    "actual": e.actual,
                }
                for e in report.exceptions
            ],
        },
    }

    response = await client.chat.completions.parse(
        model=CLASSIFY_MODEL,
        messages=[
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": json.dumps(payload, default=str)},
        ],
        response_format=ClassifiedException,
        temperature=0,
    )
    parsed = response.choices[0].message.parsed
    if parsed is None:
        # Fallback: synthesize from the deterministic report
        parsed = ClassifiedException(
            primary_exception_type=report.primary_outcome,
            severity="high",
            justification="; ".join(e.details for e in report.exceptions[:3]) or "Exceptions detected.",
        )

    logger.info("classify: type=%s severity=%s", parsed.primary_exception_type, parsed.severity)

    # Confidence heuristic: high severity -> lower auto-confidence on the routing
    sev_conf = {"low": 0.85, "medium": 0.75, "high": 0.95}.get(parsed.severity, 0.75)

    # Trust the deterministic match for the primary outcome; the LLM only
    # contributes severity calibration + a human-readable justification.
    return {
        **state,
        "match_outcome": report.primary_outcome,
        "justification": parsed.justification,
        "confidence": sev_conf,
    }
