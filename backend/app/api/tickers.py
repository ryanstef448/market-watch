from datetime import date, timedelta

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, joinedload

from ..db import get_db
from ..models import Event, InsiderTrade, Price, Ticker
from .serialize import event_dict, trade_dict

router = APIRouter(prefix="/api/tickers", tags=["tickers"])


@router.get("/search")
def search(q: str = Query(..., min_length=1), limit: int = Query(10, le=50),
           db: Session = Depends(get_db)):
    """Tickers we have data for, matched on symbol prefix or company name."""
    have = select(Price.ticker).distinct()
    rows = db.scalars(select(Ticker).where(
        Ticker.symbol.in_(have),
        or_(Ticker.symbol.ilike(f"{q}%"), Ticker.name.ilike(f"%{q}%")))
        .order_by(func.length(Ticker.symbol), Ticker.symbol).limit(limit)).all()
    return [{"symbol": t.symbol, "name": t.name} for t in rows]


@router.get("/{symbol}")
def ticker_detail(symbol: str, days: int = Query(365, ge=30, le=3650),
                  db: Session = Depends(get_db)):
    sym = symbol.upper()
    t = db.get(Ticker, sym)
    since = date.today() - timedelta(days=days)
    prices = db.scalars(select(Price).where(Price.ticker == sym, Price.date >= since)
                        .order_by(Price.date)).all()
    if t is None and not prices:
        raise HTTPException(404, f"no data for {sym}")
    events = db.scalars(select(Event).where(Event.ticker == sym, Event.occurred_at >= since)
                        .order_by(Event.occurred_at.desc())).all()
    trades = db.scalars(select(InsiderTrade).options(joinedload(InsiderTrade.person))
                        .where(InsiderTrade.ticker == sym, InsiderTrade.tx_date >= since)
                        .order_by(InsiderTrade.tx_date.desc())).unique().all()
    return {
        "symbol": sym,
        "name": t.name if t else None,
        "prices": [{"date": p.date.isoformat(), "open": p.open, "high": p.high, "low": p.low,
                    "close": p.close, "volume": p.volume} for p in prices],
        "events": [event_dict(e, t.name if t else None) for e in events],
        "trades": [trade_dict(tr) for tr in trades],
    }
