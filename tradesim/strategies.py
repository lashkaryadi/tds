"""Curated strategy library — thin wrappers around backtesting.py Strategy.

Each strategy exposes its tunable parameters as class variables so they can be
serialised and rendered in UIs. `PARAM_SPEC` provides the schema for
auto-generating parameter inputs.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, Dict, List, Tuple, Type

import pandas as pd
from backtesting import Strategy
from backtesting.lib import TrailingStrategy, crossover

from tradesim.indicators import SMA, EMA, RSI, MACD, BOLL, ATR


# ─────────────────────────────────────────────────────────────────────────────
# Strategy classes
# ─────────────────────────────────────────────────────────────────────────────

class SmaCross(Strategy):
    """SMA crossover: long when fast SMA crosses above slow SMA."""
    n1: int = 10
    n2: int = 20

    def init(self):
        self.sma1 = self.I(SMA, self.data.Close, self.n1)
        self.sma2 = self.I(SMA, self.data.Close, self.n2)

    def next(self):
        if crossover(self.sma1, self.sma2):
            self.buy()
        elif crossover(self.sma2, self.sma1):
            self.sell()


class EmaCross(Strategy):
    """EMA crossover: long when fast EMA crosses above slow EMA."""
    n1: int = 10
    n2: int = 20

    def init(self):
        self.ema1 = self.I(EMA, self.data.Close, self.n1)
        self.ema2 = self.I(EMA, self.data.Close, self.n2)

    def next(self):
        if crossover(self.ema1, self.ema2):
            self.buy()
        elif crossover(self.ema2, self.ema1):
            self.sell()


class RsiOscillator(Strategy):
    """RSI mean-reversion: long when RSI crosses below oversold; exit on overbought."""
    n_rsi: int = 14
    lower_bound: int = 30
    upper_bound: int = 70

    def init(self):
        self.rsi = self.I(RSI, self.data.Close, self.n_rsi)

    def next(self):
        if crossover(self.lower_bound, self.rsi):
            self.buy()
        elif crossover(self.rsi, self.upper_bound):
            self.sell()


class MacdCross(Strategy):
    """MACD crossover: long when MACD crosses above signal."""
    fast: int = 12
    slow: int = 26
    signal: int = 9

    def init(self):
        macd, sig, _ = self.I(
            MACD, self.data.Close,
            self.fast, self.slow, self.signal
        )
        self.macd = macd
        self.signal = sig

    def next(self):
        if crossover(self.macd, self.signal):
            self.buy()
        elif crossover(self.signal, self.macd):
            self.sell()


class BollingerReversion(Strategy):
    """Bollinger Bands mean-reversion: buy when price re-enters above lower band."""
    n: int = 20
    k: float = 2.0

    def init(self):
        mid, upper, lower = self.I(BOLL, self.data.Close, self.n, self.k)
        self.mid = mid
        self.upper = upper
        self.lower = lower

    def next(self):
        price = self.data.Close[-1]
        if price <= self.lower[-1]:
            self.buy()
        elif price >= self.mid[-1] and self.position.is_long:
            self.position.close()


class AtrTrailing(TrailingStrategy):
    """ATR trailing stop: enters on breakout, trails stop at n_atr × ATR."""
    n_atr: int = 14
    n_trail: float = 3.0

    def init(self):
        self.atr = self.I(ATR, self.data.High, self.data.Low, self.data.Close, self.n_atr)
        self.trail_dist = self.n_trail * self.atr

    def next(self):
        if not self.position:
            # simple breakout entry for demo
            if self.data.Close[-1] > self.data.Close[-2]:
                self.buy()
        else:
            self.set_trailing_sl(self.trail_dist[-1])


# ─────────────────────────────────────────────────────────────────────────────
# Registry & metadata
# ─────────────────────────────────────────────────────────────────────────────

STRATEGIES: Dict[str, Type[Strategy]] = {
    "SMA Cross": SmaCross,
    "EMA Cross": EmaCross,
    "RSI Oscillator": RsiOscillator,
    "MACD Cross": MacdCross,
    "Bollinger Bands": BollingerReversion,
    "ATR Trailing Stop": AtrTrailing,
}

STRATEGY_INFO: Dict[str, str] = {
    "SMA Cross": "Simple Moving Average crossover — trend following.",
    "EMA Cross": "Exponential MA crossover — faster signals, more noise.",
    "RSI Oscillator": "Mean-reversion using RSI oversold/overbought levels.",
    "MACD Cross": "MACD vs signal line crossover — classic momentum.",
    "Bollinger Bands": "Price reverts to middle band after touching outer bands.",
    "ATR Trailing Stop": "Trend following with volatility-adjusted trailing stop.",
}

# Schema for UI generation: (key, label, min, max, default, step)
PARAM_SPEC: Dict[str, List[Tuple[str, str, float, float, float, float]]] = {
    "SMA Cross": [
        ("n1", "Fast period", 2, 100, 10, 1),
        ("n2", "Slow period", 3, 200, 20, 1),
    ],
    "EMA Cross": [
        ("n1", "Fast period", 2, 100, 10, 1),
        ("n2", "Slow period", 3, 200, 20, 1),
    ],
    "RSI Oscillator": [
        ("n_rsi", "RSI period", 2, 50, 14, 1),
        ("lower_bound", "Oversold", 10, 45, 30, 1),
        ("upper_bound", "Overbought", 55, 90, 70, 1),
    ],
    "MACD Cross": [
        ("fast", "Fast EMA", 2, 50, 12, 1),
        ("slow", "Slow EMA", 3, 100, 26, 1),
        ("signal", "Signal EMA", 2, 50, 9, 1),
    ],
    "Bollinger Bands": [
        ("n", "Period", 5, 100, 20, 1),
        ("k", "Std multiplier", 0.5, 5.0, 2.0, 0.1),
    ],
    "ATR Trailing Stop": [
        ("n_atr", "ATR period", 2, 50, 14, 1),
        ("n_trail", "Trail multiplier", 0.5, 10.0, 3.0, 0.5),
    ],
}