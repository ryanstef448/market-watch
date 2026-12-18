"""ORM models."""
from datetime import date, datetime

from sqlalchemy import (
    Date,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .db import Base


class Ticker(Base):
    __tablename__ = "tickers"

    symbol: Mapped[str] = mapped_column(String(16), primary_key=True)
    cik: Mapped[int | None] = mapped_column(Integer, index=True)
    name: Mapped[str | None] = mapped_column(String(200))


class Price(Base):
    __tablename__ = "prices"

    ticker: Mapped[str] = mapped_column(String(16), primary_key=True)
    date: Mapped[date] = mapped_column(Date, primary_key=True)
    open: Mapped[float | None] = mapped_column(Float)
    high: Mapped[float | None] = mapped_column(Float)
    low: Mapped[float | None] = mapped_column(Float)
    close: Mapped[float] = mapped_column(Float)
    volume: Mapped[float | None] = mapped_column(Float)


class Event(Base):
    """A company event (8-K filing or news headline) with the price move around it."""

    __tablename__ = "events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    source_id: Mapped[str] = mapped_column(String(200), unique=True)  # accession no. / news id
    ticker: Mapped[str] = mapped_column(String(16), index=True)
    source: Mapped[str] = mapped_column(String(16))  # 8k | news
    type: Mapped[str] = mapped_column(String(64))  # earnings, exec_change, ...
    headline: Mapped[str] = mapped_column(Text)
    summary: Mapped[str | None] = mapped_column(Text)
    url: Mapped[str | None] = mapped_column(Text)
    occurred_at: Mapped[datetime] = mapped_column(DateTime, index=True)
    # Price move (decimal fractions, e.g. 0.031 = +3.1%)
    ret_pre: Mapped[float | None] = mapped_column(Float)  # close[-1] -> close[0]
    ret_d1: Mapped[float | None] = mapped_column(Float)  # close[0] -> close[+1]
    ret_d5: Mapped[float | None] = mapped_column(Float)  # close[0] -> close[+5]
    abn_d1: Mapped[float | None] = mapped_column(Float)  # ret_d1 minus benchmark
    abn_d5: Mapped[float | None] = mapped_column(Float)
    impact: Mapped[float | None] = mapped_column(Float, index=True)  # |abn_d1| / trailing vol


class Person(Base):
    """A corporate insider (identified by SEC CIK) or a government official."""

    __tablename__ = "people"
    __table_args__ = (UniqueConstraint("kind", "key", name="uq_person_kind_key"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    kind: Mapped[str] = mapped_column(String(16))  # insider | official
    key: Mapped[str] = mapped_column(String(200))  # CIK for insiders, chamber:name for officials
    name: Mapped[str] = mapped_column(String(200), index=True)
    chamber: Mapped[str | None] = mapped_column(String(16))  # house | senate | exec
    party: Mapped[str | None] = mapped_column(String(32))
    state: Mapped[str | None] = mapped_column(String(8))
    cik: Mapped[int | None] = mapped_column(Integer)

    trades: Mapped[list["InsiderTrade"]] = relationship(back_populates="person")


class InsiderTrade(Base):
    __tablename__ = "insider_trades"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    source_id: Mapped[str] = mapped_column(String(200), unique=True)
    person_id: Mapped[int] = mapped_column(ForeignKey("people.id"), index=True)
    ticker: Mapped[str | None] = mapped_column(String(16), index=True)
    asset_name: Mapped[str | None] = mapped_column(Text)
    chamber: Mapped[str] = mapped_column(String(16), index=True)  # corp | house | senate | exec
    role: Mapped[str | None] = mapped_column(String(200))  # e.g. "CEO", "Director", "Spouse"
    tx_type: Mapped[str] = mapped_column(String(16), index=True)  # buy | sell | exchange | other
    tx_code: Mapped[str | None] = mapped_column(String(8))  # raw SEC/PTR code
    tx_date: Mapped[date | None] = mapped_column(Date, index=True)
    filed_date: Mapped[date | None] = mapped_column(Date)
    shares: Mapped[float | None] = mapped_column(Float)
    price: Mapped[float | None] = mapped_column(Float)
    amount_low: Mapped[float | None] = mapped_column(Float)
    amount_high: Mapped[float | None] = mapped_column(Float)
    source_url: Mapped[str | None] = mapped_column(Text)
    parse_status: Mapped[str] = mapped_column(String(16), default="ok")  # ok | partial
    # Performance after the trade (and after the public disclosure) vs the benchmark
    abn_tx_30: Mapped[float | None] = mapped_column(Float)
    abn_filed_30: Mapped[float | None] = mapped_column(Float)

    person: Mapped[Person] = relationship(back_populates="trades")


class UnparsedFiling(Base):
    """Congress filings we could not parse (e.g. scanned paper PTRs), kept so the UI can link them."""

    __tablename__ = "unparsed_filings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    source_id: Mapped[str] = mapped_column(String(200), unique=True)
    chamber: Mapped[str] = mapped_column(String(16))
    person_name: Mapped[str] = mapped_column(String(200))
    filed_date: Mapped[date | None] = mapped_column(Date)
    url: Mapped[str] = mapped_column(Text)
    reason: Mapped[str] = mapped_column(String(200))


class IngestRun(Base):
    __tablename__ = "ingest_runs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    job: Mapped[str] = mapped_column(String(64))
    started_at: Mapped[datetime] = mapped_column(DateTime)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime)
    status: Mapped[str] = mapped_column(String(16))
    detail: Mapped[str | None] = mapped_column(Text)
