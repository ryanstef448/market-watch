# Market Watch

A stock market analysis web app with two parts:

1. **Event tracker.** SEC 8-K filings and company news, each shown with how the stock moved in the next
   session and over the following week, both raw and relative to the S&P 500 (SPY). Events are scored by
   how unusual the move was compared with the stock's normal daily swings.
2. **Insider tracker.** Trades by corporate insiders (SEC Form 4) and members of Congress (House and Senate
   Periodic Transaction Reports), with how long each trade took to be disclosed, how the stock did in the
   30 days after it, cluster buying signals, and per-person track records.

All data comes from free public sources. Executive-branch disclosures (OGE Form 278-T) are planned next.

## Stack

- **Backend:** Python 3.12, FastAPI, SQLAlchemy (SQLite by default), pandas, APScheduler
- **Frontend:** React 19, Vite, React Router, TanStack Query, TradingView Lightweight Charts
- **Tests:** pytest (parsers run against saved real filings, no network needed), Vitest + Testing Library

## Data sources

| Data | Source | Notes |
|---|---|---|
| Company events | SEC EDGAR 8-K filings (submissions API) | Item codes are mapped to event types (2.02 earnings, 5.02 leadership change, …) |
| Corporate insider trades | SEC EDGAR Form 4 XML | Open-market buys/sales are separated from grants, exercises and tax withholding |
| News | Finnhub company news (free key) | Optional |
| House trades | House Clerk disclosure index + PTR PDFs, parsed with pdfplumber | Scanned paper filings are listed as unreadable, with a link |
| Senate trades | Senate eFD electronic PTRs | Off until you accept the site's terms (see below) |
| Prices | yfinance (daily, split-adjusted) | Unofficial Yahoo Finance access, best effort |

## Run it locally

```bash
cp .env.example .env            # then set SEC_USER_AGENT (your name + email, required by the SEC)

# Backend
cd backend
python -m venv .venv
.venv/Scripts/activate          # Windows; macOS/Linux: source .venv/bin/activate
pip install -e ".[dev]"
python -m app.ingest.cli backfill --days 180   # first load: a few minutes
uvicorn app.main:app --reload --port 8000

# Frontend (second terminal)
cd frontend
npm install
npm run dev                     # http://localhost:5173
```

Ingest commands:

```bash
python -m app.ingest.cli daily                         # last 7 days of everything
python -m app.ingest.cli backfill --days 365 --tickers AAPL,NVDA
python -m app.ingest.cli job house --days 60 --max-filings 200
python -m app.ingest.cli job analytics                 # recompute moves and performance
```

Jobs are idempotent: each row is keyed by its source (SEC accession number, PTR document id, news id), so
re-running never creates duplicates. Every run is logged in the `ingest_runs` table and shown at `/api/status`.

### Senate data

Searching the Senate's eFD site requires accepting its terms of use, which restrict how the data may be
used. Read them at <https://efdsearch.senate.gov/search/home/>; if you accept, set
`SENATE_EFD_ACCEPT_TERMS=true` in `.env`. Until then the Senate job is skipped.

## How the numbers are computed

- **Reaction day.** The first session whose close could reflect the event: the same day if published before
  4:00 pm ET, otherwise the next session. Event times are stored in US/Eastern.
- **1d / 5d move.** From the close before the reaction day to the reaction-day close, and to the close
  four sessions later.
- **vs market.** The same window's SPY return is subtracted (a market-adjusted event study).
- **Unusualness (×).** The absolute market-adjusted 1-day move divided by the standard deviation of the
  stock's market-adjusted daily returns over the previous 60 sessions.
- **30 days later.** Stock return minus SPY return from the trade date (or the disclosure date) to 30
  calendar days later. A person's **edge** averages this with the sign flipped for sales.
- **Disclosure lag.** Form 4 is due within 2 business days; Congress has 45 calendar days.
- **Buying together.** Three or more different people buying the same stock within 14 days.

## Tests

```bash
cd backend && pytest
cd frontend && npm test
```

## Deploy

The `Dockerfile` builds the frontend and serves it from FastAPI in one container, with the scheduler on and
the SQLite database on a `/data` volume:

```bash
docker compose up --build       # http://localhost:8000
```

On Render or Fly.io, deploy the Dockerfile, attach a persistent disk at `/data`, and set the variables from
`.env.example`.

## Limits

- Prices come from Yahoo Finance through yfinance, which is unofficial and can contain bad prints.
- Congress reports dollar ranges, so values are range midpoints.
- Some House filers omit tickers (for example funds and bonds); those trades are kept without one.
- Holidays are not excluded from business-day counts.
