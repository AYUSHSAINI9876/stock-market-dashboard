"""Application settings, read once from the environment (and an optional .env file)."""
import os
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]


def _load_dotenv() -> None:
    """Minimal .env loader so the app has no extra dependency for config."""
    env_file = PROJECT_ROOT / ".env"
    if not env_file.exists():
        return
    for raw in env_file.read_text().splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        value = value.strip().strip('"').strip("'")
        if value:
            os.environ.setdefault(key.strip(), value)


_load_dotenv()


def _bool(name: str, default: bool) -> bool:
    return os.getenv(name, str(default)).strip().lower() in {"1", "true", "yes", "on"}


class Settings:
    database_url: str = os.getenv("DATABASE_URL", f"sqlite:///{PROJECT_ROOT / 'stock_dashboard.db'}")

    finnhub_api_key: str = os.getenv("FINNHUB_API_KEY", "")
    alpha_vantage_api_key: str = os.getenv("ALPHA_VANTAGE_API_KEY", "")
    allow_mock_fallback: bool = _bool("ALLOW_MOCK_FALLBACK", True)

    quote_cache_ttl: int = int(os.getenv("QUOTE_CACHE_TTL", "15"))
    history_cache_ttl: int = int(os.getenv("HISTORY_CACHE_TTL", "3600"))
    news_cache_ttl: int = int(os.getenv("NEWS_CACHE_TTL", "600"))

    alert_check_interval: int = int(os.getenv("ALERT_CHECK_INTERVAL", "20"))

    default_watchlist: list[str] = [
        s.strip().upper()
        for s in os.getenv("DEFAULT_WATCHLIST", "AAPL,MSFT,NVDA,TSLA,AMZN").split(",")
        if s.strip()
    ]

    frontend_dir: Path = PROJECT_ROOT / "frontend"


settings = Settings()
