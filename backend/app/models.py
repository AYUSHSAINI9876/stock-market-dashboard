"""ORM models. Mirrors backend/schema.sql (the canonical PostgreSQL DDL).

tickers   - master list of symbols; `in_watchlist` drives the sidebar
positions - portfolio holdings: quantity + entry price per lot
alerts    - user-defined price thresholds ("above"/"below" a target)
"""
from datetime import datetime
from decimal import Decimal

from sqlalchemy import Boolean, CheckConstraint, DateTime, ForeignKey, Integer, Numeric, String, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .database import Base

PRICE = Numeric(18, 4)


class Ticker(Base):
    __tablename__ = "tickers"

    symbol: Mapped[str] = mapped_column(String(12), primary_key=True)
    name: Mapped[str | None] = mapped_column(String(120), nullable=True)
    in_watchlist: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    positions: Mapped[list["Position"]] = relationship(back_populates="ticker", cascade="all, delete-orphan")
    alerts: Mapped[list["Alert"]] = relationship(back_populates="ticker", cascade="all, delete-orphan")


class Position(Base):
    __tablename__ = "positions"
    __table_args__ = (
        CheckConstraint("quantity > 0", name="ck_positions_quantity_positive"),
        CheckConstraint("entry_price > 0", name="ck_positions_entry_price_positive"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    symbol: Mapped[str] = mapped_column(ForeignKey("tickers.symbol", ondelete="CASCADE"), index=True)
    quantity: Mapped[Decimal] = mapped_column(PRICE, nullable=False)
    entry_price: Mapped[Decimal] = mapped_column(PRICE, nullable=False)
    opened_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    ticker: Mapped[Ticker] = relationship(back_populates="positions")


class Alert(Base):
    __tablename__ = "alerts"
    __table_args__ = (
        CheckConstraint("condition IN ('above', 'below')", name="ck_alerts_condition"),
        CheckConstraint("target_price > 0", name="ck_alerts_target_positive"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    symbol: Mapped[str] = mapped_column(ForeignKey("tickers.symbol", ondelete="CASCADE"), index=True)
    condition: Mapped[str] = mapped_column(String(5), nullable=False)
    target_price: Mapped[Decimal] = mapped_column(PRICE, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    triggered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    triggered_price: Mapped[Decimal | None] = mapped_column(PRICE, nullable=True)
    # set once the "alert fired" notification has been delivered to the UI
    notified: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    ticker: Mapped[Ticker] = relationship(back_populates="alerts")
