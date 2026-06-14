"""Dashboard metrics."""

from __future__ import annotations

from collections import defaultdict
from datetime import UTC, datetime, timedelta
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_db
from app.db.models import Invoice, MatchResult

router = APIRouter(prefix="/metrics", tags=["metrics"])


class SummaryMetrics(BaseModel):
    total: int
    auto_approved: int
    pending: int
    approved: int
    rejected: int
    failed: int
    auto_approval_rate: float
    avg_processing_seconds: float | None


class ExceptionCount(BaseModel):
    type: str
    count: int


class DailyCount(BaseModel):
    date: str
    auto_approved: int
    pending_review: int
    approved: int
    rejected: int
    failed: int


@router.get("/summary", response_model=SummaryMetrics)
async def summary(
    from_: Annotated[datetime | None, Query(alias="from")] = None,
    to: datetime | None = None,
    db: AsyncSession = Depends(get_db),
):
    stmt = select(Invoice.status, func.count(Invoice.id)).group_by(Invoice.status)
    if from_:
        stmt = stmt.where(Invoice.uploaded_at >= from_)
    if to:
        stmt = stmt.where(Invoice.uploaded_at <= to)
    rows = (await db.execute(stmt)).all()
    by_status = {s: c for s, c in rows}

    total = sum(by_status.values())
    auto_approved = by_status.get("auto_approved", 0) + by_status.get("approved", 0)
    pending = by_status.get("pending_review", 0)
    approved = by_status.get("approved", 0)
    rejected = by_status.get("rejected", 0)
    failed = by_status.get("failed", 0)

    # Avg processing time = processed_at - uploaded_at where present
    proc_stmt = select(
        func.avg(
            func.extract("epoch", Invoice.processed_at) - func.extract("epoch", Invoice.uploaded_at)
        )
    ).where(Invoice.processed_at.isnot(None))
    if from_:
        proc_stmt = proc_stmt.where(Invoice.uploaded_at >= from_)
    if to:
        proc_stmt = proc_stmt.where(Invoice.uploaded_at <= to)
    avg_seconds = (await db.execute(proc_stmt)).scalar()
    avg_sec_float = float(avg_seconds) if avg_seconds is not None else None

    return SummaryMetrics(
        total=total,
        auto_approved=auto_approved,
        pending=pending,
        approved=approved,
        rejected=rejected,
        failed=failed,
        auto_approval_rate=round(auto_approved / total, 3) if total else 0.0,
        avg_processing_seconds=round(avg_sec_float, 2) if avg_sec_float is not None else None,
    )


@router.get("/exceptions", response_model=list[ExceptionCount])
async def exceptions(
    from_: Annotated[datetime | None, Query(alias="from")] = None,
    to: datetime | None = None,
    db: AsyncSession = Depends(get_db),
):
    stmt = select(MatchResult.match_outcome, func.count(MatchResult.id)).group_by(
        MatchResult.match_outcome
    )
    if from_:
        stmt = stmt.where(MatchResult.created_at >= from_)
    if to:
        stmt = stmt.where(MatchResult.created_at <= to)
    rows = (await db.execute(stmt)).all()
    return [ExceptionCount(type=t, count=c) for t, c in rows if t != "clean_match"]


@router.get("/daily", response_model=list[DailyCount])
async def daily(
    days: int = Query(default=30, ge=1, le=90),
    db: AsyncSession = Depends(get_db),
):
    """Stacked-bar friendly: counts by status per day for the last N days."""
    since = datetime.now(UTC) - timedelta(days=days)
    stmt = (
        select(
            func.date_trunc("day", Invoice.uploaded_at).label("day"),
            Invoice.status,
            func.count(Invoice.id),
        )
        .where(Invoice.uploaded_at >= since)
        .group_by("day", Invoice.status)
        .order_by("day")
    )
    rows = (await db.execute(stmt)).all()

    by_day: dict[str, dict[str, int]] = defaultdict(lambda: defaultdict(int))
    for day, status_, count in rows:
        by_day[day.date().isoformat()][status_] += int(count)

    out = []
    for d in sorted(by_day.keys()):
        s = by_day[d]
        out.append(DailyCount(
            date=d,
            auto_approved=s.get("auto_approved", 0),
            pending_review=s.get("pending_review", 0),
            approved=s.get("approved", 0),
            rejected=s.get("rejected", 0),
            failed=s.get("failed", 0),
        ))
    return out
