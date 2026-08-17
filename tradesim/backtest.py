"""Backtest execution wrapper around backtesting.py engine.

Provides a clean, serialisable interface for running strategies, with sensible
defaults and optional caching.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, Optional, Type

import pandas as pd
from backtesting import Backtest

from tradesim.strategies import STRATEGIES


@dataclass
class BacktestResult:
    """Container for backtest output."""
    stats: pd.Series          # Full stats from backtesting.py
    trades: pd.DataFrame      # Executed trades
    equity_curve: pd.Series   # Equity over time
    strategy_name: str        # Name of strategy used
    params: Dict[str, Any]    # Strategy parameters
    symbol: str               # Ticker symbol
    data_hash: str            # Hash of input data for caching


class BacktestRunner:
    """Run backtests with caching and parameter validation."""

    def __init__(
        self,
        data: pd.DataFrame,
        cash: float = 10_000,
        commission: float = 0.0002,
        exclusive_orders: bool = True,
    ):
        """
        Parameters
        ----------
        data : pd.DataFrame
            OHLCV data with DatetimeIndex.
        cash : float
            Starting capital.
        commission : float
            Commission per trade as fraction (e.g. 0.0002 = 0.02%).
        exclusive_orders : bool
            If True, new orders cancel pending ones (default: True).
        """
        self.data = data
        self.cash = cash
        self.commission = commission
        self.exclusive_orders = exclusive_orders
        self._cache: Dict[str, BacktestResult] = {}

    def run(
        self,
        strategy: str | Type,
        **params,
    ) -> BacktestResult:
        """Execute a backtest.

        Parameters
        ----------
        strategy : str | Type[Strategy]
            Strategy name (e.g. "SMA Cross") or Strategy class.
        **params : dict
            Strategy-specific parameters (n1, n2, n_rsi, etc.).

        Returns
        -------
        BacktestResult
        """
        if isinstance(strategy, str):
            if strategy not in STRATEGIES:
                raise ValueError(
                    f"Unknown strategy: {strategy!r}. "
                    f"Available: {list(STRATEGIES.keys())}"
                )
            strat_cls = STRATEGIES[strategy]
        else:
            strat_cls = strategy

        # Build cache key from data + strategy + params
        import hashlib
        data_bytes = pd.util.hash_pandas_object(self.data, index=True).values.tobytes()
        data_hash = hashlib.sha256(data_bytes).hexdigest()[:16]
        cache_key = f"{data_hash}:{strat_cls.__name__}:{params}"

        if cache_key in self._cache:
            return self._cache[cache_key]

        bt = Backtest(
            self.data,
            strat_cls,
            cash=self.cash,
            commission=self.commission,
            exclusive_orders=self.exclusive_orders,
        )
        stats = bt.run(**params)

        result = BacktestResult(
            stats=stats,
            trades=bt._results._trades,
            equity_curve=bt._results._equity_curve.Equity,
            strategy_name=strat_cls.__name__,
            params=params,
            symbol=self.data.attrs.get("symbol", "UNKNOWN"),
            data_hash=data_hash,
        )
        self._cache[cache_key] = result
        return result

    def clear_cache(self) -> None:
        """Clear the backtest result cache."""
        self._cache.clear()