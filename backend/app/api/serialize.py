"""Plain-dict serializers shared by the routers."""
from __future__ import annotations

from ..models import Event, InsiderTrade, Person


def trade_value(t: InsiderTrade) -> float | None:
    """Dollar value: exact for Form 4 (shares x price), the midpoint of a disclosed range
    for Congress (or the lower bound for open-ended ranges such as 'Over $50,000,000')."""
    if t.amount_low is None:
        return None
    if t.amount_high is None:
        return t.amount_low
    return (t.amount_low + t.amount_high) / 2


def event_dict(e: Event, company: str | None = None) -> dict:
    return {
        "id": e.id, "ticker": e.ticker, "company": company, "source": e.source, "type": e.type,
        "headline": e.headline, "summary": e.summary, "url": e.url,
        "occurred_at": e.occurred_at.isoformat(),
        "ret_pre": e.ret_pre, "ret_d1": e.ret_d1, "ret_d5": e.ret_d5,
        "abn_d1": e.abn_d1, "abn_d5": e.abn_d5, "impact": e.impact,
    }


def trade_dict(t: InsiderTrade, person: Person | None = None) -> dict:
    p = person or t.person
    lag = (t.filed_date - t.tx_date).days if t.filed_date and t.tx_date else None
    return {
        "id": t.id, "ticker": t.ticker, "asset_name": t.asset_name, "chamber": t.chamber,
        "role": t.role, "tx_type": t.tx_type, "tx_code": t.tx_code,
        "tx_date": t.tx_date.isoformat() if t.tx_date else None,
        "filed_date": t.filed_date.isoformat() if t.filed_date else None,
        "filing_lag_days": lag, "shares": t.shares, "price": t.price,
        "amount_low": t.amount_low, "amount_high": t.amount_high, "value": trade_value(t),
        "source_url": t.source_url, "parse_status": t.parse_status,
        "abn_tx_30": t.abn_tx_30, "abn_filed_30": t.abn_filed_30,
        "person": person_dict(p) if p else None,
    }


def person_dict(p: Person) -> dict:
    return {"id": p.id, "name": p.name, "kind": p.kind, "chamber": p.chamber,
            "party": p.party, "state": p.state}
