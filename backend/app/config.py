"""Settings loaded from environment variables (and an optional .env file)."""
import os
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[2]  # market-watch/
load_dotenv(ROOT / ".env")
load_dotenv(Path(__file__).resolve().parents[1] / ".env")


def _bool(name: str, default: bool = False) -> bool:
    return os.getenv(name, str(default)).strip().lower() in {"1", "true", "yes", "on"}


DATABASE_URL = os.getenv(
    "DATABASE_URL",
    f"sqlite:///{(Path(__file__).resolve().parents[1] / 'market_watch.db').as_posix()}",
)

# The SEC requires a descriptive User-Agent with contact details for EDGAR requests.
# https://www.sec.gov/os/accessing-edgar-data
SEC_USER_AGENT = os.getenv("SEC_USER_AGENT", "")
FINNHUB_KEY = os.getenv("FINNHUB_KEY", "")

# Tickers ingested by default (comma separated). Congress trades add more tickers as they are found.
WATCHLIST = [
    t.strip().upper()
    for t in os.getenv(
        "WATCHLIST", "AAPL,MSFT,NVDA,AMZN,GOOGL,META,TSLA,JPM,XOM,LMT,UNH,PFE"
    ).split(",")
    if t.strip()
]
BENCHMARK = os.getenv("BENCHMARK", "SPY")

ENABLE_SCHEDULER = _bool("ENABLE_SCHEDULER", False)
CORS_ORIGINS = [o.strip() for o in os.getenv("CORS_ORIGINS", "http://localhost:5173").split(",")]
