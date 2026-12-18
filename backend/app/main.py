"""FastAPI application: `uvicorn app.main:app --reload --port 8000`."""
import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from . import config
from .api import events, insiders, people, tickers
from .db import get_db, init_db
from .models import Event, IngestRun, InsiderTrade, Price

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

# In production the built frontend is served from here (see Dockerfile).
STATIC_DIR = Path(__file__).resolve().parents[1] / "static"


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    sched = None
    if config.ENABLE_SCHEDULER:
        from .ingest.jobs import start_scheduler

        sched = start_scheduler()
    yield
    if sched:
        sched.shutdown(wait=False)


app = FastAPI(title="Market Watch API", version="0.1.0", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=config.CORS_ORIGINS, allow_methods=["GET"],
                   allow_headers=["*"])

for r in (events.router, insiders.router, people.router, tickers.router):
    app.include_router(r)


@app.get("/api/health")
def health():
    return {"ok": True}


@app.get("/api/status")
def status(db: Session = Depends(get_db)):
    last_runs = db.scalars(select(IngestRun).order_by(IngestRun.started_at.desc()).limit(14)).all()
    return {
        "counts": {
            "events": db.scalar(select(func.count(Event.id))),
            "trades": db.scalar(select(func.count(InsiderTrade.id))),
            "tickers_with_prices": db.scalar(select(func.count(func.distinct(Price.ticker)))),
        },
        "last_price_date": (d.isoformat() if (d := db.scalar(select(func.max(Price.date)))) else None),
        "runs": [{"job": r.job, "status": r.status, "detail": r.detail,
                  "started_at": r.started_at.isoformat(),
                  "finished_at": r.finished_at.isoformat() if r.finished_at else None}
                 for r in last_runs],
    }


if STATIC_DIR.exists():
    app.mount("/assets", StaticFiles(directory=STATIC_DIR / "assets"), name="assets")

    @app.get("/{path:path}", include_in_schema=False)
    def spa(path: str):
        f = STATIC_DIR / path
        return FileResponse(f if path and f.is_file() else STATIC_DIR / "index.html")
