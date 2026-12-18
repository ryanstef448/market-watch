from statistics import mean

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import InsiderTrade, Person
from .serialize import person_dict, trade_dict

router = APIRouter(prefix="/api/people", tags=["people"])


def track_record(trades: list[InsiderTrade]) -> dict:
    """How the stocks did in the 30 days after each trade, relative to the benchmark.
    A buy 'worked' if the stock beat the market; a sale worked if it lagged."""
    def stats(attr):
        rows = [(t.tx_type, getattr(t, attr)) for t in trades
                if t.tx_type in ("buy", "sell") and getattr(t, attr) is not None]
        if not rows:
            return None
        signed = [v if tx == "buy" else -v for tx, v in rows]
        return {"n": len(rows), "avg_edge": mean(signed),
                "hit_rate": sum(v > 0 for v in signed) / len(signed)}

    return {"from_trade_date": stats("abn_tx_30"), "from_disclosure": stats("abn_filed_30")}


@router.get("/{person_id}")
def get_person(person_id: int, db: Session = Depends(get_db)):
    p = db.get(Person, person_id)
    if p is None:
        raise HTTPException(404, "person not found")
    trades = db.scalars(select(InsiderTrade).where(InsiderTrade.person_id == p.id)
                        .order_by(InsiderTrade.tx_date.desc())).all()
    lags = [(t.filed_date - t.tx_date).days for t in trades if t.filed_date and t.tx_date]
    return {
        "person": person_dict(p),
        "summary": {
            "trades": len(trades),
            "buys": sum(t.tx_type == "buy" for t in trades),
            "sells": sum(t.tx_type == "sell" for t in trades),
            "tickers": len({t.ticker for t in trades if t.ticker}),
            "avg_filing_lag_days": mean(lags) if lags else None,
            "late_filings": sum(lag > 45 for lag in lags) if p.kind == "official" else None,
        },
        "track_record": track_record(trades),
        "trades": [trade_dict(t, p) for t in trades],
    }
