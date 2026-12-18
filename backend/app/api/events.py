from datetime import date, datetime, time, timedelta
from typing import Literal

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import Event, Ticker
from .serialize import event_dict

router = APIRouter(prefix="/api/events", tags=["events"])


@router.get("")
def list_events(
    ticker: str | None = None,
    type: str | None = None,
    source: Literal["8k", "news"] | None = None,
    date_from: date | None = Query(None, alias="from"),
    date_to: date | None = Query(None, alias="to"),
    min_impact: float | None = None,
    sort: Literal["date", "impact", "move"] = "date",
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
):
    q = select(Event, Ticker.name).outerjoin(Ticker, Ticker.symbol == Event.ticker)
    if ticker:
        q = q.where(Event.ticker == ticker.upper())
    if type:
        q = q.where(Event.type == type)
    if source:
        q = q.where(Event.source == source)
    if date_from:
        q = q.where(Event.occurred_at >= datetime.combine(date_from, time.min))
    if date_to:
        q = q.where(Event.occurred_at < datetime.combine(date_to + timedelta(days=1), time.min))
    if min_impact is not None:
        q = q.where(Event.impact >= min_impact)

    total = db.scalar(select(func.count()).select_from(q.subquery()))
    if sort == "impact":
        q = q.order_by(Event.impact.is_(None), Event.impact.desc(), Event.occurred_at.desc())
    elif sort == "move":
        q = q.order_by(Event.abn_d1.is_(None), func.abs(Event.abn_d1).desc())
    else:
        q = q.order_by(Event.occurred_at.desc())
    rows = db.execute(q.limit(limit).offset(offset)).all()
    return {"total": total, "items": [event_dict(e, name) for e, name in rows]}


@router.get("/types")
def event_types(db: Session = Depends(get_db)):
    rows = db.execute(select(Event.type, func.count()).group_by(Event.type)
                      .order_by(func.count().desc())).all()
    return [{"type": t, "count": n} for t, n in rows]
