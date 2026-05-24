import re
from dataclasses import dataclass

FINANCE_KEYWORDS = {
    "stock", "stocks", "share", "shares", "ticker", "market", "trading",
    "trade", "buy", "sell", "short", "long", "call", "calls", "put", "puts",
    "option", "options", "bull", "bear", "bullish", "bearish", "rally",
    "dip", "crash", "moon", "ath", "earnings", "eps", "revenue", "profit",
    "loss", "dividend", "yield", "portfolio", "position", "hedge", "etf",
    "index", "sector", "analyst", "upgrade", "downgrade", "target", "price",
    "valuation", "pe", "ebitda", "ipo", "spac", "merger", "acquisition",
    "buyback", "split", "squeeze", "short squeeze", "gamma squeeze",
    "dd", "due diligence", "yolo", "fomo", "hodl", "tendies", "gains",
    "losses", "rip", "baghold", "bagholder", "broke", "dump", "pump",
    "nasdaq", "nyse", "dow", "sp500", "russell", "futures", "premarket",
    "afterhours", "after-hours", "investing", "investor", "capital",
    "fund", "hedge fund", "institutional", "retail", "broker", "margin",
    "leverage", "volatility", "volume", "support", "resistance", "breakout",
    "chart", "technical", "fundamental", "catalyst", "news", "filing",
    "10k", "10q", "8k", "sec", "quarterly", "annual", "guidance",
    "forecast", "estimate", "beat", "miss", "underperform", "outperform",
    "hold", "overweight", "underweight", "neutral", "conviction",
    "stonk", "stonks", "wsb", "wallstreetbets", "robinhood", "schwab",
    "fidelity", "vanguard", "blackrock", "citadel", "ark",
    "crypto", "bitcoin", "btc", "eth", "defi", "nft",
}

# Radius (in characters) around a ticker mention to search for finance context
CONTEXT_WINDOW = 300

# Ticker pattern: optionally preceded by $ or space/start, 1-5 uppercase letters
# Must be a whole word (not part of a longer word)
_DOLLAR_TICKER_RE = re.compile(r'\$([A-Z]{1,5})\b')
_BARE_TICKER_RE = re.compile(r'(?<![A-Z])([A-Z]{1,5})(?![A-Z])')


@dataclass
class Mention:
    ticker: str
    company: str
    match_type: str   # "dollar" | "bare" | "name"
    snippet: str


def _has_finance_context(text: str, start: int, end: int) -> bool:
    lo = max(0, start - CONTEXT_WINDOW)
    hi = min(len(text), end + CONTEXT_WINDOW)
    surrounding = text[lo:hi].lower()
    return any(kw in surrounding for kw in FINANCE_KEYWORDS)


def _make_snippet(text: str, start: int, end: int, max_len: int = 200) -> str:
    lo = max(0, start - 80)
    hi = min(len(text), end + 80)
    snippet = text[lo:hi].strip()
    if len(snippet) > max_len:
        snippet = snippet[:max_len] + "…"
    return snippet


def detect_mentions(text: str, tickers: dict[str, str]) -> list[Mention]:
    """Return all stock mentions found in text that pass the finance context filter."""
    if not text:
        return []

    found: dict[str, Mention] = {}

    # $TICKER — high confidence, still context-check
    for m in _DOLLAR_TICKER_RE.finditer(text):
        ticker = m.group(1)
        if ticker in tickers and _has_finance_context(text, m.start(), m.end()):
            if ticker not in found:
                found[ticker] = Mention(
                    ticker=ticker,
                    company=tickers[ticker],
                    match_type="dollar",
                    snippet=_make_snippet(text, m.start(), m.end()),
                )

    # Bare TICKER — stricter: must have finance context
    for m in _BARE_TICKER_RE.finditer(text):
        ticker = m.group(1)
        if ticker in tickers and ticker not in found:
            if _has_finance_context(text, m.start(), m.end()):
                found[ticker] = Mention(
                    ticker=ticker,
                    company=tickers[ticker],
                    match_type="bare",
                    snippet=_make_snippet(text, m.start(), m.end()),
                )

    # Company name — look for known company names (case-insensitive)
    text_lower = text.lower()
    for ticker, company in tickers.items():
        if ticker in found:
            continue
        name_lower = company.lower()
        # Strip common suffixes for a cleaner match
        short_name = re.sub(
            r'\s+(inc\.?|corp\.?|ltd\.?|llc\.?|plc\.?|co\.?|group|holdings?|technologies?|systems?|services?)$',
            '', name_lower, flags=re.IGNORECASE
        ).strip()
        if len(short_name) < 4:
            continue
        idx = text_lower.find(short_name)
        if idx != -1 and _has_finance_context(text, idx, idx + len(short_name)):
            found[ticker] = Mention(
                ticker=ticker,
                company=company,
                match_type="name",
                snippet=_make_snippet(text, idx, idx + len(short_name)),
            )

    return list(found.values())
