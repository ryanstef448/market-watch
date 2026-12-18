# CLAUDE.md

Guidance for Claude Code when working in this repository.

## Overview

Market Watch: company events with the price moves around them, plus trades by corporate insiders and
members of Congress. Two independent packages:

- `backend/`: FastAPI + SQLAlchemy 2 (SQLite), Python 3.12, its own venv in `backend/.venv`. Port 8000.
- `frontend/`: React 19 + Vite + React Router 7 + TanStack Query + lightweight-charts v5. Port 5173.
  The Vite dev server proxies `/api` to port 8000. The client only ever calls relative `/api/...` URLs.

## Commands

```bash
cd backend && .venv/Scripts/python -m pytest -q              # backend tests (in-memory SQLite, no network)
cd backend && .venv/Scripts/python -m uvicorn app.main:app --reload --port 8000
cd backend && .venv/Scripts/python -m app.ingest.cli daily   # or: backfill --days N, job <name>
cd frontend && npx vitest run                                # frontend tests
cd frontend && npm run dev / npm run build
```

## Architecture

**Providers → ingest → analytics → API.** `app/providers/*` fetch and parse one source each and return plain
records (`EventRecord`, `TradeRecord`, `UnparsedRecord` in `providers/base.py`). They never touch the
database. `app/ingest/service.py` stores records idempotently: every row has a unique `source_id`
(`8k:<accession>`, `f4:<accession>:<row>`, `house:<docid>:<row>`, `senate:<uuid>:<row>`, `news:<id>`),
and `known_filing_ids()` skips filings already processed. `app/analytics/returns.py` holds pure functions
on pandas Series (tested with hand-computed numbers); `compute_event_moves` and
`compute_trade_performance` write the results onto rows. Routers in `app/api/` serialize with
`api/serialize.py`.

**Time.** Event `occurred_at` is naive **US/Eastern** (`to_eastern_naive` in `providers/base.py`). The SEC
`acceptanceDateTime` and Finnhub timestamps are UTC. The 16:00 close rule in `reaction_day_index` depends on
this. The frontend parses ISO strings by hand (`lib/format.js`) so the browser time zone never shifts dates.

**Parsers are fixture-tested** against real saved filings in `backend/tests/fixtures/` (House PTR text,
Form 4 XML). House PTR PDFs: pdfplumber text has null-padded labels (`F\x00\x00 S\x00: New`), asset names
that wrap onto following lines, and amount ranges split across lines (`$100,001 -` / `... $250,000`).
Paper filings have no text and become `UnparsedFiling` rows. The Senate fixture is synthetic (the live site
was not fetched while building this), so check `parse_ptr_html` against a real page when enabling Senate.

**SEC access** needs `SEC_USER_AGENT` (name + email) and ≤10 requests/s (`PoliteClient` enforces an
interval). Never hard-code a personal email. **Senate eFD** requires accepting terms of use; the provider
refuses to run unless `SENATE_EFD_ACCEPT_TERMS=true`.

**Schema changes:** there are no migrations; `init_db()` runs `create_all`. Adding a column to an existing
SQLite file needs a manual `ALTER TABLE` (or delete `backend/market_watch.db` in development).

**Frontend.** Pages in `src/pages`, page state in URL search params. `MoveBar` draws the diverging move bars,
`TradesTable` renders the trade tables (`LagBar` counts business days for Form 4 and calendar days for Congress),
`PriceChart.buildMarkers` snaps marker dates to trading sessions and merges same-day markers. Tests mock
`fetch` per URL, and `setupTests.js` stubs `lightweight-charts` (jsdom has no canvas). Styles: one file,
`src/styles.css`. The design uses Public Sans only, blue for gains and orange for losses (never green/red),
sentence-case labels, and no all-caps or monospace labels.
