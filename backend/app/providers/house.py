"""U.S. House Periodic Transaction Reports (PTRs) from the Clerk's disclosure site.

The yearly index ``{YEAR}FD.zip`` lists every financial disclosure filing; PTRs have
FilingType "P". Electronically filed PTRs are text PDFs that parse well. Paper filings are
scanned images with no text layer: those are recorded as unparsed with a link to the PDF.
"""
from __future__ import annotations

import io
import re
import xml.etree.ElementTree as ET
import zipfile
from dataclasses import dataclass
from datetime import date

from .base import (
    PoliteClient,
    TradeRecord,
    UnparsedRecord,
    parse_amount_range,
    parse_us_date,
)

INDEX_URL = "https://disclosures-clerk.house.gov/public_disc/financial-pdfs/{year}FD.zip"
PTR_URL = "https://disclosures-clerk.house.gov/public_disc/ptr-pdfs/{year}/{doc_id}.pdf"

TX_TYPES = {"P": "buy", "S": "sell", "S (partial)": "sell", "E": "exchange"}

_DATE = r"\d{1,2}/\d{1,2}/\d{4}"
_AMOUNT = r"(?:\$[\d,]+(?:\s*-\s*(?:\$[\d,]+)?)?|Over\s+\$[\d,]+)"
RECORD_RE = re.compile(
    rf"^(?:(?P<owner>SP|JT|DC)\s+)?(?P<asset>.*?)\s*"
    rf"(?P<type>S \(partial\)|P|S|E)\s+(?P<tx>{_DATE})\s+(?P<notif>{_DATE})\s+"
    rf"(?P<amount>{_AMOUNT})\s*$"
)
# "F S: New", "S O: Trust", "D: ...", "C: ...", "L: US" once the PDF's null padding is removed
META_RE = re.compile(r"^(?:[A-Z]\s)*[A-Z]\s?:")
HEADER_LINES = ("ID Owner Asset", "Type Date Gains", "$200?")
TICKER_RE = re.compile(r"\(([A-Z][A-Z0-9]{0,5}(?:[.\-/][A-Z])?)\)")
EXCH_TICKER_RE = re.compile(r"\b(?:NYSE|NASDAQ|NYSEARCA|NYSEAMERICAN|BATS|AMEX):\s*([A-Z][A-Z.]{0,6})\b")
ASSET_TYPE_RE = re.compile(r"\[([A-Z]{2})\]")


@dataclass
class HouseFiling:
    doc_id: str
    name: str
    state_district: str
    filed: date | None
    year: int

    @property
    def url(self) -> str:
        return PTR_URL.format(year=self.year, doc_id=self.doc_id)


def parse_index(xml_bytes: bytes, year: int) -> list[HouseFiling]:
    root = ET.fromstring(xml_bytes)
    out = []
    for m in root.findall("Member"):
        if (m.findtext("FilingType") or "").strip() != "P":
            continue
        name = " ".join(x for x in (m.findtext("First"), m.findtext("Last"),
                                    m.findtext("Suffix")) if x and x.strip())
        out.append(HouseFiling(
            doc_id=(m.findtext("DocID") or "").strip(),
            name=name.strip(),
            state_district=(m.findtext("StateDst") or "").strip(),
            filed=parse_us_date(m.findtext("FilingDate")),
            year=year,
        ))
    return out


def clean_text(raw: str) -> str:
    return raw.replace("\x00", "").replace("�", "-")


def extract_ticker(asset: str) -> str | None:
    m = TICKER_RE.search(asset) or EXCH_TICKER_RE.search(asset)
    if not m:
        return None
    return m.group(1).replace("/", ".").upper()


def parse_ptr_text(text: str, filing: HouseFiling) -> list[TradeRecord]:
    """Parse the text layer of an electronic House PTR."""
    lines = [ln.strip() for ln in clean_text(text).splitlines()]
    trades: list[TradeRecord] = []
    i = 0
    while i < len(lines):
        m = RECORD_RE.match(lines[i])
        if not m:
            i += 1
            continue
        asset_parts = [m.group("asset")]
        amount = m.group("amount")
        j = i + 1
        # Continuation lines: the rest of the asset name (and maybe the end of the amount range)
        while j < len(lines):
            ln = lines[j]
            if (not ln or META_RE.match(ln) or RECORD_RE.match(ln)
                    or ln.startswith(HEADER_LINES) or ln.startswith("* For the complete")):
                break
            if amount.rstrip().endswith("-"):
                tail = re.search(r"(\$[\d,]+)\s*$", ln)
                if tail:
                    amount = f"{amount} {tail.group(1)}"
                    ln = ln[: tail.start()].strip()
            if ln:
                asset_parts.append(ln)
            j += 1
        asset = " ".join(p for p in asset_parts if p).strip()
        low, high = parse_amount_range(amount)
        at = ASSET_TYPE_RE.search(asset)
        trades.append(TradeRecord(
            source_id=f"house:{filing.doc_id}:{len(trades)}",
            chamber="house",
            person_name=filing.name,
            person_key=f"house:{filing.name.lower()}",
            state=filing.state_district[:2] or None,
            role={"SP": "Spouse", "JT": "Joint", "DC": "Dependent child"}.get(
                m.group("owner") or "", "Self"),
            tx_type=TX_TYPES.get(m.group("type"), "other"),
            tx_code=m.group("type"),
            tx_date=parse_us_date(m.group("tx")),
            filed_date=filing.filed,
            ticker=extract_ticker(asset),
            asset_name=ASSET_TYPE_RE.sub("", asset).strip(),
            amount_low=low,
            amount_high=high,
            source_url=filing.url,
            parse_status="ok" if at else "partial",
        ))
        i = j
    return trades


def pdf_text(pdf_bytes: bytes) -> str:
    import pdfplumber

    with pdfplumber.open(io.BytesIO(pdf_bytes)) as pdf:
        return "\n".join((p.extract_text() or "") for p in pdf.pages)


class HouseProvider:
    def __init__(self):
        self.http = PoliteClient(headers={"User-Agent": "Mozilla/5.0 (Market Watch research)"},
                                 min_interval=0.5)

    def filings(self, year: int, since: date | None = None) -> list[HouseFiling]:
        raw = self.http.get(INDEX_URL.format(year=year)).content
        with zipfile.ZipFile(io.BytesIO(raw)) as zf:
            xml_name = next(n for n in zf.namelist() if n.lower().endswith(".xml"))
            filings = parse_index(zf.read(xml_name), year)
        if since:
            filings = [f for f in filings if f.filed and f.filed >= since]
        return filings

    def trades(self, filing: HouseFiling) -> tuple[list[TradeRecord], UnparsedRecord | None]:
        text = pdf_text(self.http.get(filing.url).content)
        if not clean_text(text).strip():
            return [], UnparsedRecord(f"house:{filing.doc_id}", "house", filing.name,
                                      filing.filed, filing.url, "scanned paper filing (no text)")
        trades = parse_ptr_text(text, filing)
        if not trades:
            return [], UnparsedRecord(f"house:{filing.doc_id}", "house", filing.name,
                                      filing.filed, filing.url, "no transactions recognised")
        return trades, None
