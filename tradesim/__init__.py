"""TradeSim — Professional backtesting engine and API.

A clean Python SDK for running trading-strategy backtests on stocks, futures,
forex, and crypto. Wraps the `backtesting.py` engine with a curated strategy
library, vectorised indicators, and a thin REST API layer for language-agnostic
access.

Quickstart (SDK)
----------------
    >>> from tradesim import BacktestRunner, SmaCross, fetch_data
    >>> data = fetch_data("AAPL", "2022-01-01", "2024-01-01")
    >>> result = BacktestRunner(data).run(SmaCross, n1=10, n2=20)
    >>> print(result.stats["Return [%]"])

Quickstart (REST)
-----------------
    >>> import requests
    >>> r = requests.post(
    ...     "https://api.tradesim.dev/v1/backtest",
    ...     headers={"Authorization": "Bearer ts_live_xxx"},
    ...     json={"symbol": "AAPL", "strategy": "SMA Cross", "n1": 10, "n2": 20},
    ... )
    >>> r.json()
"""

from tradesim.indicators import SMA, EMA, RSI, MACD, BOLL
from tradesim.strategies import (
    SmaCross,
    EmaCross,
    RsiOscillator,
    MacdCross,
    BollingerReversion,
    AtrTrailing,
    STRATEGIES,
    PARAM_SPEC,
    STRATEGY_INFO,
)
from tradesim.data import fetch_data
from tradesim.backtest import BacktestRunner, BacktestResult

__version__ = "0.1.0"
__all__ = [
    "SMA", "EMA", "RSI", "MACD", "BOLL",
    "SmaCross", "EmaCross", "RsiOscillator",
    "MacdCross", "BollingerReversion", "AtrTrailing",
    "STRATEGIES", "PARAM_SPEC", "STRATEGY_INFO",
    "fetch_data", "BacktestRunner", "BacktestResult",
]
