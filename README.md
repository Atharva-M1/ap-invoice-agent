# AP Invoice Processing Agent

An autonomous accounts-payable invoice agent that ingests vendor PDFs, performs a deterministic **3-way match** against POs and goods receipts, classifies exceptions, and routes each invoice to one of: **auto-approve**, **route to clerk**, **route to manager**, or **reject**. Every decision carries a full agent trace and an audit record.

## Results (30-invoice eval)

| Metric | Result | Target |
|---|---|---|
| Decision accuracy | **100.0%** | ≥ 90% |
| Outcome accuracy | **100.0%** | — |
| False auto-approvals | **0** | 0 |
| Line-item F1 | **1.000** | ≥ 0.85 |
| Total-field extraction | **30/30** | — |
| Latency p50 / max | **4.2s / 7.2s** | < 30s |

Full breakdown: [docs/eval-report.md](docs/eval-report.md) (auto-generated, with Langfuse trace links per invoice).

## Architecture

```
┌────────────────────┐    ┌─────────────────────────────────────────────────┐
│  Next.js frontend  │ ─► │  FastAPI                                        │
│  (App Router, RQ)  │    │   /invoices  /metrics  /pdf  /approve  /reject  │
└────────────────────┘    └─────────────────┬───────────────────────────────┘
                                            │
                                            ▼
                          ┌─────────────────────────────────────┐
                          │  LangGraph agent                    │
                          │   extract ─► fetch_context          │
                          │           ─► three_way_match        │
                          │           ─► (classify) ─► decide   │
                          │           ─► persist                │
                          └────┬───────────────────────┬────────┘
                               │                       │
                               ▼                       ▼
                          ┌─────────┐           ┌────────────────┐
                          │ OpenAI  │           │  PostgreSQL    │
                          │ gpt-4o  │           │  vendors, POs, │
                          │ +mini   │           │  GRNs, audit   │
                          └─────────┘           └────────────────┘
                               │
                               ▼
                          ┌──────────────┐
                          │  Langfuse    │
                          │  trace cloud │
                          └──────────────┘
```

The 6-node agent runs end-to-end per invoice:

1. **extract** — gpt-4o vision + structured outputs (Pydantic), with reconciliation retry
2. **fetch_context** — typed SQL lookups: vendor (fuzzy), PO, GRNs
3. **three_way_match** — pure deterministic Python: vendor authorized, PO open, qty ≤ received, price within tolerance, line/total reconciliation, duplicate detection
4. **classify** *(only when match has exceptions)* — gpt-4o-mini calibrates severity and writes a reviewer-readable justification. The deterministic outcome type is preserved.
5. **decide** — deterministic routing on outcome + amount + variance band
6. **persist** — writes `match_results`, appends `audit_log`, updates `invoices.status`

## Tech stack

**Backend** — Python 3.14, FastAPI, LangGraph, OpenAI Python SDK (gpt-4o + gpt-4o-mini), Pydantic v2, SQLAlchemy 2.0 (async), Alembic, asyncpg, PyMuPDF, Langfuse v4, ReportLab (synthetic invoices).

**Frontend** — Next.js 16 (App Router) + TypeScript, TailwindCSS v4, shadcn/ui, TanStack Query, Recharts, sonner toasts, native browser PDF rendering, dark mode.

**Infra** — PostgreSQL 18 (local), filesystem PDF storage, Langfuse Cloud (free tier).

## Local setup

Prerequisites: Python 3.12+ (3.14 used here), Node 20+, PostgreSQL 18 running locally, OpenAI API key, Langfuse Cloud account (optional but recommended).

```bash
# Database
psql -U atharvam -d postgres -c "CREATE DATABASE ap_agent OWNER atharvam;"
psql -U atharvam -d ap_agent -c "CREATE EXTENSION IF NOT EXISTS pgcrypto;"

# Backend
cd backend
python3 -m venv .venv && source .venv/bin/activate
pip install -e .
cp ../.env.example .env && $EDITOR .env   # fill in OPENAI_API_KEY (+ Langfuse keys)
alembic upgrade head
python scripts/seed.py                     # 50 vendors, 200 POs, 190 GRNs
python scripts/generate_test_invoices.py   # 30 PDFs + golden_labels.json
uvicorn app.main:app --reload --port 8000  # API on :8000, docs at /docs

# Frontend (separate terminal)
cd frontend
cp .env.local.example .env.local           # NEXT_PUBLIC_API_URL=http://localhost:8000
npm install
npm run dev                                # UI on :3000

# Run the eval (calls OpenAI; ~$1 across 30 invoices)
cd backend && python tests/eval/run_eval.py

# Run unit tests
cd backend && pytest
```

