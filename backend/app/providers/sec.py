"""SEC EDGAR: ticker/CIK map, 8-K events and Form 4 insider trades (all free).

EDGAR asks every client to send a User-Agent naming who is making the requests and how to
reach them, and to stay under 10 requests per second.
"""
from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from datetime import date, datetime

from .. import config
from .base import (
    EventRecord,
    PoliteClient,
    ProviderError,
    TradeRecord,
    parse_us_date,
    to_eastern_naive,
)

TICKER_MAP_URL = "https://www.sec.gov/files/company_tickers.json"
SUBMISSIONS_URL = "https://data.sec.gov/submissions/CIK{cik:010d}.json"
ARCHIVE_URL = "https://www.sec.gov/Archives/edgar/data/{cik}/{acc}/{doc}"
FILING_INDEX_URL = "https://www.sec.gov/Archives/edgar/data/{cik}/{acc}/"

# 8-K items, most significant first. 7.01 / 8.01 / 9.01 are generic and used only as fallbacks.
ITEM_TYPES: dict[str, tuple[str, str]] = {
    "1.03": ("bankruptcy", "Bankruptcy or receivership"),
    "4.02": ("restatement", "Prior financials no longer reliable"),
    "2.01": ("acquisition", "Completed acquisition or disposition"),
    "1.01": ("material_agreement", "Entered a material agreement"),
    "1.02": ("agreement_terminated", "Terminated a material agreement"),
    "2.02": ("earnings", "Results of operations (earnings)"),
    "2.05": ("restructuring", "Exit or restructuring costs"),
    "2.06": ("impairment", "Material impairment"),
    "3.01": ("delisting", "Delisting or listing-rule notice"),
    "4.01": ("auditor_change", "Change of auditor"),
    "5.02": ("exec_change", "Director or officer change"),
    "5.07": ("shareholder_vote", "Shareholder vote results"),
    "2.03": ("debt", "New debt obligation"),
    "3.02": ("equity_sale", "Unregistered sale of equity"),
    "5.03": ("bylaws", "Charter or bylaw amendment"),
    "7.01": ("reg_fd", "Regulation FD disclosure"),
    "8.01": ("other_event", "Other material event"),
}
_ITEM_ORDER = list(ITEM_TYPES)

# Form 4 transaction codes.
TX_CODES = {
    "P": "buy",  # open-market or private purchase
    "S": "sell",  # open-market or private sale
}


def classify_8k(items: str) -> tuple[str, list[str]] | None:
    """Map an 8-K's comma separated item list to (event_type, [labels]).
    Returns None when the filing only carries exhibits (9.01)."""
    codes = [c.strip() for c in (items or "").split(",") if c.strip()]
    known = sorted((c for c in codes if c in ITEM_TYPES), key=_ITEM_ORDER.index)
    if not known:
        return None
    return ITEM_TYPES[known[0]][0], [ITEM_TYPES[c][1] for c in known]


def raw_form4_doc(primary_document: str) -> str:
    """EDGAR lists the XSL-rendered path (``xslF345X05/doc.xml``); the raw XML has no prefix."""
    return re.sub(r"^xsl[^/]+/", "", primary_document)


def _text(el: ET.Element | None, path: str) -> str | None:
    if el is None:
        return None
    node = el.find(path)
    if node is None:
        return None
    val = node.findtext("value") if node.find("value") is not None else node.text
    return val.strip() if val and val.strip() else None


def _float(s: str | None) -> float | None:
    try:
        return float(s) if s is not None else None
    except ValueError:
        return None


def _role(rel: ET.Element | None) -> str | None:
    if rel is None:
        return None
    parts = []
    title = _text(rel, "officerTitle")
    if _text(rel, "isOfficer") in ("1", "true"):
        parts.append(title or "Officer")
    if _text(rel, "isDirector") in ("1", "true"):
        parts.append("Director")
    if _text(rel, "isTenPercentOwner") in ("1", "true"):
        parts.append("10% Owner")
    if _text(rel, "isOther") in ("1", "true"):
        parts.append(_text(rel, "otherText") or "Other")
    return ", ".join(parts) or None


