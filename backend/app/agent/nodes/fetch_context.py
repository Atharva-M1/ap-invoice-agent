"""Resolve vendor + PO + GRN context for an extracted invoice."""

from __future__ import annotations

import logging

from app.agent.state import AgentState
from app.agent.tools import (
    find_po_by_number,
    find_vendor_by_name,
    list_grns_for_po,
)
from app.db.session import SessionLocal

logger = logging.getLogger(__name__)


async def fetch_context(state: AgentState) -> AgentState:
    extracted = state.get("extracted")
    if extracted is None:
        return {**state, "vendor": None, "po": None, "grns": []}

    async with SessionLocal() as session:
        vendor = await find_vendor_by_name(session, extracted.vendor_name)
        po = await find_po_by_number(session, extracted.po_number) if extracted.po_number else None
        grns = await list_grns_for_po(session, po.id) if po is not None else []

    logger.info(
        "fetch_context: vendor=%s po=%s grns=%d",
        getattr(vendor, "name", None),
        getattr(po, "po_number", None),
        len(grns),
    )
    return {**state, "vendor": vendor, "po": po, "grns": grns}
