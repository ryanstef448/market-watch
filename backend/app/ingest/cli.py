"""Command line entry point for ingestion.

    python -m app.ingest.cli backfill --days 180 [--tickers AAPL,NVDA]
    python -m app.ingest.cli daily
    python -m app.ingest.cli job house --days 60
"""
from __future__ import annotations

import argparse
import logging

from ..db import SessionLocal, init_db
from . import service

JOBS = {
    "tickers": lambda db, a: service.job_tickers(db),
    "sec": lambda db, a: service.job_sec(db, a.days, a.tickers),
    "news": lambda db, a: service.job_news(db, a.days, a.tickers),
    "house": lambda db, a: service.job_house(db, a.days, a.max_filings),
    "senate": lambda db, a: service.job_senate(db, a.days, a.max_filings),
    "prices": lambda db, a: service.job_prices(db, a.days),
    "analytics": lambda db, a: service.job_analytics(db),
}


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(prog="python -m app.ingest.cli")
    ap.add_argument("command", choices=["backfill", "daily", "job"])
    ap.add_argument("job", nargs="?", choices=sorted(JOBS))
    ap.add_argument("--days", type=int, default=None)
    ap.add_argument("--tickers", type=lambda s: [t.strip().upper() for t in s.split(",") if t])
    ap.add_argument("--max-filings", type=int, default=400)
    ap.add_argument("-v", "--verbose", action="store_true")
    a = ap.parse_args(argv)
    logging.basicConfig(level=logging.DEBUG if a.verbose else logging.INFO,
                        format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)

    init_db()
    with SessionLocal() as db:
        if a.command == "job":
            if not a.job:
                ap.error("job needs a name: " + ", ".join(sorted(JOBS)))
            a.days = a.days or 30
            print(service.run_job(db, a.job, lambda: JOBS[a.job](db, a)))
            return
        days = a.days or (180 if a.command == "backfill" else 7)
        for line in service.daily(db, days, a.tickers):
            print(line)


if __name__ == "__main__":
    main()
