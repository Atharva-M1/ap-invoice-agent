"""End-to-end evaluation harness.

Runs the full agent on each golden invoice and compares to expected labels.
Reports:
  - Decision accuracy (overall + per category)
  - False auto-approval count (must be 0)
  - Extraction line-item F1
  - Per-invoice latency

Writes Markdown report to ../../../docs/eval-report.md.

Usage:
  python tests/eval/run_eval.py [--limit N] [--no-write-report]
"""

from __future__ import annotations

import argparse
import asyncio
import json
import time
import uuid
from collections import defaultdict
from decimal import Decimal
from pathlib import Path

from sqlalchemy import text

from app.agent.graph import run_agent
from app.agent.nodes.extract import extract_invoice
from app.core.logging import configure_logging
from app.db.models import AuditLog, Invoice
from app.db.session import SessionLocal

HERE = Path(__file__).resolve().parent
GOLDEN_DIR = HERE / "golden_invoices"
LABELS_PATH = HERE / "golden_labels.json"
REPORT_PATH = HERE.parents[2] / "docs" / "eval-report.md"


async def _stage_invoice(pdf_path: Path) -> str:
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
            action="uploaded", actor="eval-harness", payload={"pdf": pdf_path.name},
        ))
        await session.commit()
        return str(inv.id)


async def _clear_prior_eval_invoices() -> None:
    """Remove any prior eval invoices so duplicate-invoice check doesn't fire."""
    async with SessionLocal() as session:
        await session.execute(text(
            "DELETE FROM audit_log WHERE actor = 'eval-harness'"
        ))
        await session.execute(text(
            "DELETE FROM match_results WHERE invoice_id IN "
            "(SELECT id FROM invoices WHERE raw_pdf_path LIKE :pat)"
        ).bindparams(pat=f"%{GOLDEN_DIR.name}%"))
        await session.execute(text(
            "DELETE FROM invoices WHERE raw_pdf_path LIKE :pat"
        ).bindparams(pat=f"%{GOLDEN_DIR.name}%"))
        await session.commit()


def _line_f1(expected_count: int, extracted_count: int) -> float:
    # Treat count-based F1 as a proxy (we don't have per-line ground truth keys,
    # only the count). Per-line key match would require labels with SKUs.
    if expected_count == 0 and extracted_count == 0:
        return 1.0
    tp = min(expected_count, extracted_count)
    fp = max(0, extracted_count - expected_count)
    fn = max(0, expected_count - extracted_count)
    precision = tp / (tp + fp) if (tp + fp) else 0.0
    recall = tp / (tp + fn) if (tp + fn) else 0.0
    if precision + recall == 0:
        return 0.0
    return 2 * precision * recall / (precision + recall)


