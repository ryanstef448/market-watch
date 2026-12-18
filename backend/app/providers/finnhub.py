"""Finnhub company news (free tier: 60 calls/min, about a year of history)."""
from __future__ import annotations

from datetime import date, datetime, timezone

from .. import config
from .base import EventRecord, PoliteClient, ProviderError, to_eastern_naive

NEWS_URL = "https://finnhub.io/api/v1/company-news"


def to_events(ticker: str, items: list[dict], per_day: int = 3) -> list[EventRecord]:
    """Convert Finnhub items to events, keeping at most ``per_day`` headlines per day
    (the free feed can return dozens of near-duplicate stories)."""
    seen_headlines: set[str] = set()
    per_day_count: dict[date, int] = {}
    out = []
    for it in sorted(items, key=lambda x: x.get("datetime", 0)):
        headline = (it.get("headline") or "").strip()
        if not headline or headline.lower() in seen_headlines:
            continue
        ts = to_eastern_naive(datetime.fromtimestamp(it["datetime"], tz=timezone.utc))
        if per_day_count.get(ts.date(), 0) >= per_day:
            continue
        per_day_count[ts.date()] = per_day_count.get(ts.date(), 0) + 1
        seen_headlines.add(headline.lower())
        out.append(EventRecord(
            source_id=f"news:{it.get('id') or hash(headline)}",
            ticker=ticker,
            source="news",
            type=(it.get("category") or "news").lower(),
            headline=headline,
            summary=(it.get("summary") or None),
            url=it.get("url"),
            occurred_at=ts,
        ))
    return out


class FinnhubProvider:
    def __init__(self, api_key: str | None = None):
        self.key = api_key or config.FINNHUB_KEY
        if not self.key:
            raise ProviderError("FINNHUB_KEY is not set (free key at https://finnhub.io)")
        self.http = PoliteClient(min_interval=1.1)

    def company_news(self, ticker: str, start: date, end: date) -> list[EventRecord]:
        resp = self.http.get(NEWS_URL, params={
            "symbol": ticker, "from": start.isoformat(), "to": end.isoformat(), "token": self.key,
        })
        return to_events(ticker, resp.json())
