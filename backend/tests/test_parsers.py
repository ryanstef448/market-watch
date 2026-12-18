from datetime import date

from app.providers.base import parse_amount_range
from app.providers.finnhub import to_events
from app.providers.house import HouseFiling, extract_ticker, parse_index, parse_ptr_text
from app.providers.sec import _title_name, classify_8k, parse_form4, raw_form4_doc
from app.providers.senate import SenateFiling, parse_ptr_html, parse_search_rows


# ---------------------------------------------------------------- SEC

def test_form4_fixture(fixture_text):
    trades = parse_form4(fixture_text("form4_nvda.xml"), "0001-26-000001", date(2026, 12, 11))
    assert len(trades) == 1
    tr = trades[0]
    assert tr.ticker == "NVDA" and tr.chamber == "corp"
    assert tr.person_name == "Scott Gawel"
    assert tr.role == "Principal Accounting Officer"
    assert tr.tx_code == "F" and tr.tx_type == "other"  # tax withholding, not a market trade
    assert tr.tx_date == date(2026, 12, 9)
    assert tr.shares == 2933 and tr.price == 129.86
    assert tr.amount_low == tr.amount_high == 2933 * 129.86
    assert tr.source_id == "f4:0001-26-000001:0"


def test_form4_open_market_purchase():
    xml = """<ownershipDocument>
      <issuer><issuerTradingSymbol>abc</issuerTradingSymbol></issuer>
      <reportingOwner>
        <reportingOwnerId><rptOwnerCik>0000123</rptOwnerCik><rptOwnerName>DOE JANE Q</rptOwnerName></reportingOwnerId>
        <reportingOwnerRelationship><isDirector>1</isDirector><isOfficer>0</isOfficer></reportingOwnerRelationship>
      </reportingOwner>
      <nonDerivativeTable><nonDerivativeTransaction>
        <securityTitle><value>Common Stock</value></securityTitle>
        <transactionDate><value>2026-03-02</value></transactionDate>
        <transactionCoding><transactionCode>P</transactionCode></transactionCoding>
        <transactionAmounts>
          <transactionShares><value>1000</value></transactionShares>
          <transactionPricePerShare><value>25.5</value></transactionPricePerShare>
        </transactionAmounts>
      </nonDerivativeTransaction></nonDerivativeTable>
    </ownershipDocument>"""
    (tr,) = parse_form4(xml, "acc", None)
    assert tr.ticker == "ABC" and tr.tx_type == "buy" and tr.role == "Director"
    assert tr.person_name == "Jane Q Doe" and tr.person_key == "cik:123"
    assert tr.amount_low == 25500


def test_classify_8k():
    assert classify_8k("2.02,9.01") == ("earnings", ["Results of operations (earnings)"])
    etype, labels = classify_8k("8.01,5.02,9.01")
    assert etype == "exec_change" and len(labels) == 2
    assert classify_8k("9.01") is None
    assert classify_8k("") is None


def test_helpers():
    assert raw_form4_doc("xslF345X06/wk-form4_1.xml") == "wk-form4_1.xml"
    assert raw_form4_doc("doc4.xml") == "doc4.xml"
    assert _title_name("HUANG JEN HSUN") == "Jen Hsun Huang"
    assert _title_name("Kress Colette") == "Colette Kress"
    assert _title_name("Teter Timothy S.") == "Timothy S. Teter"
    assert _title_name("BlackRock Inc.") == "BlackRock Inc."
    assert _title_name("Madonna") == "Madonna"
    assert parse_amount_range("$1,001 - $15,000") == (1001, 15000)
    assert parse_amount_range("Over $50,000,000") == (50_000_000, None)
    assert parse_amount_range("--") == (None, None)


# ---------------------------------------------------------------- House

