"""LangGraph wiring for the AP invoice processing agent."""

from __future__ import annotations

import logging
import os
import uuid
from typing import Any

from langgraph.graph import END, START, StateGraph

from app.agent.nodes.classify import classify_exception
from app.agent.nodes.decide import decide
from app.agent.nodes.fetch_context import fetch_context
from app.agent.nodes.match import three_way_match
from app.agent.nodes.persist import persist
from app.agent.state import AgentState
from app.config import get_settings

logger = logging.getLogger(__name__)


# ---- Langfuse (optional; degrades to no-op if keys absent) -------------------

_langfuse_client = None

def _get_langfuse():
    global _langfuse_client
    if _langfuse_client is not None:
        return _langfuse_client
    settings = get_settings()
    if not (settings.langfuse_public_key and settings.langfuse_secret_key):
        return None
    try:
        from langfuse import Langfuse
        _langfuse_client = Langfuse(
            public_key=settings.langfuse_public_key,
            secret_key=settings.langfuse_secret_key,
            host=settings.langfuse_host,
        )
        return _langfuse_client
    except Exception as e:  # noqa: BLE001
        logger.warning("Langfuse init failed: %s", e)
        return None


# ---- Extract wrapper (writes ExtractedInvoice into state) --------------------

from app.agent.nodes.extract import extract_invoice as _extract_call


async def extract_node(state: AgentState) -> AgentState:
    extracted = await _extract_call(state["pdf_path"])
    return {**state, "extracted": extracted}


# ---- Conditional edge --------------------------------------------------------

def _post_match_router(state: AgentState) -> str:
    report = state.get("match_report")
    if report is None or report.clean:
        return "decide"
    return "classify"


# ---- Graph build -------------------------------------------------------------

def build_graph():
    g = StateGraph(AgentState)
    g.add_node("extract", extract_node)
    g.add_node("fetch_context", fetch_context)
    g.add_node("three_way_match", three_way_match)
    g.add_node("classify", classify_exception)
    g.add_node("decide", decide)
    g.add_node("persist", persist)

    g.add_edge(START, "extract")
    g.add_edge("extract", "fetch_context")
    g.add_edge("fetch_context", "three_way_match")
    g.add_conditional_edges(
        "three_way_match", _post_match_router, {"classify": "classify", "decide": "decide"}
    )
    g.add_edge("classify", "decide")
    g.add_edge("decide", "persist")
    g.add_edge("persist", END)
    return g.compile()


_compiled = None

def get_graph():
    global _compiled
    if _compiled is None:
        _compiled = build_graph()
    return _compiled


# ---- Entry point used by callers --------------------------------------------

async def run_agent(invoice_id: str, pdf_path: str) -> dict[str, Any]:
    graph = get_graph()
    langfuse = _get_langfuse()
    trace_id: str | None = None

    initial_state: AgentState = {
        "invoice_id": invoice_id,
        "pdf_path": pdf_path,
        "errors": [],
    }

    if langfuse is not None:
        try:
            with langfuse.start_as_current_observation(
                name="ap_invoice_agent",
                as_type="span",
                input={"invoice_id": invoice_id, "pdf_path": pdf_path},
            ) as span:
                trace_id = langfuse.get_current_trace_id()
                initial_state["trace_id"] = trace_id
                final_state = await graph.ainvoke(initial_state)
                span.update(output={
                    "decision": final_state.get("decision"),
                    "outcome": final_state.get("match_outcome"),
                })
            langfuse.flush()
        except Exception as e:  # noqa: BLE001
            logger.warning("Langfuse tracing failed (%s); running without trace.", e)
            final_state = await graph.ainvoke(initial_state)
    else:
        final_state = await graph.ainvoke(initial_state)

    return {
        "invoice_id": invoice_id,
        "decision": final_state.get("decision"),
        "outcome": final_state.get("match_outcome"),
        "confidence": final_state.get("confidence"),
        "justification": final_state.get("justification"),
        "trace_id": trace_id,
        "trace_url": (
            f"{get_settings().langfuse_host}/trace/{trace_id}" if trace_id else None
        ),
    }
