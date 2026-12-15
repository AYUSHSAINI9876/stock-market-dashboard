"""Portfolio Manager: positions and server-side P&L."""
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..errors import NotFoundError
from ..models import Position
from .market_data import MarketDataService, ProviderError, SymbolNotFoundError
from .watchlist import ensure_ticker, verify_symbol

_CENT = Decimal("0.01")


def _money(value: Decimal) -> float:
    return float(value.quantize(_CENT))


def position_metrics(quantity: Decimal, entry_price: Decimal, current_price: Decimal | None) -> dict:
    """Pure P&L math, kept separate so it is trivially unit-testable."""
    cost = quantity * entry_price
    if current_price is None:
        return {"cost_basis": _money(cost), "market_value": None, "pnl": None, "pnl_percent": None}
    value = quantity * current_price
    pnl = value - cost
    return {
        "cost_basis": _money(cost),
        "market_value": _money(value),
        "pnl": _money(pnl),
        "pnl_percent": _money(pnl / cost * 100) if cost else 0.0,
    }


def add_position(db: Session, market: MarketDataService, symbol: str, quantity: Decimal, entry_price: Decimal) -> Position:
    verify_symbol(market, symbol)
    ensure_ticker(db, symbol)
    position = Position(symbol=symbol, quantity=quantity, entry_price=entry_price)
    db.add(position)
    db.commit()
    db.refresh(position)
    return position


def delete_position(db: Session, position_id: int) -> None:
    position = db.get(Position, position_id)
    if position is None:
        raise NotFoundError(f"Position {position_id} not found")
    db.delete(position)
    db.commit()


def portfolio_summary(db: Session, market: MarketDataService) -> dict:
    positions = db.scalars(select(Position).order_by(Position.opened_at, Position.id)).all()
    rows, total_cost, total_value = [], Decimal(0), Decimal(0)
    for p in positions:
        qty, entry = Decimal(p.quantity), Decimal(p.entry_price)
        try:
            current = Decimal(str(market.get_quote(p.symbol)["price"]))
        except (ProviderError, SymbolNotFoundError):
            current = None
        metrics = position_metrics(qty, entry, current)
        total_cost += qty * entry
        # an unpriced position is valued at cost so it doesn't distort total P&L
        total_value += qty * (current if current is not None else entry)
        rows.append({
            "id": p.id, "symbol": p.symbol, "quantity": float(qty), "entry_price": float(entry),
            "current_price": float(current) if current is not None else None,
            "opened_at": p.opened_at, **metrics,
        })
    total_pnl = total_value - total_cost
    return {
        "positions": rows,
        "total_cost": _money(total_cost),
        "total_value": _money(total_value),
        "total_pnl": _money(total_pnl),
        "total_pnl_percent": _money(total_pnl / total_cost * 100) if total_cost else 0.0,
    }
