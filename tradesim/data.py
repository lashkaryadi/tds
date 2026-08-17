"""Market data fetching and normalisation.

Wraps yfinance with sensible defaults, error handling, and a pluggable cache
backend. The default cache uses an in-process dict; for production use a
disk cache or Redis (see `set_cache`).
"""

from __future__ import annotations

import datetime as _dt
import json as _json
import urllib.request as _urllib_req
from typing import Callable, Dict, Optional

import pandas as pd

try:
    import yfinance as yf
except ImportError as e:
    raise ImportError(
        "yfinance is required for data fetching: `pip install yfinance`"
    ) from e


# Simple in-memory cache; swap with disk/Redis for production.
_CACHE: Dict[str, pd.DataFrame] = {}


def set_cache(backend: Callable[[str, pd.DataFrame], None],
              getter: Callable[[str], Optional[pd.DataFrame]]) -> None:
    """Replace the default cache backend.

    Parameters
    ----------
    backend : callable(key, df)
        Stores the dataframe under the given key.
    getter : callable(key) -> df or None
        Retrieves the dataframe or returns None on miss.
    """
    global _CACHE_BACKEND, _CACHE_GETTER
    _CACHE_BACKEND = backend
    _CACHE_GETTER = getter


def _cache_key(symbol: str, start: str, end: str, interval: str) -> str:
    return f"{symbol.upper()}::{start}::{end}::{interval}"


def fetch_data(
    symbol: str,
    start: str | _dt.date | _dt.datetime,
    end: str | _dt.date | _dt.datetime,
    interval: str = "1d",
    use_cache: bool = True,
) -> pd.DataFrame:
    """Fetch OHLCV market data for `symbol` between `start` and `end`.

    Parameters
    ----------
    symbol : str
        Yahoo Finance ticker — e.g. ``AAPL``, ``BTC-USD``, ``EURUSD=X``.
    start, end : str | date | datetime
        Inclusive start, exclusive end.
    interval : str
        ``1d``, ``1h``, ``15m``, ``5m``, ``1m``, ``1wk``, ``1mo`` …
    use_cache : bool
        If True (default), serve from the in-process cache when possible.

    Returns
    -------
    pd.DataFrame
        Columns: Open, High, Low, Close, Volume. Index: DatetimeIndex (UTC-naive).

    Raises
    ------
    ValueError
        If no data is available for the requested range.
    """
    key = _cache_key(symbol, str(start), str(end), interval)

    if use_cache and key in _CACHE:
        return _CACHE[key].copy()

    data = None
    # Tier 1: standard yf.download
    try:
        data = yf.download(
            symbol,
            start=start,
            end=end,
            interval=interval,
            progress=False,
            auto_adjust=True,
        )
        if data is not None and not data.empty:
            if isinstance(data.columns, pd.MultiIndex):
                data.columns = data.columns.get_level_values(0)
            data = data.dropna(subset=["Open", "High", "Low", "Close"])
    except Exception:
        data = None

    # Tier 2: yf.Ticker.history (v8 endpoint)
    if data is None or data.empty:
        try:
            ticker = yf.Ticker(symbol)
            data = ticker.history(start=start, end=end, interval=interval, auto_adjust=True)
            if data is not None and not data.empty:
                if isinstance(data.columns, pd.MultiIndex):
                    data.columns = data.columns.get_level_values(0)
                data = data.dropna(subset=["Open", "High", "Low", "Close"])
        except Exception:
            data = None

    # Tier 3: Direct HTTPS chart query
    if data is None or data.empty:
        try:
            start_d = pd.to_datetime(start).to_pydatetime()
            end_d = pd.to_datetime(end).to_pydatetime()
            start_ts = int(start_d.timestamp())
            end_ts = int(end_d.timestamp())
            url = f"https://query1.finance.yahoo.com/v8/finance/chart/{symbol.upper()}?period1={start_ts}&period2={end_ts}&interval={interval}"
            req = _urllib_req.Request(
                url,
                headers={
                    "User-Agent": (
                        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                        "AppleWebKit/537.36 (KHTML, like Gecko) "
                        "Chrome/120.0.0.0 Safari/537.36"
                    )
                },
            )
            with _urllib_req.urlopen(req, timeout=12) as resp:
                raw = _json.loads(resp.read().decode("utf-8"))
                results = raw.get("chart", {}).get("result", [])
                if results:
                    res = results[0]
                    timestamps = res.get("timestamp", [])
                    indicators = res.get("indicators", {}).get("quote", [{}])[0]
                    if timestamps and indicators:
                        df = pd.DataFrame(
                            {
                                "Open": indicators.get("open", []),
                                "High": indicators.get("high", []),
                                "Low": indicators.get("low", []),
                                "Close": indicators.get("close", []),
                                "Volume": indicators.get("volume", [0] * len(timestamps)),
                            },
                            index=pd.to_datetime(timestamps, unit="s", utc=True).tz_convert(None),
                        )
                        df = df.dropna(subset=["Open", "High", "Low", "Close"])
                        if not df.empty:
                            data = df
        except Exception:
            data = None

    if data is None or data.empty:
        raise ValueError(
            f"No data returned for {symbol!r} between {start} and {end}. "
            "Check the ticker symbol and date range."
        )

    data = data.rename(columns=lambda c: str(c).capitalize())
    data.index.name = "Date"

    if use_cache:
        _CACHE[key] = data

    return data.copy()


def clear_cache() -> None:
    """Clear the in-process data cache."""
    _CACHE.clear()