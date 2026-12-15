"""Request/response contracts. All input validation lives here (server-side)."""
import re
from datetime import datetime
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict, Field

_SYMBOL_RE = re.compile(r"^[A-Z][A-Z0-9.\-]{0,11}$")


def normalize_symbol(raw: str) -> str:
    symbol = (raw or "").strip().upper()
    if not _SYMBOL_RE.match(symbol):
        raise ValueError(f"'{raw}' is not a valid ticker symbol (1-12 chars: letters, digits, '.', '-')")
    return symbol


Symbol = Annotated[str, AfterValidator(normalize_symbol)]
Money = Annotated[Decimal, Field(gt=0, le=Decimal("10000000"), max_digits=18, decimal_places=4)]


# ------------------------------------------------------------------ requests

class WatchlistAdd(BaseModel):
    symbol: Symbol


class PositionCreate(BaseModel):
    symbol: Symbol
    quantity: Annotated[Decimal, Field(gt=0, le=Decimal("1000000000"), max_digits=18, decimal_places=4)]
    entry_price: Money


class AlertCreate(BaseModel):
    symbol: Symbol
    condition: Literal["above", "below"]
    target_price: Money


# ------------------------------------------------------------------ responses

class Quote(BaseModel):
    symbol: str
    price: float
    prev_close: float
    change: float
    change_percent: float
    open: float | None = None
    high: float | None = None
    low: float | None = None
    volume: int | None = None
    timestamp: int
    source: str


class ScoredHeadline(BaseModel):
    headline: str
    score: int


class Sentiment(BaseModel):
    symbol: str
    label: Literal["Bullish", "Bearish"]
    score: float
    bullish_headlines: int
    bearish_headlines: int
    headlines: list[ScoredHeadline]
    source: str


class WatchlistItem(BaseModel):
    symbol: str
    quote: Quote | None = None
    sentiment: Sentiment | None = None
    error: str | None = None


class Candle(BaseModel):
    time: str
    open: float
    high: float
    low: float
    close: float
    volume: int


class LinePoint(BaseModel):
    time: str
    value: float


class PeriodStats(BaseModel):
    high: float | None
    low: float | None
    return_percent: float | None


class CandleResponse(BaseModel):
    symbol: str
    source: str
    candles: list[Candle]
    sma20: list[LinePoint]
    sma50: list[LinePoint]
    stats: PeriodStats


class PositionOut(BaseModel):
    id: int
    symbol: str
    quantity: float
    entry_price: float
    current_price: float | None
    cost_basis: float
    market_value: float | None
    pnl: float | None
    pnl_percent: float | None
    opened_at: datetime | None


class PortfolioSummary(BaseModel):
    positions: list[PositionOut]
    total_cost: float
    total_value: float
    total_pnl: float
    total_pnl_percent: float


class AlertOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    symbol: str
    condition: Literal["above", "below"]
    target_price: float
    is_active: bool
    triggered_at: datetime | None
    triggered_price: float | None
    created_at: datetime | None
    current_price: float | None = None
    distance_percent: float | None = None


class AlertNotification(BaseModel):
    alert_id: int
    symbol: str
    condition: Literal["above", "below"]
    target_price: float
    triggered_price: float
    triggered_at: datetime
    message: str
