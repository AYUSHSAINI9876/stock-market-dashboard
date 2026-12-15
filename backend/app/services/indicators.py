"""Technical indicators computed server-side and shipped to the chart as overlay lines."""


def sma(candles: list[dict], window: int) -> list[dict]:
    """Simple moving average of closes as [{time, value}], starting once the window is full."""
    out, running = [], 0.0
    for i, c in enumerate(candles):
        running += c["close"]
        if i >= window:
            running -= candles[i - window]["close"]
        if i >= window - 1:
            out.append({"time": c["time"], "value": round(running / window, 4)})
    return out


def period_stats(candles: list[dict]) -> dict:
    if not candles:
        return {"high": None, "low": None, "return_percent": None}
    first_open, last_close = candles[0]["open"], candles[-1]["close"]
    return {
        "high": max(c["high"] for c in candles),
        "low": min(c["low"] for c in candles),
        "return_percent": round((last_close - first_open) / first_open * 100, 2) if first_open else None,
    }
