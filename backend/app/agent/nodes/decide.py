"""Deterministic routing decision based on match outcome + amount."""

from __future__ import annotations

import logging
from decimal import Decimal

from app.agent.state import AgentState
from app.config import get_settings

logger = logging.getLogger(__name__)


REJECT_OUTCOMES = {"unauthorized_vendor", "missing_po", "duplicate_invoice", "vendor_not_found"}
MANAGER_OUTCOMES = {"qty_short", "qty_over", "missing_grn", "total_mismatch", "line_count_mismatch"}


def _decide(outcome: str, max_price_var_pct: Decimal, amount: Decimal, auto_max: Decimal) -> str:
    if outcome in REJECT_OUTCOMES:
        return "reject"
    if outcome == "clean_match" and amount <= auto_max:
        return "auto_approve"
    if outcome == "clean_match":
        return "route_manager"  # clean but over threshold: needs sign-off
    if outcome == "price_variance":
        if max_price_var_pct <= Decimal("5") and amount < Decimal("10000"):
            return "route_clerk"
        return "route_manager"
    if outcome in MANAGER_OUTCOMES:
        return "route_manager"
    return "route_manager"


async def decide(state: AgentState) -> AgentState:
    settings = get_settings()
    report = state["match_report"]
    outcome = state.get("match_outcome") or report.primary_outcome
    amount = state["extracted"].total

    decision = _decide(outcome, report.max_price_variance_pct, amount, settings.auto_approve_max_amount)

    if state.get("justification") is None:
        state = {**state, "justification": "Clean match within tolerance and auto-approve threshold."}
    if state.get("confidence") is None:
        state = {**state, "confidence": 0.99}

    logger.info(
        "decide: outcome=%s amount=%s -> %s", outcome, amount, decision,
    )
    return {**state, "decision": decision, "match_outcome": outcome}
