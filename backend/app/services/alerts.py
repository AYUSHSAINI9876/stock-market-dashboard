"""Price-target alerts: creation rules, listing and evaluation (run by a background worker)."""
import logging
from datetime import datetime, timezone
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..errors import BusinessRuleError, NotFoundError
from ..models import Alert
from .market_data import MarketDataService, ProviderError, SymbolNotFoundError
from .watchlist import ensure_ticker, verify_symbol

log = logging.getLogger(__name__)


def is_triggered(condition: str, target: float, price: float) -> bool:
    return price >= target if condition == "above" else price <= target


def create_alert(db: Session, market: MarketDataService, symbol: str, condition: str, target: Decimal) -> Alert:
    price = verify_symbol(market, symbol)["price"]
    # Business rule: an alert that would fire immediately is almost certainly a typo.
    if is_triggered(condition, float(target), price):
        raise BusinessRuleError(
            f"{symbol} is already at {price:.2f}; a '{condition}' alert needs a target {condition} the current price"
        )
    ensure_ticker(db, symbol)
    alert = Alert(symbol=symbol, condition=condition, target_price=target, is_active=True)
    db.add(alert)
    db.commit()
    db.refresh(alert)
    return alert


def delete_alert(db: Session, alert_id: int) -> None:
    alert = db.get(Alert, alert_id)
    if alert is None:
        raise NotFoundError(f"Alert {alert_id} not found")
    db.delete(alert)
    db.commit()


def evaluate_alerts(db: Session, market: MarketDataService) -> list[Alert]:
    """Fire every active alert whose condition is met by the current price."""
    fired = []
    for alert in db.scalars(select(Alert).where(Alert.is_active)).all():
        try:
            price = market.get_quote(alert.symbol)["price"]
        except (ProviderError, SymbolNotFoundError):
            continue
        if is_triggered(alert.condition, float(alert.target_price), price):
            alert.is_active = False
            alert.triggered_at = datetime.now(timezone.utc)
            alert.triggered_price = Decimal(str(price))
            fired.append(alert)
            log.info("ALERT %s %s %s fired at %s", alert.symbol, alert.condition, alert.target_price, price)
    if fired:
        db.commit()
    return fired


def pull_notifications(db: Session, market: MarketDataService) -> list[dict]:
    """Fired alerts not yet delivered to the UI. Marks them delivered, so each
    alert notifies exactly once even across page reloads or several tabs."""
    evaluate_alerts(db, market)
    pending = db.scalars(
        select(Alert)
        .where(Alert.is_active.is_(False), Alert.triggered_at.is_not(None), Alert.notified.is_(False))
        .order_by(Alert.triggered_at, Alert.id)
    ).all()
    out = []
    for alert in pending:
        alert.notified = True
        verb = "rose above" if alert.condition == "above" else "dropped below"
        out.append({
            "alert_id": alert.id, "symbol": alert.symbol, "condition": alert.condition,
            "target_price": float(alert.target_price), "triggered_price": float(alert.triggered_price),
            "triggered_at": alert.triggered_at,
            "message": f"{alert.symbol} {verb} ${float(alert.target_price):,.2f} "
                       f"(triggered at ${float(alert.triggered_price):,.2f})",
        })
    if pending:
        db.commit()
    return out


def list_alerts(db: Session, market: MarketDataService) -> list[dict]:
    evaluate_alerts(db, market)  # never show a stale "active" state
    out = []
    for alert in db.scalars(select(Alert).order_by(Alert.is_active.desc(), Alert.created_at.desc(), Alert.id.desc())).all():
        row = {
            "id": alert.id, "symbol": alert.symbol, "condition": alert.condition,
            "target_price": float(alert.target_price), "is_active": alert.is_active,
            "triggered_at": alert.triggered_at,
            "triggered_price": float(alert.triggered_price) if alert.triggered_price is not None else None,
            "created_at": alert.created_at, "current_price": None, "distance_percent": None,
        }
        try:
            price = market.get_quote(alert.symbol)["price"]
            row["current_price"] = price
            # how far price must still move to hit the target
            row["distance_percent"] = round((float(alert.target_price) - price) / price * 100, 2)
        except (ProviderError, SymbolNotFoundError):
            pass
        out.append(row)
    return out
