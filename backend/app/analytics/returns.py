"""Price-move analytics: a market-adjusted event study, kept deliberately simple.

All functions take pandas Series of closing prices indexed by ``datetime.date`` (any order)
and return plain floats (decimal fractions, 0.031 == +3.1%) or ``None`` when there is not
enough price history to answer.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, time, timedelta

import pandas as pd

MARKET_CLOSE = time(16, 0)
VOL_LOOKBACK = 60  # trading days used for the trailing volatility in `impact`


@dataclass
class EventMove:
    ret_pre: float | None  # day before the reaction day (leak / run-up check)
    ret_d1: float | None  # reaction day: prior close -> reaction-day close
    ret_d5: float | None  # prior close -> close 5 trading days later (incl. reaction day)
    abn_d1: float | None  # ret_d1 minus the benchmark over the same window
    abn_d5: float | None
    impact: float | None  # |abn_d1| in units of trailing daily abnormal-return std. dev.


def _prep(s: pd.Series) -> pd.Series:
    s = s.dropna()
    s.index = pd.Index([d.date() if isinstance(d, datetime) else d for d in s.index])
    return s[~s.index.duplicated(keep="last")].sort_index()


def reaction_day_index(days: list[date], occurred_at: datetime | date) -> int | None:
    """Index of the first trading day on which the market could react to the event.

    An event published after the 16:00 close (or on a non-trading day) is first reflected
    in the next session's close.
    """
    if isinstance(occurred_at, datetime):
        d = occurred_at.date()
        if occurred_at.time() >= MARKET_CLOSE:
            d = d + timedelta(days=1)
    else:
        d = occurred_at
    for i, day in enumerate(days):
        if day >= d:
            return i
    return None


def _ret(s: pd.Series, i0: int, i1: int) -> float | None:
    if i0 < 0 or i1 >= len(s) or i0 >= i1:
        return None
    return float(s.iloc[i1] / s.iloc[i0] - 1.0)


def event_move(closes: pd.Series, bench: pd.Series, occurred_at: datetime | date) -> EventMove:
    empty = EventMove(None, None, None, None, None, None)
    s = _prep(closes)
    b = _prep(bench).reindex(s.index).ffill()
    if s.empty:
        return empty
    r = reaction_day_index(list(s.index), occurred_at)
    if r is None or r == 0:
        return empty

    ret_pre = _ret(s, r - 2, r - 1)
    ret_d1 = _ret(s, r - 1, r)
    ret_d5 = _ret(s, r - 1, r + 4)
    b_d1 = _ret(b, r - 1, r)
    b_d5 = _ret(b, r - 1, r + 4)
    abn_d1 = ret_d1 - b_d1 if ret_d1 is not None and b_d1 is not None else None
    abn_d5 = ret_d5 - b_d5 if ret_d5 is not None and b_d5 is not None else None

    impact = None
    if abn_d1 is not None:
        lo = max(0, r - 1 - VOL_LOOKBACK)
        window = (s.iloc[lo:r].pct_change() - b.iloc[lo:r].pct_change()).dropna()
        if len(window) >= 20 and window.std() > 0:
            impact = float(abs(abn_d1) / window.std())
    return EventMove(ret_pre, ret_d1, ret_d5, abn_d1, abn_d5, impact)


def abnormal_return_after(
    closes: pd.Series, bench: pd.Series, start: date, calendar_days: int = 30
) -> float | None:
    """Stock return minus benchmark return from the close on/after ``start``
    to the last close on/before ``start + calendar_days``."""
    s = _prep(closes)
    b = _prep(bench).reindex(s.index).ffill()
    if s.empty:
        return None
    after = [i for i, d in enumerate(s.index) if d >= start]
    if not after or (s.index[after[0]] - start).days > 5:
        return None  # no price history around the start date
    i0 = after[0]
    end = start + timedelta(days=calendar_days)
    if s.index[-1] < end:
        return None  # horizon not reached yet
    i1 = max(i for i, d in enumerate(s.index) if d <= end)
    r, rb = _ret(s, i0, i1), _ret(b, i0, i1)
    if r is None or rb is None:
        return None
    return r - rb
