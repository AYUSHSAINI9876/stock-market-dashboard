"""The "Vibe Check": dummy lexicon-based sentiment over the latest news headlines.

Each headline scores +1 per bullish word and -1 per bearish word; a negator
("not", "no", ...) directly before a word flips its sign. The ticker's score is
net / gross, normalised to [-1, 1]; >= 0 is "Bullish", < 0 is "Bearish".
Deliberately simple (the brief asks for a dummy analysis) but deterministic,
explainable and swappable for a real model behind the same function signature.
"""
import re

from .market_data import MarketDataService

BULLISH_TERMS = {
    "beat", "beats", "boost", "boosts", "buy", "buyback", "cheer", "expands", "gain", "gains",
    "growth", "high", "jump", "jumps", "outperform", "profit", "rally", "rallies", "record",
    "rise", "rises", "soar", "soars", "strong", "surge", "surges", "upbeat", "upgrade", "upgrades",
}
BEARISH_TERMS = {
    "crash", "cut", "cuts", "decline", "declines", "downgrade", "downgraded", "drop", "drops",
    "fall", "falls", "fraud", "layoffs", "lawsuit", "loss", "losses", "miss", "misses", "plunge",
    "plunges", "probe", "recall", "sell", "slowing", "slump", "weak", "warning",
}
NEGATORS = {"not", "no", "never", "without", "fails", "fail"}

_TOKEN = re.compile(r"[a-z']+")


def score_headline(headline: str) -> int:
    tokens = _TOKEN.findall(headline.lower())
    score = 0
    for i, tok in enumerate(tokens):
        polarity = 1 if tok in BULLISH_TERMS else -1 if tok in BEARISH_TERMS else 0
        if polarity and i > 0 and tokens[i - 1] in NEGATORS:
            polarity = -polarity
        score += polarity
    return score


def analyze_headlines(symbol: str, headlines: list[str]) -> dict:
    scored = [{"headline": h, "score": score_headline(h)} for h in headlines]
    net = sum(s["score"] for s in scored)
    gross = sum(abs(s["score"]) for s in scored)
    score = net / gross if gross else 0.0
    return {
        "symbol": symbol,
        "label": "Bullish" if score >= 0 else "Bearish",
        "score": round(score, 3),
        "bullish_headlines": sum(1 for s in scored if s["score"] > 0),
        "bearish_headlines": sum(1 for s in scored if s["score"] < 0),
        "headlines": scored,
    }


def analyze_symbol(market: MarketDataService, symbol: str, limit: int = 10) -> dict:
    news = market.get_headlines(symbol, limit)
    return {**analyze_headlines(symbol, news["headlines"]), "source": news["source"]}
