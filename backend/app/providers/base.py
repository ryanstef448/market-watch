"""Shared plumbing for data providers: a polite, rate-limited HTTP client and plain records.

Providers return these records; the ingest layer turns them into database rows. A paid data
source can be added later by writing another provider that yields the same records.
"""
from __future__ import annotations

import logging
import threading
import time
from dataclasses import dataclass
from datetime import date, datetime

import httpx

log = logging.getLogger(__name__)


class ProviderError(RuntimeError):
    pass


class PoliteClient:
    """httpx client with a minimum interval between requests and retries on 429/5xx."""

    def __init__(self, headers: dict[str, str] | None = None, min_interval: float = 0.15,
                 timeout: float = 30.0, retries: int = 3, **kwargs):
        self._client = httpx.Client(headers=headers or {}, timeout=timeout,
                                    follow_redirects=True, **kwargs)
        self._min_interval = min_interval
        self._retries = retries
        self._last = 0.0
        self._lock = threading.Lock()

    def _wait(self):
        with self._lock:
            delta = time.monotonic() - self._last
            if delta < self._min_interval:
                time.sleep(self._min_interval - delta)
            self._last = time.monotonic()

    def request(self, method: str, url: str, **kwargs) -> httpx.Response:
        for attempt in range(self._retries + 1):
            self._wait()
            try:
                resp = self._client.request(method, url, **kwargs)
            except httpx.TransportError as exc:
                if attempt == self._retries:
                    raise ProviderError(f"{method} {url}: {exc}") from exc
                time.sleep(2**attempt)
                continue
            if resp.status_code in (429, 500, 502, 503, 504) and attempt < self._retries:
                time.sleep(2 ** (attempt + 1))
                continue
            if resp.status_code >= 400:
                raise ProviderError(f"{method} {url}: HTTP {resp.status_code}")
            return resp
        raise ProviderError(f"{method} {url}: retries exhausted")

    def get(self, url: str, **kwargs) -> httpx.Response:
        return self.request("GET", url, **kwargs)

    def post(self, url: str, **kwargs) -> httpx.Response:
        return self.request("POST", url, **kwargs)

    @property
    def cookies(self):
        return self._client.cookies

    def close(self):
        self._client.close()


@dataclass
class EventRecord:
    source_id: str
    ticker: str
    source: str  # 8k | news
    type: str
    headline: str
    occurred_at: datetime
    url: str | None = None
    summary: str | None = None


@dataclass
class TradeRecord:
    source_id: str
    chamber: str  # corp | house | senate | exec
    person_name: str
    person_key: str  # stable id for the person within its kind
    tx_type: str  # buy | sell | exchange | other
    tx_date: date | None
    filed_date: date | None
    ticker: str | None = None
    asset_name: str | None = None
    role: str | None = None
    tx_code: str | None = None
    shares: float | None = None
    price: float | None = None
    amount_low: float | None = None
    amount_high: float | None = None
    source_url: str | None = None
    parse_status: str = "ok"
    person_cik: int | None = None
    state: str | None = None


@dataclass
class UnparsedRecord:
    source_id: str
    chamber: str
    person_name: str
    filed_date: date | None
    url: str
    reason: str


def to_eastern_naive(dt: datetime) -> datetime:
    """Convert to naive US/Eastern time. Event times are stored this way because the
    market-close rule (16:00) is defined in Eastern time. Naive input is assumed to be UTC."""
    from datetime import timezone
    from zoneinfo import ZoneInfo

    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(ZoneInfo("America/New_York")).replace(tzinfo=None)


def parse_us_date(s: str | None) -> date | None:
    if not s:
        return None
    s = s.strip()
    for fmt in ("%m/%d/%Y", "%Y-%m-%d", "%m/%d/%y"):
        try:
            return datetime.strptime(s, fmt).date()
        except ValueError:
            pass
    return None


# Dollar ranges used on congressional Periodic Transaction Reports.
def parse_amount_range(text: str | None) -> tuple[float | None, float | None]:
    import re

    if not text:
        return None, None
    nums = [float(n.replace(",", "")) for n in re.findall(r"\$\s*([\d,]+)", text)]
    if not nums:
        return None, None
    if "over" in text.lower() or len(nums) == 1:
        return nums[0], None if "over" in text.lower() else nums[0]
    return nums[0], nums[1]
