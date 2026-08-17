"""Vectorised indicator functions — zero dependency on backtesting engine.

All functions accept a pandas Series (or array-like) and return a pandas Series.
NaN-safe, vectorised, no side-effects. Suitable for both research notebooks and
the backtesting engine.
"""

from __future__ import annotations

import numpy as np
import pandas as pd


def SMA(arr: pd.Series | np.ndarray, n: int) -> pd.Series:
    """`n`-period simple moving average."""
    return pd.Series(arr).rolling(n, min_periods=n).mean()


def EMA(arr: pd.Series | np.ndarray, n: int) -> pd.Series:
    """`n`-period exponential moving average (span-based)."""
    return pd.Series(arr).ewm(span=n, adjust=False, min_periods=n).mean()


def RSI(arr: pd.Series | np.ndarray, n: int = 14) -> pd.Series:
    """`n`-period Relative Strength Index (Wilder's smoothing).

    Equivalent to `backtesting.lib.RSI` but vectorised and engine-agnostic.
    """
    s = pd.Series(arr)
    delta = s.diff()
    gain = delta.clip(lower=0)
    loss = -delta.clip(upper=0)

    # Wilder's smoothing: first value is SMA, subsequent are EMA with α = 1/n
    ma_gain = gain.ewm(alpha=1/n, adjust=False, min_periods=n).mean()
    ma_loss = loss.ewm(alpha=1/n, adjust=False, min_periods=n).mean()

    rs = ma_gain / ma_loss
    rsi = 100 - (100 / (1 + rs))
    return rsi


def MACD(
    arr: pd.Series | np.ndarray,
    fast: int = 12,
    slow: int = 26,
    signal: int = 9,
) -> tuple[pd.Series, pd.Series, pd.Series]:
    """MACD line, Signal line, Histogram.

    Returns (macd, signal, histogram).
    """
    s = pd.Series(arr)
    ema_fast = EMA(s, fast)
    ema_slow = EMA(s, slow)
    macd_line = ema_fast - ema_slow
    signal_line = EMA(macd_line, signal)
    hist = macd_line - signal_line
    return macd_line, signal_line, hist


def BOLL(
    arr: pd.Series | np.ndarray,
    n: int = 20,
    k: float = 2.0,
) -> tuple[pd.Series, pd.Series, pd.Series]:
    """Bollinger Bands.

    Returns (middle, upper, lower).
    """
    s = pd.Series(arr)
    middle = SMA(s, n)
    std = s.rolling(n, min_periods=n).std()
    upper = middle + k * std
    lower = middle - k * std
    return middle, upper, lower


def ATR(
    high: pd.Series | np.ndarray,
    low: pd.Series | np.ndarray,
    close: pd.Series | np.ndarray,
    n: int = 14,
) -> pd.Series:
    """Average True Range (Wilder's smoothing).

    Requires H, L, C series.
    """
    h, l, c = pd.Series(high), pd.Series(low), pd.Series(close)
    prev_close = c.shift(1)
    tr = pd.concat([
        h - l,
        (h - prev_close).abs(),
        (l - prev_close).abs(),
    ], axis=1).max(axis=1)
    return tr.ewm(alpha=1/n, adjust=False, min_periods=n).mean()


def crossover(series1: pd.Series, series2: pd.Series) -> pd.Series:
    """True when series1 crosses above series2.

    Vectorised equivalent of backtesting.lib.crossover.
    """
    return (series1 > series2) & (series1.shift(1) <= series2.shift(1))


def crossunder(series1: pd.Series, series2: pd.Series) -> pd.Series:
    """True when series1 crosses below series2."""
    return (series1 < series2) & (series1.shift(1) >= series2.shift(1))