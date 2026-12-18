"""Ingest jobs: pull from providers, store idempotently, compute price moves.

Every row carries a ``source_id`` (SEC accession number, PTR document id, news id) that is
unique, so re-running any job never creates duplicates.
"""
from __future__ import annotations

import logging
import traceback
from collections.abc import Callable, Iterable
from datetime import date, datetime, timedelta

import pandas as pd
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .. import config
from ..analytics.returns import abnormal_return_after, event_move
from ..models import Event, IngestRun, InsiderTrade, Person, Price, Ticker, UnparsedFiling
from ..providers.base import EventRecord, ProviderError, TradeRecord, UnparsedRecord

log = logging.getLogger(__name__)
PRICE_CUSHION_DAYS = 120  # extra history so the trailing-volatility window is available


# ---------------------------------------------------------------- storage helpers

def upsert_tickers(db: Session, rows: Iterable[tuple[str, int, str]]) -> int:
    existing = {t.symbol: t for t in db.scalars(select(Ticker))}
    n = 0
    for sym, cik, name in rows:
        t = existing.get(sym)
        if t is None:
            db.add(Ticker(symbol=sym, cik=cik, name=name))
            existing[sym] = True  # first entry wins (the SEC file lists the main class first)
            n += 1
        elif t is not True and (t.cik != cik or t.name != name):
            t.cik, t.name = cik, name
    db.commit()
    return n


def store_events(db: Session, records: Iterable[EventRecord]) -> int:
    records = list(records)
    ids = {r.source_id for r in records}
    seen = set(db.scalars(select(Event.source_id).where(Event.source_id.in_(ids)))) if ids else set()
    n = 0
    for r in records:
        if r.source_id in seen:
            continue
        seen.add(r.source_id)
        db.add(Event(source_id=r.source_id, ticker=r.ticker, source=r.source, type=r.type,
                     headline=r.headline, summary=r.summary, url=r.url,
                     occurred_at=r.occurred_at))
        n += 1
    db.commit()
    return n


def _person(db: Session, r: TradeRecord, cache: dict) -> Person:
    kind = "insider" if r.chamber == "corp" else "official"
    key = (kind, r.person_key)
    if key in cache:
        return cache[key]
    p = db.scalar(select(Person).where(Person.kind == kind, Person.key == r.person_key))
    if p is None:
        p = Person(kind=kind, key=r.person_key, name=r.person_name,
                   chamber=None if kind == "insider" else r.chamber,
                   state=r.state, cik=r.person_cik)
        db.add(p)
        db.flush()
    cache[key] = p
    return p


def store_trades(db: Session, records: Iterable[TradeRecord]) -> int:
    records = list(records)
    ids = {r.source_id for r in records}
    seen = (set(db.scalars(select(InsiderTrade.source_id).where(InsiderTrade.source_id.in_(ids))))
            if ids else set())
    cache: dict = {}
    n = 0
    for r in records:
        if r.source_id in seen:
            continue
        seen.add(r.source_id)
        person = _person(db, r, cache)
        db.add(InsiderTrade(
            source_id=r.source_id, person_id=person.id, ticker=r.ticker, asset_name=r.asset_name,
            chamber=r.chamber, role=r.role, tx_type=r.tx_type, tx_code=r.tx_code,
            tx_date=r.tx_date, filed_date=r.filed_date, shares=r.shares, price=r.price,
            amount_low=r.amount_low, amount_high=r.amount_high, source_url=r.source_url,
            parse_status=r.parse_status,
        ))
        n += 1
    db.commit()
    return n


def store_unparsed(db: Session, rec: UnparsedRecord) -> None:
    if db.scalar(select(UnparsedFiling.id).where(UnparsedFiling.source_id == rec.source_id)):
        return
    db.add(UnparsedFiling(source_id=rec.source_id, chamber=rec.chamber,
                          person_name=rec.person_name, filed_date=rec.filed_date, url=rec.url,
                          reason=rec.reason))
    db.commit()


def known_filing_ids(db: Session, prefix: str) -> set[str]:
    """Filing ids (e.g. 'house:20034201') already stored as trades or as unparsed filings."""
    ids = {s.rsplit(":", 1)[0] for s in
           db.scalars(select(InsiderTrade.source_id).where(InsiderTrade.source_id.like(f"{prefix}:%")))}
    ids |= set(db.scalars(select(UnparsedFiling.source_id).where(
        UnparsedFiling.source_id.like(f"{prefix}:%"))))
    return ids


# ---------------------------------------------------------------- prices

def store_prices(db: Session, frames: dict[str, pd.DataFrame]) -> int:
    n = 0
    for sym, df in frames.items():
        have = set(db.scalars(select(Price.date).where(Price.ticker == sym)))
        for d, row in df.iterrows():
            if d in have:
                continue
            db.add(Price(ticker=sym, date=d, open=_f(row["open"]), high=_f(row["high"]),
                         low=_f(row["low"]), close=float(row["close"]), volume=_f(row["volume"])))
            n += 1
    db.commit()
    return n


