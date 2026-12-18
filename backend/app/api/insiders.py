from datetime import date, timedelta
from typing import Literal

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload

from ..analytics.signals import TradeLike, cluster_buys, large_buy_threshold
from ..db import get_db
from ..models import InsiderTrade, Person, UnparsedFiling
from .serialize import person_dict, trade_dict, trade_value

router = APIRouter(prefix="/api/insiders", tags=["insiders"])

CHAMBERS = {
    "corp": ["corp"],
    "congress": ["house", "senate"],
    "house": ["house"],
    "senate": ["senate"],
    "exec": ["exec"],
}
_VALUE = func.coalesce((InsiderTrade.amount_low + InsiderTrade.amount_high) / 2,
                       InsiderTrade.amount_low)


@router.get("")
def list_trades(
    chamber: Literal["corp", "congress", "house", "senate", "exec"] | None = None,
    tx_type: Literal["buy", "sell", "market", "exchange", "other"] | None = None,
    ticker: str | None = None,
    person_id: int | None = None,
    min_amount: float | None = None,
    date_from: date | None = Query(None, alias="from"),
    date_to: date | None = Query(None, alias="to"),
    sort: Literal["tx_date", "filed_date", "value"] = "tx_date",
    limit: int = Query(50, ge=1, le=500),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
):
    q = select(InsiderTrade).options(joinedload(InsiderTrade.person))
    if chamber:
        q = q.where(InsiderTrade.chamber.in_(CHAMBERS[chamber]))
    if tx_type == "market":  # open-market buys and sales only (no grants, exercises, gifts)
        q = q.where(InsiderTrade.tx_type.in_(["buy", "sell"]))
    elif tx_type:
        q = q.where(InsiderTrade.tx_type == tx_type)
    if ticker:
        q = q.where(InsiderTrade.ticker == ticker.upper())
    if person_id:
        q = q.where(InsiderTrade.person_id == person_id)
    if min_amount is not None:
        q = q.where(_VALUE >= min_amount)
    if date_from:
        q = q.where(InsiderTrade.tx_date >= date_from)
    if date_to:
        q = q.where(InsiderTrade.tx_date <= date_to)
    total = db.scalar(select(func.count()).select_from(q.subquery()))
    order = {"tx_date": InsiderTrade.tx_date, "filed_date": InsiderTrade.filed_date,
             "value": _VALUE}[sort]
    q = q.order_by(order.is_(None), order.desc(), InsiderTrade.id.desc())
    trades = db.scalars(q.limit(limit).offset(offset)).unique().all()
    return {"total": total, "items": [trade_dict(t) for t in trades]}


@router.get("/signals")
def signals(days: int = Query(90, ge=7, le=730), db: Session = Depends(get_db)):
    since = date.today() - timedelta(days=days)
    trades = db.scalars(select(InsiderTrade).options(joinedload(InsiderTrade.person))
                        .where(InsiderTrade.tx_date >= since)).unique().all()
    by_id = {t.id: t for t in trades}

    def like(ts):
        return [TradeLike(t.id, t.ticker, t.person_id, t.tx_type, t.tx_date, trade_value(t))
                for t in ts]

    out = {}
    for label, chambers in (("corp", {"corp"}), ("congress", {"house", "senate"})):
        subset = [t for t in trades if t.chamber in chambers]
        clusters = cluster_buys(like(subset))
        buys = [t for t in subset if t.tx_type == "buy"]
        threshold = large_buy_threshold([trade_value(t) or 0 for t in buys])
        large = sorted((t for t in buys if threshold and (trade_value(t) or 0) >= threshold),
                       key=lambda t: trade_value(t) or 0, reverse=True)[:15]
        out[label] = {
            "clusters": [{
                "ticker": c.ticker, "start": c.start.isoformat(), "end": c.end.isoformat(),
                "people": len(c.people), "total_value": c.total_value,
                "names": sorted({by_id[i].person.name for i in c.trade_ids}),
            } for c in clusters[:15]],
            "large_buys": [trade_dict(t) for t in large],
            "large_buy_threshold": threshold,
        }
    # Tickers most traded by members of Congress in the window
    top = db.execute(
        select(InsiderTrade.ticker, func.count(), func.count(func.distinct(InsiderTrade.person_id)))
        .where(InsiderTrade.chamber.in_(["house", "senate"]), InsiderTrade.tx_date >= since,
               InsiderTrade.ticker.is_not(None))
        .group_by(InsiderTrade.ticker).order_by(func.count().desc()).limit(10)).all()
    out["congress_top_tickers"] = [{"ticker": t, "trades": n, "members": m} for t, n, m in top]
    return out


@router.get("/unparsed")
def unparsed(limit: int = Query(50, le=500), db: Session = Depends(get_db)):
    rows = db.scalars(select(UnparsedFiling).order_by(UnparsedFiling.filed_date.desc())
                      .limit(limit)).all()
    return [{"chamber": r.chamber, "person_name": r.person_name,
             "filed_date": r.filed_date.isoformat() if r.filed_date else None,
             "url": r.url, "reason": r.reason} for r in rows]


@router.get("/people")
def search_people(q: str = "", kind: Literal["insider", "official"] | None = None,
                  limit: int = Query(20, le=100), db: Session = Depends(get_db)):
    stmt = select(Person)
    if q:
        stmt = stmt.where(Person.name.ilike(f"%{q}%"))
    if kind:
        stmt = stmt.where(Person.kind == kind)
    return [person_dict(p) for p in db.scalars(stmt.order_by(Person.name).limit(limit))]