## What's where

```
backend/
├── app/
│   ├── agent/
│   │   ├── graph.py            LangGraph wiring + Langfuse tracing
│   │   ├── nodes/{extract, fetch_context, match, classify, decide, persist}.py
│   │   ├── tools.py            typed DB lookups (no agent-generated SQL)
│   │   ├── state.py            TypedDict for LangGraph state
│   │   └── run_one.py          CLI: run agent on a single PDF
│   ├── api/{invoices, metrics}.py
│   ├── db/{models, session}.py
│   ├── schemas/{llm, match, invoice}.py
│   └── services/{pdf, storage}.py
├── scripts/{seed, generate_test_invoices}.py
└── tests/
    ├── unit/{test_match, test_pdf_service}.py
    └── eval/{run_eval.py, golden_invoices/*.pdf, golden_labels.json}

frontend/
├── app/
│   ├── page.tsx                Dashboard (metric cards + 30-day chart + exceptions donut)
│   ├── upload/page.tsx         Drag-drop PDF upload
│   ├── invoices/page.tsx       Table with status filter + pagination
│   ├── invoices/[id]/page.tsx  PDF viewer + extracted + match + audit timeline + action bar
│   └── queue/page.tsx          Pending-review queue
├── components/
│   ├── nav/sidebar.tsx
│   ├── invoices/{pdf-viewer, extracted-fields, match-result, trace-timeline, action-bar, status-badge}.tsx
│   ├── upload/dropzone.tsx
│   └── dashboard/{metric-card, decisions-chart, exceptions-chart}.tsx
├── lib/{api, types, format, utils}.ts
└── hooks/use-invoices.ts       TanStack Query hooks (polling for in-flight invoices)
```

## Notable design choices

- **No agent-generated SQL.** Every DB read is a typed Python function in [`app/agent/tools.py`](backend/app/agent/tools.py). The LLM cannot reach the database directly.
- **Match is deterministic.** The LLM contributes only line-item extraction and a justification string. The match outcome (the thing the decision routes on) is pure Python so it's debuggable, reproducible, and unit-testable.
- **Reconciliation retry on extraction.** If `qty * unit_price ≠ line_total` or `Σ line_totals ≠ subtotal` within $0.50, the extractor is re-prompted with explicit feedback. Triggers in <5% of runs in practice.
- **Background processing via FastAPI BackgroundTasks.** Acceptable for the demo scale; production would swap in Celery / RQ / Cloud Tasks.
- **Langfuse v4 SDK** with a root span per invoice grouping the 6 node calls.

## Out of scope (v1)

- AuthN / multi-tenant / SSO
- Fraud heuristics beyond the authorized-vendor flag
- Email or Slack ingestion (only direct upload)
- Production-grade queue infra
- Vendor-policy RAG / retrieval

## What I'd add for production

- AuthN + per-org tenancy (Clerk or Auth.js) wired to per-invoice row-level security
- Real queue (Celery + Redis, or Cloud Tasks) instead of BackgroundTasks
- Per-vendor policy retrieval feeding into the classifier
- CI eval gate: regenerate the report on every PR; fail the build on a regression in decision accuracy or any false auto-approval
- Soft-delete + history for invoices and match_results (audit_log already append-only)
- Real OCR fallback for scanned/messy PDFs (Tesseract or Azure Document Intelligence as a pre-step before vision)

## Honest limitations

- The 30-invoice eval uses synthetic PDFs generated by ReportLab — they're typographically clean. Real-world scans, handwritten notes, and faxes will degrade extraction. A small set of redacted real invoices would harden the eval.
- Auto-approval threshold is set to `$100,000` in `.env` to suit the synthetic PO sizes; production deployments would tune this much lower per policy.
- The LLM cost on the full eval is ~$1; budget for a few cents per invoice in production.