def _f(v) -> float | None:
    return None if pd.isna(v) else float(v)


def refresh_prices(db: Session, symbols: Iterable[str], start: date,
                   fetch: Callable | None = None) -> int:
    """Fetch prices for ``symbols`` from ``start`` (or from each symbol's last stored date)."""
    from ..providers.prices import fetch_daily

    fetch = fetch or fetch_daily
    symbols = sorted({s for s in symbols if s} | {config.BENCHMARK})
    last = dict(db.execute(select(Price.ticker, func.max(Price.date))
                           .where(Price.ticker.in_(symbols)).group_by(Price.ticker)).all())
    first = dict(db.execute(select(Price.ticker, func.min(Price.date))
                            .where(Price.ticker.in_(symbols)).group_by(Price.ticker)).all())
    # Symbols whose history already reaches back to `start` only need the recent days;
    # everything else is fetched from `start`. Two batches keep the number of calls low.
    current = [s for s in symbols if s in last and first[s] <= start + timedelta(days=7)]
    groups: dict[date, list[str]] = {}
    if current:
        groups[min(last[s] for s in current) - timedelta(days=3)] = current
    fresh = [s for s in symbols if s not in current]
    if fresh:
        groups.setdefault(start, []).extend(fresh)
    n = 0
    for from_date, syms in groups.items():
        for i in range(0, len(syms), 50):
            n += store_prices(db, fetch(syms[i:i + 50], from_date))
    return n


def load_closes(db: Session, ticker: str) -> pd.Series:
    rows = db.execute(select(Price.date, Price.close).where(Price.ticker == ticker)
                      .order_by(Price.date)).all()
    return pd.Series([r[1] for r in rows], index=[r[0] for r in rows], dtype=float)


# ---------------------------------------------------------------- analytics

def compute_event_moves(db: Session, recompute_days: int = 10) -> int:
    """Fill price moves for events that have none yet, and refresh recent ones whose
    5-day window was still incomplete."""
    cutoff = datetime.now() - timedelta(days=recompute_days)
    events = db.scalars(select(Event).where(
        (Event.ret_d1.is_(None)) | (Event.ret_d5.is_(None)) | (Event.occurred_at >= cutoff))).all()
    bench = load_closes(db, config.BENCHMARK)
    cache: dict[str, pd.Series] = {}
    n = 0
    for ev in events:
        closes = cache.setdefault(ev.ticker, load_closes(db, ev.ticker))
        if closes.empty or bench.empty:
            continue
        mv = event_move(closes, bench, ev.occurred_at)
        ev.ret_pre, ev.ret_d1, ev.ret_d5 = mv.ret_pre, mv.ret_d1, mv.ret_d5
        ev.abn_d1, ev.abn_d5, ev.impact = mv.abn_d1, mv.abn_d5, mv.impact
        n += 1
    db.commit()
    return n


def compute_trade_performance(db: Session) -> int:
    trades = db.scalars(select(InsiderTrade).where(
        InsiderTrade.ticker.is_not(None), InsiderTrade.tx_date.is_not(None),
        (InsiderTrade.abn_tx_30.is_(None)) | (InsiderTrade.abn_filed_30.is_(None)))).all()
    bench = load_closes(db, config.BENCHMARK)
    cache: dict[str, pd.Series] = {}
    n = 0
    for t in trades:
        closes = cache.setdefault(t.ticker, load_closes(db, t.ticker))
        if closes.empty or bench.empty:
            continue
        t.abn_tx_30 = abnormal_return_after(closes, bench, t.tx_date, 30)
        if t.filed_date:
            t.abn_filed_30 = abnormal_return_after(closes, bench, t.filed_date, 30)
        n += 1
    db.commit()
    return n


# ---------------------------------------------------------------- jobs

def run_job(db: Session, name: str, fn: Callable[[], str]) -> str:
    run = IngestRun(job=name, started_at=datetime.now(), status="running")
    db.add(run)
    db.commit()
    try:
        detail = fn()
        run.status = "ok"
    except Exception as exc:  # noqa: BLE001  (record any failure, keep other jobs running)
        detail = f"{type(exc).__name__}: {exc}"
        log.error("job %s failed\n%s", name, traceback.format_exc())
        run.status = "error"
    run.finished_at = datetime.now()
    run.detail = detail
    db.commit()
    log.info("%s: %s (%s)", name, run.status, detail)
    return f"{name}: {run.status} - {detail}"


def _watch_tickers(db: Session, tickers: list[str] | None) -> list[Ticker]:
    syms = tickers or config.WATCHLIST
    found = list(db.scalars(select(Ticker).where(Ticker.symbol.in_(syms))))
    missing = set(syms) - {t.symbol for t in found}
    if missing:
        log.warning("not in the SEC ticker map: %s", ", ".join(sorted(missing)))
    return found


def job_tickers(db: Session) -> str:
    from ..providers.sec import SecProvider

    return f"{upsert_tickers(db, SecProvider().ticker_map())} new tickers"


