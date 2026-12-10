"""Market data fetchers used as the agent's tools.

Live data comes from Yahoo Finance through `yfinance` (free, no key, about 15 minutes
delayed). With MARKET_DATA_DEMO=1, fixed sample numbers are returned instead, so the
agent and its tracing can be tried without network access to Yahoo.
"""

from __future__ import annotations

import os
from typing import Any

INDEXES = {
    "^GSPC": "S&P 500",
    "^IXIC": "Nasdaq Composite",
    "^DJI": "Dow Jones Industrial Average",
    "^RUT": "Russell 2000",
}
RISK_GAUGES = {
    "^VIX": "CBOE Volatility Index (VIX)",
    "^TNX": "10-year Treasury yield (%)",
    "DX-Y.NYB": "US Dollar Index",
    "HYG": "High-yield corporate bond ETF",
}
SECTORS = {
    "XLK": "Technology",
    "XLF": "Financials",
    "XLV": "Health Care",
    "XLY": "Consumer Discretionary",
    "XLP": "Consumer Staples",
    "XLE": "Energy",
    "XLI": "Industrials",
    "XLB": "Materials",
    "XLU": "Utilities",
    "XLRE": "Real Estate",
    "XLC": "Communication Services",
}


def demo_mode() -> bool:
    """True when MARKET_DATA_DEMO asks for the fixed sample data."""
    return os.environ.get("MARKET_DATA_DEMO", "").lower() in {"1", "true", "yes"}


def _check_fault(tool: str) -> None:
    """Simulate a data-feed outage for the tools named in MARKET_DATA_FAULT.

    MARKET_DATA_FAULT is a comma-separated list of tool names (or "all"). It exists so a
    demo can produce a recurring tool failure for Arize Signal to find; leave it unset
    for normal runs.
    """
    wanted = {t.strip() for t in os.environ.get("MARKET_DATA_FAULT", "").split(",") if t.strip()}
    if "all" in wanted or tool in wanted:
        raise TimeoutError(
            "market data feed timed out after 30s (simulated outage: MARKET_DATA_FAULT)"
        )


def _pct(a: float, b: float) -> float:
    return round((a / b - 1.0) * 100.0, 2) if b else 0.0


def _history(symbol: str, period: str):
    import yfinance as yf  # imported lazily so demo mode needs no network

    hist = yf.Ticker(symbol).history(period=period, auto_adjust=True)
    if hist.empty:
        raise ValueError(f"No price data returned for {symbol}")
    return hist["Close"].dropna()


def _snapshot(symbol: str, name: str) -> dict[str, Any]:
    closes = _history(symbol, "1y")
    last = float(closes.iloc[-1])

    def back(n: int) -> float:
        return float(closes.iloc[-1 - n]) if len(closes) > n else float(closes.iloc[0])

    ma50 = float(closes.tail(50).mean())
    ma200 = float(closes.tail(200).mean())
    high_52w = float(closes.max())
    return {
        "symbol": symbol,
        "name": name,
        "as_of": str(closes.index[-1].date()),
        "last": round(last, 2),
        "change_1d_pct": _pct(last, back(1)),
        "change_5d_pct": _pct(last, back(5)),
        "change_1m_pct": _pct(last, back(21)),
        "change_ytd_pct": _pct(
            last, float(closes[closes.index.year == closes.index[-1].year].iloc[0])
        ),
        "ma50": round(ma50, 2),
        "ma200": round(ma200, 2),
        "above_ma50": last > ma50,
        "above_ma200": last > ma200,
        "pct_from_52w_high": _pct(last, high_52w),
    }


def _many(table: dict[str, str]) -> list[dict[str, Any]]:
    out = []
    for symbol, name in table.items():
        try:
            out.append(_snapshot(symbol, name))
        except Exception as exc:  # one bad symbol shouldn't sink the report
            out.append({"symbol": symbol, "name": name, "error": str(exc)})
    return out


# ---------------------------------------------------------------- tools


def get_index_snapshot() -> dict[str, Any]:
    """Major US equity indexes: level, recent returns, trend vs moving averages."""
    _check_fault("get_index_snapshot")
    if demo_mode():
        return {"demo_data": True, "indexes": _DEMO_INDEXES}
    return {"indexes": _many(INDEXES)}


def get_risk_gauges() -> dict[str, Any]:
    """Volatility, rates, dollar and credit: the market's fear and stress signals."""
    _check_fault("get_risk_gauges")
    if demo_mode():
        return {"demo_data": True, "gauges": _DEMO_GAUGES}
    return {"gauges": _many(RISK_GAUGES)}


def get_sector_performance() -> dict[str, Any]:
    """S&P 500 sector ETFs ranked by 1-month return, plus breadth across sectors."""
    _check_fault("get_sector_performance")
    if demo_mode():
        sectors = _DEMO_SECTORS
    else:
        sectors = _many(SECTORS)
    ok = [s for s in sectors if "error" not in s]
    ok.sort(key=lambda s: s["change_1m_pct"], reverse=True)
    breadth = {
        "sectors_above_ma50": sum(s["above_ma50"] for s in ok),
        "sectors_above_ma200": sum(s["above_ma200"] for s in ok),
        "sectors_total": len(ok),
    }
    result: dict[str, Any] = {"sectors": ok, "breadth": breadth}
    if demo_mode():
        result["demo_data"] = True
    return result