def test_house_index(fixture_text):
    filings = parse_index(fixture_text("house_index.xml").encode(), 2026)
    assert {f.doc_id for f in filings} == {"20033738", "20034201", "9115811"}  # PTRs only
    f = next(f for f in filings if f.doc_id == "20034201")
    assert f.name == "Mark Alford" and f.state_district == "MO04"
    assert f.url.endswith("/ptr-pdfs/2026/20034201.pdf")


def test_house_ptr_bonds_with_wrapped_amount(fixture_text):
    filing = HouseFiling("20033738", "Zoe Lofgren", "CA18", date(2026, 1, 6), 2026)
    trades = parse_ptr_text(fixture_text("house_ptr_20033738.txt"), filing)
    assert len(trades) == 2
    a, b = trades
    assert a.role == "Joint" and a.tx_type == "sell" and a.tx_date == date(2025, 12, 11)
    assert a.ticker is None and a.asset_name.startswith("California State Public Works Board")
    assert (a.amount_low, a.amount_high) == (1001, 15000)
    # "$100,001 -" on the record line, "$250,000" at the end of the next line
    assert (b.amount_low, b.amount_high) == (100001, 250000)
    assert b.asset_name == "Lynwood Unified School District GO Bonds"
    assert b.state == "CA" and b.filed_date == date(2026, 1, 6)


def test_house_ptr_stocks(fixture_text):
    filing = HouseFiling("20034201", "Mark Alford", "MO04", date(2026, 3, 20), 2026)
    trades = parse_ptr_text(fixture_text("house_ptr_20034201.txt"), filing)
    tickers = [t.ticker for t in trades]
    assert tickers[:5] == ["AMZN", "AAPL", "T", "BRK.B", "DIA"]
    assert all(t.tx_type == "sell" and t.tx_code == "S (partial)" for t in trades)
    assert len({t.source_id for t in trades}) == len(trades)


def test_extract_ticker():
    assert extract_ticker("Alphabet Inc. - Class A Common Stock (GOOGL) [ST]") == "GOOGL"
    assert extract_ticker("Berkshire Hathaway Inc. New Common Stock (BRK/B)") == "BRK.B"
    assert extract_ticker("ETF Trust NYSEARCA: DIA [OT]") == "DIA"
    assert extract_ticker("U.S. Treasury Note") is None


# ---------------------------------------------------------------- Senate

def test_senate_search_rows():
    rows = [["Jane", "Doe", "Doe, Jane (Senator)",
             '<a href="/search/view/ptr/abc-123/" target="_blank">Periodic Transaction Report</a>',
             "10/20/2026"],
            ["John", "Roe", "Roe, John (Senator)",
             '<a href="/search/view/paper/def-456/">Paper</a>', "10/21/2026"]]
    a, b = parse_search_rows(rows)
    assert a.name == "Jane Doe" and a.report_id == "abc-123" and not a.is_paper
    assert a.filed == date(2026, 10, 20)
    assert b.is_paper


def test_senate_ptr_table(fixture_text):
    filing = SenateFiling("abc-123", "Jane Doe", "", date(2026, 10, 20), "/search/view/ptr/abc-123/")
    trades = parse_ptr_html(fixture_text("senate_ptr.html"), filing)
    assert [(t.ticker, t.tx_type, t.role) for t in trades] == [
        ("NVDA", "buy", "Spouse"), ("XOM", "sell", "Self"), (None, "buy", "Joint"),
        ("LMT", "sell", "Self")]
    assert trades[0].tx_date == date(2026, 10, 2)
    assert (trades[0].amount_low, trades[0].amount_high) == (15001, 50000)
    assert (trades[3].amount_low, trades[3].amount_high) == (50_000_000, None)


# ---------------------------------------------------------------- Finnhub

def test_finnhub_dedupes_and_caps_per_day():
    base = 1_790_000_000
    items = [{"id": i, "datetime": base + i * 60, "headline": f"Story {i % 5}",
              "category": "company"} for i in range(10)]
    events = to_events("AAPL", items, per_day=3)
    assert len(events) == 3
    assert len({e.headline for e in events}) == 3