def job_sec(db: Session, days: int, tickers: list[str] | None = None) -> str:
    from ..providers.sec import SecProvider

    sec = SecProvider()
    since = date.today() - timedelta(days=days)
    ev = tr = 0
    for t in _watch_tickers(db, tickers):
        try:
            ev += store_events(db, sec.events_8k(t.symbol, t.cik, _short(t.name), since))
            tr += store_trades(db, sec.form4_trades(t.cik, since))
        except ProviderError as exc:
            log.warning("SEC %s: %s", t.symbol, exc)
    return f"{ev} new 8-K events, {tr} new Form 4 transactions"


def job_news(db: Session, days: int, tickers: list[str] | None = None) -> str:
    from ..providers.finnhub import FinnhubProvider

    if not config.FINNHUB_KEY:
        return "skipped (FINNHUB_KEY not set)"
    fh = FinnhubProvider()
    end, start = date.today(), date.today() - timedelta(days=days)
    n = 0
    for t in _watch_tickers(db, tickers):
        try:
            n += store_events(db, fh.company_news(t.symbol, start, end))
        except ProviderError as exc:
            log.warning("Finnhub %s: %s", t.symbol, exc)
    return f"{n} new news events"


def job_house(db: Session, days: int, max_filings: int = 400) -> str:
    from ..providers.house import HouseProvider

    hp = HouseProvider()
    since = date.today() - timedelta(days=days)
    known = known_filing_ids(db, "house")
    filings = []
    for year in sorted({since.year, date.today().year}):
        filings += [f for f in hp.filings(year, since) if f"house:{f.doc_id}" not in known]
    filings.sort(key=lambda f: f.filed or date.min, reverse=True)
    n = unparsed = 0
    for f in filings[:max_filings]:
        try:
            trades, bad = hp.trades(f)
        except ProviderError as exc:
            log.warning("House %s: %s", f.doc_id, exc)
            continue
        if bad:
            store_unparsed(db, bad)
            unparsed += 1
        n += store_trades(db, trades)
    return f"{len(filings[:max_filings])} filings, {n} trades, {unparsed} unparsed"


def job_senate(db: Session, days: int, max_filings: int = 400) -> str:
    from ..providers.senate import SenateProvider

    try:
        sp = SenateProvider()
    except ProviderError as exc:
        return f"skipped ({exc})"
    since = date.today() - timedelta(days=days)
    known = known_filing_ids(db, "senate")
    filings = [f for f in sp.filings(since) if f"senate:{f.report_id}" not in known]
    n = unparsed = 0
    for f in filings[:max_filings]:
        try:
            trades, bad = sp.trades(f)
        except ProviderError as exc:
            log.warning("Senate %s: %s", f.report_id, exc)
            continue
        if bad:
            store_unparsed(db, bad)
            unparsed += 1
        n += store_trades(db, trades)
    return f"{len(filings[:max_filings])} filings, {n} trades, {unparsed} unparsed"


def job_prices(db: Session, days: int) -> str:
    """Prices for every ticker that has events or trades (and is a known listed symbol)."""
    syms = set(db.scalars(select(Event.ticker).distinct()))
    syms |= set(db.scalars(select(InsiderTrade.ticker).where(InsiderTrade.ticker.is_not(None))
                           .distinct()))
    syms |= set(config.WATCHLIST)
    listed = set(db.scalars(select(Ticker.symbol)))
    if listed:
        syms = {s for s in syms if s in listed or s in config.WATCHLIST}
    start = date.today() - timedelta(days=days + PRICE_CUSHION_DAYS)
    return f"{refresh_prices(db, syms, start)} new price rows for {len(syms)} tickers"


def job_analytics(db: Session) -> str:
    return (f"{compute_event_moves(db)} event moves, "
            f"{compute_trade_performance(db)} trade performance rows")


def _short(name: str | None) -> str:
    """'NVIDIA CORP' -> 'NVIDIA', 'Apple Inc.' -> 'Apple'."""
    if not name:
        return ""
    words = name.replace(",", "").split()
    drop = {"INC", "INC.", "CORP", "CORP.", "CORPORATION", "CO", "CO.", "LTD", "PLC", "/DE/",
            "HOLDINGS", "GROUP", "COMPANY", "N.V.", "SA", "AG", "LLC", "&", "CLASS", "A"}
    while len(words) > 1 and words[-1].upper() in drop:
        words.pop()
    out = " ".join(words)
    return out.title() if out.isupper() and len(out) > 5 else out


def daily(db: Session, days: int = 7, tickers: list[str] | None = None) -> list[str]:
    return [
        run_job(db, "tickers", lambda: job_tickers(db)),
        run_job(db, "sec", lambda: job_sec(db, days, tickers)),
        run_job(db, "news", lambda: job_news(db, days, tickers)),
        run_job(db, "house", lambda: job_house(db, max(days, 45))),
        run_job(db, "senate", lambda: job_senate(db, max(days, 45))),
        run_job(db, "prices", lambda: job_prices(db, max(days, 45))),
        run_job(db, "analytics", lambda: job_analytics(db)),
    ]