TOOL_FUNCTIONS = {
    "get_index_snapshot": get_index_snapshot,
    "get_risk_gauges": get_risk_gauges,
    "get_sector_performance": get_sector_performance,
}

_NO_INPUT = {"type": "object", "properties": {}, "additionalProperties": False, "required": []}

TOOL_DEFINITIONS = [
    {
        "name": "get_index_snapshot",
        "description": (
            "Get the S&P 500, Nasdaq Composite, Dow and Russell 2000: last close, 1-day, "
            "5-day, 1-month and year-to-date % change, 50- and 200-day moving averages, "
            "and distance from the 52-week high."
        ),
        "input_schema": _NO_INPUT,
        "strict": True,
    },
    {
        "name": "get_risk_gauges",
        "description": (
            "Get risk and stress gauges: VIX, 10-year Treasury yield (^TNX, already in percent, e.g. 4.25 = 4.25%), "
            "US Dollar Index, and the HYG high-yield bond ETF, with the same return and "
            "trend fields as the index snapshot."
        ),
        "input_schema": _NO_INPUT,
        "strict": True,
    },
    {
        "name": "get_sector_performance",
        "description": (
            "Get the 11 S&P 500 sector ETFs ranked by 1-month return, and how many sectors "
            "trade above their 50- and 200-day moving averages (a breadth measure)."
        ),
        "input_schema": _NO_INPUT,
        "strict": True,
    },
]


# ---------------------------------------------------------------- demo data


def _row(symbol, name, last, d1, d5, m1, ytd, ma50, ma200, hi):
    return {
        "symbol": symbol, "name": name, "as_of": "DEMO", "last": last,
        "change_1d_pct": d1, "change_5d_pct": d5, "change_1m_pct": m1, "change_ytd_pct": ytd,
        "ma50": ma50, "ma200": ma200, "above_ma50": last > ma50, "above_ma200": last > ma200,
        "pct_from_52w_high": hi,
    }  # fmt: skip


_DEMO_INDEXES = [
    _row("^GSPC", "S&P 500", 6120.4, 0.42, 1.1, 2.3, 14.8, 6010.0, 5750.0, -1.2),
    _row("^IXIC", "Nasdaq Composite", 19980.2, 0.65, 1.6, 3.1, 18.2, 19500.0, 18400.0, -0.8),
    _row("^DJI", "Dow Jones Industrial Average", 44210.0, 0.12, 0.4, 1.0, 9.6, 43900.0, 42300.0, -1.9),
    _row("^RUT", "Russell 2000", 2290.5, -0.35, -0.9, -1.8, 4.1, 2310.0, 2240.0, -6.4),
]  # fmt: skip
_DEMO_GAUGES = [
    _row("^VIX", "CBOE Volatility Index (VIX)", 15.8, -3.1, -6.0, -12.0, -8.0, 17.2, 18.4, -52.0),
    _row("^TNX", "10-year Treasury yield (%)", 4.26, 0.5, 1.2, 2.0, 3.5, 4.20, 4.15, -6.0),
    _row("DX-Y.NYB", "US Dollar Index", 104.1, 0.1, 0.3, 0.9, 1.8, 103.5, 103.9, -3.0),
    _row("HYG", "High-yield corporate bond ETF", 79.4, 0.05, 0.2, 0.6, 3.9, 79.1, 78.2, -0.4),
]  # fmt: skip
_DEMO_SECTORS = [
    _row("XLK", "Technology", 238.0, 0.8, 2.0, 4.5, 21.0, 230.0, 215.0, -0.5),
    _row("XLF", "Financials", 49.1, 0.3, 0.9, 2.2, 16.0, 48.2, 45.6, -0.9),
    _row("XLV", "Health Care", 141.2, -0.2, -0.5, -1.1, 3.2, 143.0, 144.5, -8.2),
    _row("XLY", "Consumer Discretionary", 212.5, 0.6, 1.4, 3.0, 12.4, 206.0, 196.0, -2.1),
    _row("XLP", "Consumer Staples", 79.0, -0.1, -0.3, -0.8, 5.0, 79.8, 78.9, -4.0),
    _row("XLE", "Energy", 88.3, -0.9, -2.2, -4.0, -2.5, 91.0, 92.4, -12.0),
    _row("XLI", "Industrials", 137.6, 0.4, 1.0, 1.9, 13.1, 135.0, 128.0, -1.5),
    _row("XLB", "Materials", 90.2, -0.3, -0.6, -0.5, 4.4, 91.0, 90.0, -6.6),
    _row("XLU", "Utilities", 76.8, 0.2, 0.5, 1.2, 15.2, 75.9, 72.0, -1.8),
    _row("XLRE", "Real Estate", 42.1, -0.4, -1.0, -2.0, 1.1, 43.0, 42.5, -7.9),
    _row("XLC", "Communication Services", 98.7, 0.7, 1.8, 3.8, 22.5, 96.0, 90.1, -0.3),
]  # fmt: skip
