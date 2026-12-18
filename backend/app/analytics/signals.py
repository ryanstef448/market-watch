"""Trade signals computed from stored insider trades."""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, timedelta


@dataclass
class TradeLike:
    id: int
    ticker: str | None
    person_id: int
    tx_type: str
    tx_date: date | None
    value: float | None  # dollar value (shares*price, or midpoint of a disclosed range)


@dataclass
class ClusterSignal:
    ticker: str
    start: date
    end: date
    people: set[int] = field(default_factory=set)
    trade_ids: list[int] = field(default_factory=list)
    total_value: float = 0.0


def cluster_buys(
    trades: list[TradeLike], window_days: int = 14, min_people: int = 3
) -> list[ClusterSignal]:
    """Find tickers where ``min_people`` distinct people bought within ``window_days``.

    For each ticker the window slides over buys sorted by date; overlapping windows are merged
    into one signal so a long buying spree is reported once.
    """
    by_ticker: dict[str, list[TradeLike]] = defaultdict(list)
    for t in trades:
        if t.tx_type == "buy" and t.ticker and t.tx_date:
            by_ticker[t.ticker].append(t)

    out: list[ClusterSignal] = []
    span = timedelta(days=window_days)
    for ticker, buys in by_ticker.items():
        buys.sort(key=lambda t: t.tx_date)
        current: ClusterSignal | None = None
        lo = 0
        for hi, t in enumerate(buys):
            while buys[hi].tx_date - buys[lo].tx_date > span:
                lo += 1
            window = buys[lo : hi + 1]
            if len({w.person_id for w in window}) >= min_people:
                if current and window[0].tx_date <= current.end:
                    for w in window:
                        if w.id not in current.trade_ids:
                            current.trade_ids.append(w.id)
                            current.people.add(w.person_id)
                            current.total_value += w.value or 0.0
                    current.end = t.tx_date
                else:
                    current = ClusterSignal(ticker, window[0].tx_date, t.tx_date)
                    for w in window:
                        current.trade_ids.append(w.id)
                        current.people.add(w.person_id)
                        current.total_value += w.value or 0.0
                    out.append(current)
    out.sort(key=lambda c: c.end, reverse=True)
    return out


def large_buy_threshold(values: list[float], quantile: float = 0.9) -> float | None:
    vals = sorted(v for v in values if v)
    if len(vals) < 10:
        return None
    return vals[min(len(vals) - 1, int(quantile * len(vals)))]
