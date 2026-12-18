"""Daily prices via yfinance (unofficial Yahoo Finance access; free, best-effort)."""
from __future__ import annotations

import logging
from datetime import date, timedelta

import pandas as pd

log = logging.getLogger(__name__)


def fetch_daily(symbols: list[str], start: date, end: date | None = None) -> dict[str, pd.DataFrame]:
    """Return {symbol: DataFrame[open, high, low, close, volume]} indexed by date."""
    import yfinance as yf

    if not symbols:
        return {}
    end = end or date.today() + timedelta(days=1)
    raw = yf.download(
        symbols, start=start.isoformat(), end=end.isoformat(), auto_adjust=True,
        group_by="ticker", progress=False, threads=True,
    )
    out: dict[str, pd.DataFrame] = {}
    for sym in symbols:
        try:
            df = raw[sym] if isinstance(raw.columns, pd.MultiIndex) else raw
        except KeyError:
            log.warning("no price data for %s", sym)
            continue
        df = df.rename(columns=str.lower)[["open", "high", "low", "close", "volume"]].dropna(
            subset=["close"])
        if df.empty:
            continue
        df.index = [d.date() for d in pd.to_datetime(df.index)]
        out[sym] = df
    return out