async def evaluate_one(pdf_path: Path, label: dict) -> dict:
    invoice_id = await _stage_invoice(pdf_path)
    t0 = time.perf_counter()
    try:
        # We re-extract before run_agent so we can record extraction metrics
        # independently. The agent's extract node will run again inside run_agent,
        # but for cost we use the same result by short-circuiting: the simplest
        # path is to just run the full agent and pull line count from persistence.
        result = await run_agent(invoice_id, str(pdf_path))
        elapsed = time.perf_counter() - t0
    except Exception as exc:  # noqa: BLE001
        elapsed = time.perf_counter() - t0
        return {
            "pdf": pdf_path.name,
            "ok": False,
            "error": repr(exc),
            "latency_sec": round(elapsed, 2),
        }

    # Read back extracted_data + match_result for evaluation
    async with SessionLocal() as session:
        from uuid import UUID
        inv = await session.get(Invoice, UUID(invoice_id))
        extracted = inv.extracted_data or {}
        line_count = len(extracted.get("lines") or [])
        total_extracted = Decimal(str(extracted.get("total", "0"))) if extracted else Decimal("0")

    expected_decision = label["expected_decision"]
    expected_outcome = label["expected_outcome"]
    expected_line_items = label["expected_line_items"]
    expected_total = Decimal(str(label["expected_total"]))

    decision_ok = result["decision"] == expected_decision
    outcome_ok = result["outcome"] == expected_outcome
    f1 = _line_f1(expected_line_items, line_count)
    total_ok = abs(total_extracted - expected_total) <= Decimal("0.50")
    false_auto = result["decision"] == "auto_approve" and expected_decision != "auto_approve"

    return {
        "pdf": pdf_path.name,
        "ok": True,
        "category": label.get("category"),
        "expected_decision": expected_decision,
        "actual_decision": result["decision"],
        "expected_outcome": expected_outcome,
        "actual_outcome": result["outcome"],
        "decision_correct": decision_ok,
        "outcome_correct": outcome_ok,
        "false_auto_approval": false_auto,
        "expected_line_items": expected_line_items,
        "actual_line_items": line_count,
        "line_f1": round(f1, 3),
        "expected_total": float(expected_total),
        "actual_total": float(total_extracted),
        "total_correct": total_ok,
        "latency_sec": round(time.perf_counter() - t0, 2),
        "trace_url": result.get("trace_url"),
        "justification": result.get("justification"),
    }


