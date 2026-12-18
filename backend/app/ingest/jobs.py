"""In-process scheduler (enabled with ENABLE_SCHEDULER=true).

Runs the daily ingest at 18:30 US/Eastern on weekdays (after the close, when the day's
filings and prices are in) and a lighter SEC + news refresh every 2 hours during the day.
"""
from __future__ import annotations

import logging

from apscheduler.schedulers.background import BackgroundScheduler

from ..db import SessionLocal
from . import service

log = logging.getLogger(__name__)


def _daily():
    with SessionLocal() as db:
        service.daily(db, days=7)


def _intraday():
    with SessionLocal() as db:
        service.run_job(db, "sec", lambda: service.job_sec(db, 2))
        service.run_job(db, "news", lambda: service.job_news(db, 2))
        service.run_job(db, "analytics", lambda: service.job_analytics(db))


def start_scheduler() -> BackgroundScheduler:
    sched = BackgroundScheduler(timezone="America/New_York")
    sched.add_job(_daily, "cron", day_of_week="mon-fri", hour=18, minute=30, id="daily",
                  max_instances=1, coalesce=True)
    sched.add_job(_intraday, "cron", day_of_week="mon-fri", hour="8-16/2", minute=5,
                  id="intraday", max_instances=1, coalesce=True)
    sched.start()
    log.info("scheduler started")
    return sched
