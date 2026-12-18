"""U.S. Senate Periodic Transaction Reports from the eFD site (efdsearch.senate.gov).

Searching eFD requires accepting the site's terms of use, which prohibit some uses of the
data (for example commercial use and soliciting). This provider accepts them for its session
only when the operator has opted in with SENATE_EFD_ACCEPT_TERMS=true.

Electronic PTRs are HTML tables; paper PTRs are scanned images and are recorded as unparsed.
"""
from __future__ import annotations

import os
import re
from dataclasses import dataclass
from datetime import date

from bs4 import BeautifulSoup

from .base import (
    PoliteClient,
    ProviderError,
    TradeRecord,
    UnparsedRecord,
    parse_amount_range,
    parse_us_date,
)

BASE = "https://efdsearch.senate.gov"
HOME = f"{BASE}/search/home/"
SEARCH = f"{BASE}/search/"
DATA = f"{BASE}/search/report/data/"
PTR_REPORT_TYPE = "[11]"

TX_TYPES = {
    "purchase": "buy",
    "sale (full)": "sell",
    "sale (partial)": "sell",
    "sale": "sell",
    "exchange": "exchange",
}


@dataclass
class SenateFiling:
    report_id: str
    name: str
    office: str
    filed: date | None
    path: str  # /search/view/ptr/<uuid>/ or /search/view/paper/<uuid>/

    @property
    def url(self) -> str:
        return BASE + self.path

    @property
    def is_paper(self) -> bool:
        return "/paper/" in self.path


def parse_search_rows(rows: list[list[str]]) -> list[SenateFiling]:
    """Rows from the search API: [first, last, office, link_html, date_received]."""
    out = []
    for row in rows:
        first, last, office, link_html, received = (row + [""] * 5)[:5]
        m = re.search(r'href="([^"]+)"', link_html)
        if not m:
            continue
        path = m.group(1)
        rid = path.rstrip("/").rsplit("/", 1)[-1]
        out.append(SenateFiling(
            report_id=rid,
            name=f"{first.strip()} {last.strip()}".strip(),
            office=re.sub(r"\s+", " ", office).strip(),
            filed=parse_us_date(received),
            path=path,
        ))
    return out


def _norm(s: str) -> str:
    return re.sub(r"\s+", " ", s or "").strip()


def parse_ptr_html(html: str, filing: SenateFiling) -> list[TradeRecord]:
    soup = BeautifulSoup(html, "lxml")
    table = soup.find("table")
    if table is None:
        return []
    headers = [_norm(th.get_text()).lower() for th in table.find_all("th")]

    def col(cells, name):
        for i, h in enumerate(headers):
            if h.startswith(name) and i < len(cells):
                return _norm(cells[i].get_text(" "))
        return ""

    out = []
    for n, tr in enumerate(table.select("tbody tr")):
        cells = tr.find_all("td")
        if not cells:
            continue
        ticker = col(cells, "ticker")
        ticker = None if ticker in ("", "--", "N/A") else ticker.split()[0].upper()
        tx_raw = col(cells, "type")
        low, high = parse_amount_range(col(cells, "amount"))
        owner = col(cells, "owner")
        out.append(TradeRecord(
            source_id=f"senate:{filing.report_id}:{n}",
            chamber="senate",
            person_name=filing.name,
            person_key=f"senate:{filing.name.lower()}",
            role=owner or "Self",
            tx_type=TX_TYPES.get(tx_raw.lower(), "other"),
            tx_code=tx_raw or None,
            tx_date=parse_us_date(col(cells, "transaction date")),
            filed_date=filing.filed,
            ticker=ticker,
            asset_name=col(cells, "asset name") or None,
            amount_low=low,
            amount_high=high,
            source_url=filing.url,
            parse_status="ok" if tx_raw and (low or high) else "partial",
        ))
    return out


class SenateProvider:
    def __init__(self):
        if os.getenv("SENATE_EFD_ACCEPT_TERMS", "").lower() not in ("1", "true", "yes"):
            raise ProviderError(
                "Senate eFD requires accepting its terms of use. Read them at "
                f"{HOME} and set SENATE_EFD_ACCEPT_TERMS=true in .env to enable this source.")
        self.http = PoliteClient(headers={"User-Agent": "Mozilla/5.0 (Market Watch research)"},
                                 min_interval=1.0)
        self._ready = False

    def _accept_terms(self):
        home = self.http.get(HOME).text
        m = re.search(r'name="csrfmiddlewaretoken" value="([^"]+)"', home)
        if not m:
            raise ProviderError("eFD home page layout changed (no CSRF token)")
        self.http.post(HOME, data={"prohibition_agreement": "1", "csrfmiddlewaretoken": m.group(1)},
                       headers={"Referer": HOME})
        self._ready = True

    def filings(self, since: date, page_size: int = 100) -> list[SenateFiling]:
        if not self._ready:
            self._accept_terms()
        csrf = self.http.cookies.get("csrftoken", "")
        out: list[SenateFiling] = []
        start = 0
        while True:
            resp = self.http.post(DATA, data={
                "start": str(start), "length": str(page_size), "report_types": PTR_REPORT_TYPE,
                "filer_types": "[]", "submitted_start_date": since.strftime("%m/%d/%Y 00:00:00"),
                "submitted_end_date": "", "candidate_state": "", "senator_state": "",
                "office_id": "", "first_name": "", "last_name": "", "csrfmiddlewaretoken": csrf,
            }, headers={"Referer": SEARCH, "X-CSRFToken": csrf}).json()
            rows = resp.get("data", [])
            out.extend(parse_search_rows(rows))
            start += page_size
            if not rows or start >= int(resp.get("recordsFiltered", 0)):
                return out

    def trades(self, filing: SenateFiling) -> tuple[list[TradeRecord], UnparsedRecord | None]:
        if filing.is_paper:
            return [], UnparsedRecord(f"senate:{filing.report_id}", "senate", filing.name,
                                      filing.filed, filing.url, "scanned paper filing")
        trades = parse_ptr_html(self.http.get(filing.url).text, filing)
        if not trades:
            return [], UnparsedRecord(f"senate:{filing.report_id}", "senate", filing.name,
                                      filing.filed, filing.url, "no transactions recognised")
        return trades, None