def parse_form4(xml_text: str, accession: str, filed: date | None, url: str | None = None
                ) -> list[TradeRecord]:
    """Parse the non-derivative transactions of a Form 4 into trade records (one per owner
    for the first reporting owner; joint filings are attributed to the first owner)."""
    root = ET.fromstring(xml_text.encode("utf-8") if isinstance(xml_text, str) else xml_text)
    ticker = (_text(root, "issuer/issuerTradingSymbol") or "").upper() or None
    owner = root.find("reportingOwner")
    owner_cik = _text(owner, "reportingOwnerId/rptOwnerCik")
    owner_name = _text(owner, "reportingOwnerId/rptOwnerName") or "Unknown"
    role = _role(owner.find("reportingOwnerRelationship") if owner is not None else None)

    out: list[TradeRecord] = []
    for i, tx in enumerate(root.findall("nonDerivativeTable/nonDerivativeTransaction")):
        code = _text(tx, "transactionCoding/transactionCode")
        shares = _float(_text(tx, "transactionAmounts/transactionShares"))
        price = _float(_text(tx, "transactionAmounts/transactionPricePerShare"))
        value = shares * price if shares is not None and price else None
        out.append(TradeRecord(
            source_id=f"f4:{accession}:{i}",
            chamber="corp",
            person_name=_title_name(owner_name),
            person_key=f"cik:{int(owner_cik)}" if owner_cik else f"name:{owner_name}",
            person_cik=int(owner_cik) if owner_cik else None,
            tx_type=TX_CODES.get(code or "", "other"),
            tx_code=code,
            tx_date=parse_us_date((_text(tx, "transactionDate") or "")[:10]),
            filed_date=filed,
            ticker=ticker,
            asset_name=_text(tx, "securityTitle"),
            role=role,
            shares=shares,
            price=price,
            amount_low=value,
            amount_high=value,
            source_url=url,
        ))
    return out


_ENTITY_WORDS = {"INC", "INC.", "LLC", "L.L.C.", "LP", "L.P.", "LTD", "CORP", "CORP.", "TRUST",
                 "FUND", "PARTNERS", "CAPITAL", "HOLDINGS", "MANAGEMENT", "GROUP", "CO", "CO.",
                 "PLC", "FOUNDATION", "ADVISORS", "INVESTMENTS", "N.V.", "S.A.", "AG"}


def _title_name(name: str) -> str:
    """EDGAR lists people as 'LAST FIRST MIDDLE' (sometimes mixed case, 'Kress Colette');
    show them as 'First Middle Last'. Company owners (e.g. 'BlackRock Inc.') are left alone."""
    parts = name.replace(",", " ").split()
    if len(parts) < 2 or any(p.upper() in _ENTITY_WORDS for p in parts):
        return name
    ordered = parts[1:] + parts[:1]
    if name.isupper():
        ordered = [p.capitalize() for p in ordered]
    return " ".join(ordered)


class SecProvider:
    def __init__(self, user_agent: str | None = None):
        ua = user_agent or config.SEC_USER_AGENT
        if not ua:
            raise ProviderError(
                "SEC_USER_AGENT is not set. EDGAR requires a User-Agent with a name and "
                "contact email, e.g. SEC_USER_AGENT='Market Watch you@example.com' in .env")
        self.http = PoliteClient(headers={"User-Agent": ua, "Accept-Encoding": "gzip, deflate"},
                                 min_interval=0.12)

    def ticker_map(self) -> list[tuple[str, int, str]]:
        data = self.http.get(TICKER_MAP_URL).json()
        return [(r["ticker"].upper(), int(r["cik_str"]), r["title"]) for r in data.values()]

    def recent_filings(self, cik: int, forms: set[str], since: date) -> list[dict]:
        """Recent filings for a company from the submissions API (newest first)."""
        recent = self.http.get(SUBMISSIONS_URL.format(cik=cik)).json()["filings"]["recent"]
        cols = list(recent)
        out = []
        for row in zip(*(recent[c] for c in cols)):
            f = dict(zip(cols, row))
            if f["form"] not in forms:
                continue
            filed = date.fromisoformat(f["filingDate"])
            if filed < since:
                break
            f["filed"] = filed
            out.append(f)
        return out

    def events_8k(self, ticker: str, cik: int, company: str, since: date) -> list[EventRecord]:
        out = []
        for f in self.recent_filings(cik, {"8-K"}, since):
            cls = classify_8k(f.get("items", ""))
            if not cls:
                continue
            etype, labels = cls
            acc = f["accessionNumber"]
            accepted = f.get("acceptanceDateTime")
            if accepted:  # e.g. "2026-11-17T21:20:51.000Z" (UTC)
                occurred = to_eastern_naive(datetime.fromisoformat(accepted.replace("Z", "")[:19]))
            else:
                occurred = datetime.combine(f["filed"], datetime.min.time())
            out.append(EventRecord(
                source_id=f"8k:{acc}",
                ticker=ticker,
                source="8k",
                type=etype,
                headline=f"{company}: {labels[0]}",
                summary="; ".join(labels[1:]) or None,
                occurred_at=occurred,
                url=ARCHIVE_URL.format(cik=cik, acc=acc.replace("-", ""),
                                       doc=f.get("primaryDocument", "")),
            ))
        return out

    def form4_trades(self, cik: int, since: date, limit: int = 200) -> list[TradeRecord]:
        out: list[TradeRecord] = []
        for f in self.recent_filings(cik, {"4", "4/A"}, since)[:limit]:
            acc = f["accessionNumber"]
            doc = raw_form4_doc(f["primaryDocument"])
            url = ARCHIVE_URL.format(cik=cik, acc=acc.replace("-", ""), doc=doc)
            try:
                xml = self.http.get(url).text
                out.extend(parse_form4(xml, acc, f["filed"], url))
            except (ProviderError, ET.ParseError):
                continue
        return out