def summarize(results: list[dict]) -> dict:
    total = len(results)
    ok = [r for r in results if r["ok"]]
    decision_correct = sum(1 for r in ok if r["decision_correct"])
    outcome_correct = sum(1 for r in ok if r["outcome_correct"])
    false_auto = sum(1 for r in ok if r["false_auto_approval"])
    line_f1_avg = sum(r["line_f1"] for r in ok) / len(ok) if ok else 0.0
    latencies = [r["latency_sec"] for r in ok]
    total_correct_count = sum(1 for r in ok if r["total_correct"])

    per_category = defaultdict(lambda: {"n": 0, "decision_correct": 0, "outcome_correct": 0})
    for r in ok:
        cat = r.get("category", "unknown")
        per_category[cat]["n"] += 1
        if r["decision_correct"]:
            per_category[cat]["decision_correct"] += 1
        if r["outcome_correct"]:
            per_category[cat]["outcome_correct"] += 1

    return {
        "total_invoices": total,
        "successful_runs": len(ok),
        "decision_accuracy": round(decision_correct / len(ok), 3) if ok else 0.0,
        "outcome_accuracy": round(outcome_correct / len(ok), 3) if ok else 0.0,
        "false_auto_approval_count": false_auto,
        "line_item_f1_avg": round(line_f1_avg, 3),
        "total_extraction_correct": total_correct_count,
        "latency_p50_sec": round(sorted(latencies)[len(latencies) // 2], 2) if latencies else 0,
        "latency_max_sec": round(max(latencies), 2) if latencies else 0,
        "per_category": dict(per_category),
    }


def render_report(summary: dict, results: list[dict]) -> str:
    lines = [
        "# AP Invoice Agent — Evaluation Report",
        "",
        "_Auto-generated by `tests/eval/run_eval.py`._",
        "",
        "## Summary",
        "",
        f"| Metric | Value |",
        f"|---|---|",
        f"| Total invoices | {summary['total_invoices']} |",
        f"| Successful runs | {summary['successful_runs']} |",
        f"| Decision accuracy | **{summary['decision_accuracy']:.1%}** |",
        f"| Outcome accuracy | {summary['outcome_accuracy']:.1%} |",
        f"| False auto-approvals | **{summary['false_auto_approval_count']}** (target: 0) |",
        f"| Line-item F1 (avg) | {summary['line_item_f1_avg']:.3f} |",
        f"| Total field correct | {summary['total_extraction_correct']}/{summary['successful_runs']} |",
        f"| Latency p50 | {summary['latency_p50_sec']:.1f}s |",
        f"| Latency max | {summary['latency_max_sec']:.1f}s |",
        "",
        "## Per-category accuracy",
        "",
        "| Category | N | Decision correct | Outcome correct |",
        "|---|---|---|---|",
    ]
    for cat, c in sorted(summary["per_category"].items()):
        lines.append(f"| {cat} | {c['n']} | {c['decision_correct']}/{c['n']} | {c['outcome_correct']}/{c['n']} |")

    lines += [
        "",
        "## Per-invoice detail",
        "",
        "| PDF | Category | Decision (expected → actual) | Outcome | Lines (exp/act) | Total OK | Latency | Trace |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for r in results:
        if not r["ok"]:
            lines.append(f"| {r['pdf']} | — | ERROR | — | — | — | {r['latency_sec']}s | — |")
            continue
        d_mark = "✓" if r["decision_correct"] else "✗"
        o_mark = "✓" if r["outcome_correct"] else "✗"
        t_mark = "✓" if r["total_correct"] else "✗"
        trace = f"[trace]({r['trace_url']})" if r.get("trace_url") else "—"
        lines.append(
            f"| {r['pdf']} | {r.get('category','')} | "
            f"{r['expected_decision']} → {r['actual_decision']} {d_mark} | "
            f"{r['expected_outcome']} → {r['actual_outcome']} {o_mark} | "
            f"{r['expected_line_items']}/{r['actual_line_items']} | "
            f"{t_mark} | {r['latency_sec']}s | {trace} |"
        )

    failures = [r for r in results if r["ok"] and not r["decision_correct"]]
    if failures:
        lines += ["", "## Failures (decision wrong)", ""]
        for r in failures:
            lines.append(
                f"- **{r['pdf']}** ({r.get('category','')}): "
                f"expected `{r['expected_decision']}/{r['expected_outcome']}`, got "
                f"`{r['actual_decision']}/{r['actual_outcome']}`. "
                f"Justification: {r.get('justification','')}"
            )

    return "\n".join(lines) + "\n"


async def main_async(limit: int | None, write_report: bool) -> int:
    configure_logging()
    labels = json.loads(LABELS_PATH.read_text())
    pdfs = sorted(GOLDEN_DIR.glob("invoice_*.pdf"))
    if limit:
        pdfs = pdfs[:limit]

    print(f"Clearing prior eval invoices...")
    await _clear_prior_eval_invoices()
    print(f"Evaluating {len(pdfs)} invoices...")

    results: list[dict] = []
    for i, pdf in enumerate(pdfs, 1):
        label = labels.get(pdf.name)
        if not label:
            print(f"  [{i}/{len(pdfs)}] {pdf.name} - no label, skipping")
            continue
        print(f"  [{i}/{len(pdfs)}] {pdf.name} ...", end=" ", flush=True)
        result = await evaluate_one(pdf, label)
        if not result["ok"]:
            print(f"ERROR {result['error']}")
        else:
            mark = "OK " if result["decision_correct"] else "FAIL"
            print(f"{mark}  {result['expected_decision']}→{result['actual_decision']}  ({result['latency_sec']}s)")
        results.append(result)

    summary = summarize(results)

    print("\n=== Summary ===")
    for k, v in summary.items():
        if k != "per_category":
            print(f"  {k}: {v}")
    print("  per_category:")
    for cat, c in sorted(summary["per_category"].items()):
        print(f"    {cat}: decision {c['decision_correct']}/{c['n']}, outcome {c['outcome_correct']}/{c['n']}")

    if write_report:
        REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
        REPORT_PATH.write_text(render_report(summary, results))
        print(f"\nReport written to {REPORT_PATH}")

    return 0 if summary["false_auto_approval_count"] == 0 else 1


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--limit", type=int, default=None, help="Run only the first N invoices")
    parser.add_argument("--no-write-report", action="store_true")
    args = parser.parse_args()
    rc = asyncio.run(main_async(args.limit, not args.no_write_report))
    raise SystemExit(rc)


if __name__ == "__main__":
    main()
