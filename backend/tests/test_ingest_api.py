"""Ingest storage + analytics + API, end to end on an in-memory database (no network)."""
from datetime import date, datetime, timedelta

import pandas as pd

from app.ingest import service
from app.providers.base import EventRecord, TradeRecord


def business_days(end: date, n: int) -> list[date]:
    out, d = [], end
    while len(out) < n:
        if d.weekday() < 5:
            out.append(d)
        d -= timedelta(days=1)
    return sorted(out)


END = date(2026, 6, 30)
DAYS = business_days(END, 140)


def fake_fetch(symbols, start, end=None):
    """Deterministic prices: SPY flat; ABC flat at 50 then +10% on DAYS[100]."""
    out = {}
    for s in symbols:
        closes = []
        for i, d in enumerate(DAYS):
            if s == "SPY":
                closes.append(400.0 + (i % 2) * 0.4)  # tiny wiggle so volatility > 0
            else:
                closes.append(50.0 + (i % 2) * 0.1 if i < 100 else 55.0)
        df = pd.DataFrame({"open": closes, "high": closes, "low": closes, "close": closes,
                           "volume": [1e6] * len(DAYS)}, index=DAYS)
        out[s] = df[df.index >= start]
    return out


def seed(db):
    service.upsert_tickers(db, [("ABC", 1, "ABC Corp"), ("SPY", 2, "SPDR S&P 500")])
    service.refresh_prices(db, ["ABC"], DAYS[0], fetch=fake_fetch)
    ev = EventRecord("8k:0001", "ABC", "8k", "earnings", "ABC: Results of operations (earnings)",
                     datetime.combine(DAYS[100], datetime.min.time()).replace(hour=8))
    n_ev = service.store_events(db, [ev, ev])
    trades = [
        TradeRecord("f4:a:0", "corp", "Jane Doe", "cik:9", "buy", DAYS[85], DAYS[87],
                    ticker="ABC", shares=100, price=50, amount_low=5000, amount_high=5000,
                    role="CEO"),
        TradeRecord("house:77:0", "house", "Rep Smith", "house:rep smith", "buy", DAYS[70],
                    DAYS[100], ticker="ABC", amount_low=1001, amount_high=15000, role="Self",
                    state="CA"),
    ]
    n_tr = service.store_trades(db, trades + trades)
    return n_ev, n_tr


def test_ingest_is_idempotent_and_computes_moves(db):
    n_ev, n_tr = seed(db)
    assert (n_ev, n_tr) == (1, 2)
    assert seed(db) == (0, 0)  # re-running stores nothing new
    assert service.compute_event_moves(db) == 1
    assert service.compute_trade_performance(db) == 2

    from app.models import Event, InsiderTrade

    ev = db.query(Event).one()
    prior_close = 50.0 + (99 % 2) * 0.1  # fake_fetch's close on DAYS[99]
    assert abs(ev.ret_d1 - (55.0 / prior_close - 1)) < 1e-9
    assert ev.impact is not None and ev.impact > 5
    jane = db.query(InsiderTrade).filter_by(source_id="f4:a:0").one()
    assert jane.abn_tx_30 is not None and jane.abn_tx_30 > 0.05
    assert service.known_filing_ids(db, "house") == {"house:77"}


def test_api_endpoints(client, db):
    seed(db)
    service.compute_event_moves(db)
    service.compute_trade_performance(db)

    r = client.get("/api/events", params={"sort": "impact"}).json()
    assert r["total"] == 1
    item = r["items"][0]
    assert item["ticker"] == "ABC" and item["company"] == "ABC Corp" and item["impact"] > 5

    assert client.get("/api/events", params={"ticker": "ZZZ"}).json()["total"] == 0
    assert client.get("/api/events/types").json() == [{"type": "earnings", "count": 1}]

    corp = client.get("/api/insiders", params={"chamber": "corp"}).json()
    assert corp["total"] == 1 and corp["items"][0]["person"]["name"] == "Jane Doe"
    congress = client.get("/api/insiders", params={"chamber": "congress"}).json()
    t = congress["items"][0]
    assert t["filing_lag_days"] == (DAYS[100] - DAYS[70]).days
    assert t["value"] == (1001 + 15000) / 2
    assert client.get("/api/insiders", params={"min_amount": 6000}).json()["total"] == 1
    assert client.get("/api/insiders", params={"tx_type": "market"}).json()["total"] == 2
    assert client.get("/api/insiders", params={"tx_type": "sell"}).json()["total"] == 0

    detail = client.get("/api/tickers/abc").json()
    assert detail["name"] == "ABC Corp" and len(detail["events"]) == 1
    assert len(detail["trades"]) == 2

    pid = t["person"]["id"]
    person = client.get(f"/api/people/{pid}").json()
    assert person["summary"]["buys"] == 1
    assert person["track_record"]["from_trade_date"]["n"] == 1
    assert client.get("/api/people/9999").status_code == 404

    sig = client.get("/api/insiders/signals", params={"days": 730}).json()
    assert sig["congress_top_tickers"][0]["ticker"] == "ABC"

    assert client.get("/api/tickers/search", params={"q": "AB"}).json()[0]["symbol"] == "ABC"
    status = client.get("/api/status").json()
    assert status["counts"] == {"events": 1, "trades": 2, "tickers_with_prices": 2}
