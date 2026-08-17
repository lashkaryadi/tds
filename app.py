"""
TradeSim — Professional Backtesting Interactive Dashboard
==========================================================

A production-grade Streamlit application for backtesting trading strategies on
any stocks, futures, forex, or crypto symbol using the `backtesting.py` engine.

Features
--------
- Curated strategy library (SMA/EMA Cross, RSI Oscillator, MACD, Bollinger
  Bands, ATR Trailing-Stop) with fully configurable parameters.
- Caching of market-data fetches and backtest runs for instant re-runs.
- Custom, responsive, dark-themed Plotly visualisations: equity curve with
  drawdown, price with entry/exit trade markers, and a trades table.
- A professional dark trading-desk theme by default with a persisted
  light/dark toggle.
- Export of trades and equity curve to CSV.
- Robust input validation and edge-case handling.

Run with:
    streamlit run app.py
"""

from __future__ import annotations

import datetime
import io
import json
import tempfile
import urllib.request
from typing import Callable, Dict, Optional, Tuple, Type

import numpy as np
import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots
import streamlit as st
import yfinance as yf
from backtesting import Strategy
from backtesting.lib import FractionalBacktest, TrailingStrategy, crossover

# ─────────────────────────────────────────────────────────────────────────────
# Page configuration (must be the first Streamlit command).
# ─────────────────────────────────────────────────────────────────────────────
st.set_page_config(
    page_title="TradeSim — Backtesting Dashboard",
    page_icon="📈",
    layout="wide",
    initial_sidebar_state="expanded",
)


# ─────────────────────────────────────────────────────────────────────────────
# Theme handling
# ─────────────────────────────────────────────────────────────────────────────
DEFAULT_THEME = "dark"


def init_theme() -> str:
    """Read persisted theme from the browser, defaulting to dark."""
    theme = st.query_params.get("theme")
    if theme not in ("dark", "light", "system"):
        theme = DEFAULT_THEME
    return theme


def resolve_theme(theme: str) -> bool:
    """Resolve theme string to actual dark/light boolean.

    If theme is 'system', read the resolved theme from query params.
    The resolved theme is set by the client-side script on first visit.
    """
    if theme == "system":
        saved = st.query_params.get("resolved_theme")
        if saved in ("dark", "light"):
            return saved == "dark"
        # Fallback to dark if not yet detected
        return True
    return theme == "dark"


THEME_RAW = init_theme()
DARK = resolve_theme(THEME_RAW)

# ─────────────────────────────────────────────────────────────────────────────
# Currency configuration
# ─────────────────────────────────────────────────────────────────────────────
CURRENCIES: Dict[str, Dict[str, str]] = {
    "USD ($)": {"code": "USD", "symbol": "$", "name": "US Dollar"},
    "INR (₹)": {"code": "INR", "symbol": "₹", "name": "Indian Rupee"},
    "EUR (€)": {"code": "EUR", "symbol": "€", "name": "Euro"},
    "GBP (£)": {"code": "GBP", "symbol": "£", "name": "British Pound"},
    "JPY (¥)": {"code": "JPY", "symbol": "¥", "name": "Japanese Yen"},
    "RUB (₽)": {"code": "RUB", "symbol": "₽", "name": "Russian Ruble"},
    "CAD (C$)": {"code": "CAD", "symbol": "C$", "name": "Canadian Dollar"},
    "AUD (A$)": {"code": "AUD", "symbol": "A$", "name": "Australian Dollar"},
    "CHF (CHF)": {"code": "CHF", "symbol": "CHF ", "name": "Swiss Franc"},
    "CNY (¥)": {"code": "CNY", "symbol": "¥", "name": "Chinese Yuan"},
}
DEFAULT_CURRENCY = "USD ($)"

FALLBACK_FX_RATES: Dict[str, float] = {
    "USD": 1.0,
    "INR": 87.0,
    "EUR": 0.92,
    "GBP": 0.79,
    "JPY": 154.5,
    "RUB": 91.5,
    "CAD": 1.38,
    "AUD": 1.54,
    "CHF": 0.89,
    "CNY": 7.24,
}

FX_PAIRS: Dict[str, Tuple[str, bool]] = {
    "USD": ("1", False),
    "INR": ("USDINR=X", False),
    "EUR": ("EURUSD=X", True),
    "GBP": ("GBPUSD=X", True),
    "JPY": ("JPY=X", False),
    "RUB": ("RUB=X", False),
    "CAD": ("CAD=X", False),
    "AUD": ("AUDUSD=X", True),
    "CHF": ("CHF=X", False),
    "CNY": ("CNY=X", False),
}


@st.cache_data(show_spinner=False, ttl=3600)
def get_fx_rate(target_code: str) -> float:
    """Fetch USD-to-target exchange rate with fast direct API and instant fallback."""
    if target_code == "USD":
        return 1.0
    pair, invert = FX_PAIRS.get(target_code, (None, False))
    if not pair:
        return FALLBACK_FX_RATES.get(target_code, 1.0)
    try:
        url = f"https://query1.finance.yahoo.com/v8/finance/chart/{pair}?interval=1d&range=5d"
        req = urllib.request.Request(
            url,
            headers={
                "User-Agent": (
                    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                    "AppleWebKit/537.36 (KHTML, like Gecko) "
                    "Chrome/120.0.0.0 Safari/537.36"
                )
            },
        )
        with urllib.request.urlopen(req, timeout=2.5) as resp:
            raw = json.loads(resp.read().decode("utf-8"))
            results = raw.get("chart", {}).get("result", [])
            if results:
                quotes = results[0].get("indicators", {}).get("quote", [{}])[0].get("close", [])
                valid_closes = [c for c in quotes if c is not None and c > 0]
                if valid_closes:
                    val = float(valid_closes[-1])
                    return (1.0 / val) if invert else val
    except Exception:
        pass
    return FALLBACK_FX_RATES.get(target_code, 1.0)


def init_currency() -> str:
    """Read persisted currency from query parameters or default to USD."""
    curr = st.query_params.get("currency")
    if curr not in CURRENCIES:
        curr = DEFAULT_CURRENCY
    return curr


# Brand-neutral palette (see dataviz skill). Swap the hex values to rebrand.
# Brand-neutral palette (see dataviz skill). Swap the hex values to rebrand.
PALETTE = {
    "primary": "#00f0ff" if DARK else "#0088cc",       
    "secondary": "#ff003c" if DARK else "#d90429",     
    "positive": "#00ff9d" if DARK else "#00b36e",      
    "negative": "#ff003c" if DARK else "#d90429",      
    "neutral": "#94a3b8" if DARK else "#64748b",       
    "gold": "#f39c12" if DARK else "#d68910",          
    "text": "#ffffff" if DARK else "#1f2937",          
    "text_muted": "#a0aec0" if DARK else "#64748b",    
    "bg": "#0a0a0f" if DARK else "#f4f7f6",            
    "bg_card": "rgba(20, 20, 30, 0.6)" if DARK else "rgba(255, 255, 255, 0.7)", 
    "border": "rgba(0, 240, 255, 0.2)" if DARK else "rgba(0, 136, 204, 0.2)",
    "grid": "rgba(255, 255, 255, 0.05)" if DARK else "rgba(0, 0, 0, 0.05)",
}

# ─────────────────────────────────────────────────────────────────────────────
# Theme-driven CSS
# ─────────────────────────────────────────────────────────────────────────────
def inject_css() -> None:
    bg, card, text, muted, border = (
        PALETTE["bg"], PALETTE["bg_card"], PALETTE["text"],
        PALETTE["text_muted"], PALETTE["border"],
    )
    primary = PALETTE["primary"]
    hover_bg = "#111420" if DARK else "#ffffff"
    hover_stroke = "rgba(0, 240, 255, 0.4)" if DARK else "rgba(0, 136, 204, 0.3)"
    hover_text = "#ffffff" if DARK else "#0f172a"
    st.markdown(
        f"""
        <style>
            /* Global */
            .stApp {{ background-color: {bg}; color: {text}; }}
            .stApp, .stApp p, .stApp span, .stApp li {{ color: {text}; }}

            /* Headers */
            .ts-header h1 {{
                font-size: 2.2rem; font-weight: 800; letter-spacing: -0.02em;
                margin: 0; color: {text}; text-transform: uppercase;
                text-shadow: {"0 0 10px " + primary + ", 0 0 20px " + primary if DARK else "none"};
            }}
            .ts-header p {{ color: {muted}; margin: .25rem 0 0; font-size: .92rem; }}

            /* Glassmorphism Cards */
            .ts-card {{
                background: {card}; border: 1px solid {border}; border-radius: 14px;
                padding: 1rem 1.2rem; box-shadow: 0 4px 30px rgba(0, 0, 0, 0.5);
                backdrop-filter: blur(10px); -webkit-backdrop-filter: blur(10px);
                transition: transform 0.3s ease, box-shadow 0.3s ease;
            }}
            .ts-card:hover {{
                transform: translateY(-2px); box-shadow: 0 0 15px rgba(0, 240, 255, 0.4);
            }}

            .ts-kpi {{
                background: {card}; border: 1px solid {border}; border-radius: 12px;
                padding: .9rem 1rem; text-align: center;
                backdrop-filter: blur(5px); -webkit-backdrop-filter: blur(5px);
                transition: transform 0.3s ease, box-shadow 0.3s ease;
            }}
            .ts-kpi:hover {{
                transform: scale(1.02); box-shadow: 0 0 10px {primary};
            }}
            .ts-kpi .label {{ color: {muted}; font-size: .72rem; text-transform: uppercase;
                              letter-spacing: .06em; font-weight: 600; }}
            .ts-kpi .value {{ color: {text}; font-size: 1.4rem; font-weight: 800;
                              margin: .2rem 0 .1rem; text-shadow: {"0 0 5px rgba(255,255,255,0.5)" if DARK else "none"}; }}
            .ts-kpi .sub {{ font-size: .75rem; color: {muted}; }}

            /* Pill */
            .ts-pill {{ display:inline-block; padding:.15rem .6rem; border-radius:999px;
                        font-size:.68rem; font-weight:600; }}
            .pill-pos {{ background: rgba(0,255,157,.16); color: #00ff9d; box-shadow: 0 0 5px rgba(0,255,157,.5); }}
            .pill-neg {{ background: rgba(255,0,60,.16); color: #ff003c; box-shadow: 0 0 5px rgba(255,0,60,.5); }}

            /* Futuristic Animated Buttons */
            @keyframes pulseGlow {{
                0% {{ box-shadow: 0 0 5px {primary}; }}
                50% {{ box-shadow: 0 0 20px {primary}, 0 0 30px {primary}; }}
                100% {{ box-shadow: 0 0 5px {primary}; }}
            }}
            
            @keyframes borderFlow {{
                0% {{ background-position: 0% 50%; }}
                50% {{ background-position: 100% 50%; }}
                100% {{ background-position: 0% 50%; }}
            }}

            /* Futuristic Animated Primary Button (Run Backtest) */
            .stButton>button[kind="primary"] {{
                background: linear-gradient(45deg, {primary}, #8a2be2, {primary});
                background-size: 200% 200%;
                color: #ffffff !important; 
                border: none;
                border-radius: 8px; padding: .7rem 1.6rem; font-weight: 800;
                text-transform: uppercase; letter-spacing: 2px;
                transition: all 0.3s ease;
                animation: pulseGlow 3s infinite, borderFlow 5s ease infinite;
                box-shadow: 0 4px 15px rgba(0, 0, 0, 0.4);
            }}
            .stButton>button[kind="primary"]:hover {{
                transform: translateY(-2px) scale(1.03);
                box-shadow: 0 0 20px {primary}, 0 0 35px #8a2be2;
                color: #ffffff !important;
            }}
            .stButton>button[kind="primary"]:active {{ transform: translateY(1px); }}

            /* Download Buttons (Specific target) */
            .stDownloadButton>button {{
                background: linear-gradient(45deg, #00ff9d, #00b8ff);
                background-size: 200% 200%;
                color: #000;
                border: none;
                animation: borderFlow 3s ease infinite;
                box-shadow: 0 4px 15px rgba(0, 255, 157, 0.4);
            }}
            .stDownloadButton>button:hover {{
                transform: scale(1.05);
                box-shadow: 0 0 20px rgba(0, 255, 157, 0.8), 0 0 30px rgba(0, 184, 255, 0.8);
                color: #fff;
            }}

            /* Dataframes / tables */
            .stDataFrame, .stDataFrame table {{ color: {text}; }}
            .stTabs [data-baseweb="tab-list"] {{ gap: .4rem; border-bottom: 1px solid {border}; }}
            .stTabs [data-baseweb="tab"] {{
                background-color: transparent; color: {muted};
                border-radius: 8px 8px 0 0; font-weight: 600; text-transform: uppercase;
                transition: color 0.3s, text-shadow 0.3s;
            }}
            .stTabs [aria-selected="true"] {{ 
                color: {primary} !important;
                border-bottom: 2px solid {primary}; 
                text-shadow: 0 0 8px {primary};
            }}

            /* Sidebar */
            section[data-testid="stSidebar"] {{
                background-color: {"rgba(10, 10, 15, 0.8)" if DARK else "rgba(240, 245, 250, 0.9)"};
                backdrop-filter: blur(15px); -webkit-backdrop-filter: blur(15px);
                border-right: 1px solid {border};
            }}
            section[data-testid="stSidebar"] .stMarkdown, section[data-testid="stSidebar"] p, section[data-testid="stSidebar"] label {{
                color: {text} !important;
            }}

            /* Streamlit Header (3-dot menu and Deploy) */
            header[data-testid="stHeader"] {{
                background: transparent !important;
            }}

            /* Hide default Streamlit block padding for tighter look */
            .block-container {{ padding-top: 1.5rem; max-width: 1320px; }}

            /* Plotly Hover Box & Spikeline Styling */
            .js-plotly-plot .hoverlayer .hovertext path {{
                fill: {hover_bg} !important;
                stroke: {hover_stroke} !important;
            }}
            .js-plotly-plot .hoverlayer .hovertext text {{
                fill: {hover_text} !important;
                font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif !important;
            }}

            /* Footer */
            .ts-foot {{ color: {muted}; font-size: .72rem; text-align:center;
                       margin-top: 2rem; padding-top: 1rem; border-top: 1px solid {border}; }}
        </style>
        """,
        unsafe_allow_html=True,
    )


inject_css()


# ─────────────────────────────────────────────────────────────────────────────
# System theme detection (runs once to set resolved theme for 'system' mode)
# ─────────────────────────────────────────────────────────────────────────────
if THEME_RAW == "system":
    # Check if we already have a resolved theme in query_params
    resolved = st.query_params.get("resolved_theme")
    if resolved not in ("dark", "light"):
        # First visit with "system" - inject JS to detect and set query param
        _theme_detect_js = """
            <script>
                try {
                    var prefersLight = window.matchMedia && window.matchMedia('(prefers-color-scheme: light)').matches;
                    var resolvedTheme = prefersLight ? 'light' : 'dark';
                    // Set query parameter and trigger rerun
                    var url = new URL(window.location.href);
                    url.searchParams.set('theme', 'system');
                    url.searchParams.set('resolved_theme', resolvedTheme);
                    // Only reload if params changed
                    if (url.search !== window.location.search) {
                        window.location.href = url.toString();
                    }
                } catch (e) { /* localStorage may be blocked */ }
           </script>
        """
        st.html(_theme_detect_js)
        # Don't stop - let the JS execute and naturally reload via URL change
    # We have resolved_theme in query_params - use it
    # (resolve_theme will read it)


# ─────────────────────────────────────────────────────────────────────────────
# Indicator utility functions (vectorised, NaN-safe)
# ─────────────────────────────────────────────────────────────────────────────
def SMA(arr: pd.Series, n: int) -> pd.Series:
    """`n`-period simple moving average."""
    return pd.Series(arr).rolling(n).mean()


def EMA(arr: pd.Series, n: int) -> pd.Series:
    """`n`-period exponential moving average."""
    return pd.Series(arr).ewm(span=n, adjust=False).mean()


def RSI(arr: pd.Series, n: int) -> pd.Series:
    """`n`-period Relative Strength Index using Wilder's smoothing.

    Robust to edge cases: the NaN from the leading `diff()` diff is masked,
    and average-loss of zero (a relentless uptrend) yields RSI = 100 rather
    than a NaN/inf from a division by zero.
    """
    delta = pd.Series(arr).diff()
    gain = delta.clip(lower=0.0)
    loss = -delta.clip(upper=0.0)
    # Wilder smoothing: ewm(com=n-1) == alpha=1/n, the standard Wilder RSI.
    avg_gain = gain.ewm(alpha=1 / n, adjust=False, min_periods=n).mean()
    avg_loss = loss.ewm(alpha=1 / n, adjust=False, min_periods=n).mean()
    rs = avg_gain / avg_loss
    rsi = 100 - (100 / (1 + rs))
    # Clamp the "all gains, no losses" case to exactly 100.
    rsi[avg_loss == 0] = 100.0
    return rsi


def MACD(arr: pd.Series, fast: int, slow: int, signal: int) -> Tuple[pd.Series, pd.Series]:
    """Moving Average Convergence Divergence. Returns (macd line, signal line)."""
    fast_ema = pd.Series(arr).ewm(span=fast, adjust=False).mean()
    slow_ema = pd.Series(arr).ewm(span=slow, adjust=False).mean()
    macd_line = fast_ema - slow_ema
    signal_line = macd_line.ewm(span=signal, adjust=False).mean()
    return macd_line, signal_line


def BOLL(arr: pd.Series, n: int, k: float) -> Tuple[pd.Series, pd.Series, pd.Series]:
    """Bollinger Bands. Returns (upper, middle=SMA, lower)."""
    s = pd.Series(arr)
    mid = s.rolling(n).mean()
    std = s.rolling(n).std(ddof=0)
    upper = mid + k * std
    lower = mid - k * std
    return upper, mid, lower


# ─────────────────────────────────────────────────────────────────────────────
# Strategies
# ─────────────────────────────────────────────────────────────────────────────
class SmaCross(Strategy):
    """Simple moving-average crossover — long when fast crosses above slow."""
    n1 = 10
    n2 = 20

    def init(self):
        price = self.data.Close
        self.ma1 = self.I(SMA, price, self.n1)
        self.ma2 = self.I(SMA, price, self.n2)

    def next(self):
        if crossover(self.ma1, self.ma2):
            self.position.close()
            self.buy()
        elif crossover(self.ma2, self.ma1):
            self.position.close()
            self.sell()


class EmaCross(Strategy):
    """Exponential moving-average crossover."""
    n1 = 12
    n2 = 26

    def init(self):
        price = self.data.Close
        self.ema1 = self.I(EMA, price, self.n1)
        self.ema2 = self.I(EMA, price, self.n2)

    def next(self):
        if crossover(self.ema1, self.ema2):
            self.position.close()
            self.buy()
        elif crossover(self.ema2, self.ema1):
            self.position.close()
            self.sell()


class RsiOscillator(Strategy):
    """RSI mean-reversion — buy oversold rebound, exit on overbought."""
    n_rsi = 14
    lower_bound = 30
    upper_bound = 70

    def init(self):
        self.rsi = self.I(RSI, self.data.Close, self.n_rsi)

    def next(self):
        if crossover(self.rsi, self.lower_bound):
            self.position.close()
            self.buy()
        elif crossover(self.rsi, self.upper_bound) or crossover(self.upper_bound, self.rsi):
            if self.position:
                self.position.close()


class MacdCross(Strategy):
    """MACD signal-line crossover."""
    fast = 12
    slow = 26
    signal = 9

    def init(self):
        self.macd, self.signal_line = self.I(
            MACD, self.data.Close, self.fast, self.slow, self.signal
        )

    def next(self):
        if crossover(self.macd, self.signal_line):
            self.position.close()
            self.buy()
        elif crossover(self.signal_line, self.macd):
            self.position.close()
            self.sell()


class BollingerReversion(Strategy):
    """Bollinger Bands mean-reversion — buy at lower band, exit at middle band."""
    n = 20
    k = 2.0

    def init(self):
        self.upper, self.mid, self.lower = self.I(
            BOLL, self.data.Close, self.n, self.k
        )

    def next(self):
        if crossover(self.lower, self.data.Close) and not self.position:
            self.buy()
        elif self.data.Close[-1] > self.mid[-1] and self.position:
            self.position.close()


class AtrTrailing(TrailingStrategy):
    """ATR trailing-stop trend follower (reuses backtesting.lib.TrailingStrategy)."""
    n_atr = 6

    def init(self):
        super().init()
        super().set_trailing_sl(self.n_atr)
        self.ema = self.I(EMA, self.data.Close, 50)

    def next(self):
        super().next()
        if not self.position and crossover(self.data.Close, self.ema):
            self.buy()


STRATEGIES: Dict[str, Type[Strategy]] = {
    "SMA Cross": SmaCross,
    "EMA Cross": EmaCross,
    "RSI Oscillator": RsiOscillator,
    "MACD Cross": MacdCross,
    "Bollinger Bands": BollingerReversion,
    "ATR Trailing Stop": AtrTrailing,
}


# Per-strategy configurable parameters: (key, label, min, max, default, step)
PARAM_SPEC: Dict[str, list] = {
    "SMA Cross": [
        ("n1", "Fast SMA period", 2, 200, 10, 1),
        ("n2", "Slow SMA period", 2, 400, 20, 1),
    ],
    "EMA Cross": [
        ("n1", "Fast EMA period", 2, 200, 12, 1),
        ("n2", "Slow EMA period", 2, 400, 26, 1),
    ],
    "RSI Oscillator": [
        ("n_rsi", "RSI period", 2, 100, 14, 1),
        ("lower_bound", "Oversold (buy below)", 1, 50, 30, 1),
        ("upper_bound", "Overbought (sell above)", 50, 99, 70, 1),
    ],
    "MACD Cross": [
        ("fast", "Fast EMA", 2, 100, 12, 1),
        ("slow", "Slow EMA", 2, 200, 26, 1),
        ("signal", "Signal EMA", 2, 100, 9, 1),
    ],
    "Bollinger Bands": [
        ("n", "SMA period", 2, 200, 20, 1),
        ("k", "Std-dev multiplier", 0.5, 4.0, 2.0, 0.1),
    ],
    "ATR Trailing Stop": [
        ("n_atr", "ATR multiple", 1.0, 30.0, 6.0, 0.5),
    ],
}

STRATEGY_INFO = {
    "SMA Cross": "Long when the fast simple moving average crosses above the slow one; exits (and shorts) on the opposite cross.",
    "EMA Cross": "Same as SMA Cross but using exponential moving averages — more responsive to recent prices.",
    "RSI Oscillator": "Mean-reversion: buy when RSI crosses back above the oversold level; exit when it reaches the overbought level.",
    "MACD Cross": "Long when the MACD line crosses above its signal line; exits on the opposite cross.",
    "Bollinger Bands": "Mean-reversion: buy when price dips below the lower band; exit when it reverts to the middle band.",
    "ATR Trailing Stop": "Trend follower that rides price with a trailing stop set n×ATR away, entering on an uptrend signal.",
}


# ─────────────────────────────────────────────────────────────────────────────
# Cached data fetch
# ─────────────────────────────────────────────────────────────────────────────
@st.cache_data(show_spinner=False, ttl=3600)
def fetch_data(symbol: str, start: datetime.date, end: datetime.date) -> pd.DataFrame:
    """Download OHLCV data from Yahoo Finance with resilient multi-tier fallbacks."""
    sym = symbol.strip().upper()
    data = None

    # Tier 1: standard yf.download
    try:
        data = yf.download(sym, start=start, end=end, progress=False, auto_adjust=True)
        if data is not None and not data.empty:
            if isinstance(data.columns, pd.MultiIndex):
                data.columns = data.columns.get_level_values(0)
            data = data.dropna(subset=["Open", "High", "Low", "Close"])
    except Exception:
        data = None

    # Tier 2: yf.Ticker history (uses v8 chart endpoint)
    if data is None or data.empty:
        try:
            ticker = yf.Ticker(sym)
            data = ticker.history(start=start, end=end, auto_adjust=True)
            if data is not None and not data.empty:
                if isinstance(data.columns, pd.MultiIndex):
                    data.columns = data.columns.get_level_values(0)
                data = data.dropna(subset=["Open", "High", "Low", "Close"])
        except Exception:
            data = None

    # Tier 3: Direct HTTPS query to Yahoo Finance Chart API with browser User-Agent
    if data is None or data.empty:
        try:
            start_ts = int(datetime.datetime.combine(start, datetime.time.min).timestamp())
            end_ts = int(datetime.datetime.combine(end, datetime.time.max).timestamp())
            url = f"https://query1.finance.yahoo.com/v8/finance/chart/{sym}?period1={start_ts}&period2={end_ts}&interval=1d"
            req = urllib.request.Request(
                url,
                headers={
                    "User-Agent": (
                        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                        "AppleWebKit/537.36 (KHTML, like Gecko) "
                        "Chrome/120.0.0.0 Safari/537.36"
                    )
                },
            )
            with urllib.request.urlopen(req, timeout=12) as resp:
                raw = json.loads(resp.read().decode("utf-8"))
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
        return pd.DataFrame()

    data = data.rename(columns=lambda c: str(c).capitalize())
    needed = ["Open", "High", "Low", "Close"]
    if not all(col in data.columns for col in needed):
        return pd.DataFrame()
    return data


# ─────────────────────────────────────────────────────────────────────────────
# Run model — separated so caching keys are stable and hashable
# ─────────────────────────────────────────────────────────────────────────────
@st.cache_data(show_spinner=False)
def run_backtest(
    _data: pd.DataFrame,
    strategy_key: str,
    **params,
) -> pd.Series:
    """Instantiate the strategy class and run the backtest.

    The leading underscore on `_data` excludes the (unhashable-by-Frame)
    DataFrame's identity from the cache key — Streamlit hashes its value.
    """
    strategy_cls = STRATEGIES[strategy_key]
    # Ensure integer params stay integers.
    int_params = {"n1", "n2", "n_rsi", "lower_bound", "upper_bound",
                  "fast", "slow", "signal", "n"}
    kwargs = {k: (int(v) if k in int_params else v) for k, v in params.items()}
    cash = kwargs.pop("cash")
    commission = kwargs.pop("commission")
    bt = FractionalBacktest(
        _data, strategy_cls,
        cash=cash, commission=commission,
        exclusive_orders=True, finalize_trades=True,
    )
    return bt.run(**kwargs)


# ─────────────────────────────────────────────────────────────────────────────
# UI helpers
# ─────────────────────────────────────────────────────────────────────────────
def fmt_pct(v, sign=False):
    if v is None or pd.isna(v):
        return "—"
    s = "+" if sign and v >= 0 else ""
    return f"{s}{v:,.2f}%"


def kpi_card(col, label, value, sub=None, tone=None):
    tone_cls = "pill-pos" if tone == "pos" else "pill-neg" if tone == "neg" else ""
    tone_color = PALETTE["positive"] if tone == "pos" else PALETTE["negative"] if tone == "neg" else PALETTE["text"]
    sub_html = (
        f"<div class='sub {tone_cls}' style='color:{tone_color}'>{sub}</div>"
        if sub is not None else "")
    col.markdown(
        f"""
        <div class='ts-kpi'>
            <div class='label'>{label}</div>
            <div class='value' style='color:{tone_color if tone else PALETTE["text"]}'>{value}</div>
            {sub_html}
        </div>
        """,
        unsafe_allow_html=True,
    )


def plotly_layout(fig: go.Figure, title: str = ""):
    """Apply the consistent dark/light themed layout to a Plotly figure."""
    grid = PALETTE["grid"]
    hover_bg = "#111420" if DARK else "#ffffff"
    hover_border = "rgba(0, 240, 255, 0.4)" if DARK else "rgba(0, 136, 204, 0.3)"
    hover_text_color = "#ffffff" if DARK else "#0f172a"

    fig.update_layout(
        template="plotly_dark" if DARK else "plotly_white",
        title=dict(
            text=f"<b>{title}</b>",
            font=dict(size=13, color=PALETTE["text"]),
            x=0.01,
            y=0.96,
        ),
        margin=dict(l=45, r=45, t=45, b=35),
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        font=dict(
            family="-apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif",
            color=PALETTE["text_muted"],
            size=11,
        ),
        hovermode="x unified",
        hoverlabel=dict(
            bgcolor=hover_bg,
            bordercolor=hover_border,
            font=dict(color=hover_text_color, size=12),
            namelength=-1,
        ),
        legend=dict(
            orientation="h",
            yanchor="bottom",
            y=1.02,
            xanchor="right",
            x=1,
            font=dict(size=10),
            bgcolor="rgba(0,0,0,0)",
        ),
    )
    fig.update_xaxes(
        showgrid=True,
        gridwidth=1,
        gridcolor=grid,
        showline=False,
        tickfont=dict(size=10),
        showspikes=True,
        spikemode="across",
        spikesnap="cursor",
        spikethickness=1,
        spikedash="dash",
        spikecolor=hover_border,
    )
    fig.update_yaxes(
        showgrid=True,
        gridwidth=1,
        gridcolor=grid,
        showline=False,
        tickfont=dict(size=10),
        zeroline=False,
    )


def equity_chart(equity_curve: pd.DataFrame, buy_hold_ret: pd.Series, curr_sym: str = "$") -> go.Figure:
    eq = equity_curve["Equity"]
    dd = equity_curve["DrawdownPct"] * 100
    fig = go.Figure()
    fig.add_trace(go.Scatter(
        x=eq.index, y=eq.values, name="Strategy equity",
        line=dict(color=PALETTE["primary"], width=2), fill="tozeroy",
        fillcolor="rgba(0, 240, 255, 0.08)" if DARK else "rgba(0, 136, 204, 0.08)",
        hovertemplate=f"Strategy equity: {curr_sym}%{{y:,.2f}}<extra></extra>",
    ))
    fig.add_trace(go.Scatter(
        x=dd.index, y=dd.values, name="Drawdown", yaxis="y2",
        line=dict(color=PALETTE["negative"], width=1.5, dash="dot"),
        fill="tozeroy",
        fillcolor="rgba(255, 0, 60, 0.12)" if DARK else "rgba(217, 4, 41, 0.12)",
        hovertemplate="Drawdown: %{y:.2f}%<extra></extra>",
    ))
    plotly_layout(fig, f"Equity Curve & Drawdown ({curr_sym.strip()})")
    fig.update_layout(yaxis=dict(title=dict(text=f"Equity ({curr_sym.strip()})", font=dict(size=10))),
                      yaxis2=dict(overlaying="y", side="right",
                                  title=dict(text="Drawdown %", font=dict(size=10)),
                                  showgrid=False, tickfont=dict(size=10)))
    return fig


def price_chart(
    data: pd.DataFrame,
    trades: pd.DataFrame,
    curr_sym: str = "$",
    strategy_name: str = "",
    params: dict = None,
) -> go.Figure:
    """Render interactive price chart with dynamic strategy indicators, overlays, and subplots."""
    params = params or {}
    has_sub = strategy_name in ("RSI Oscillator", "MACD Cross")

    if has_sub:
        fig = make_subplots(
            rows=2, cols=1, shared_xaxes=True,
            vertical_spacing=0.06,
            row_heights=[0.72, 0.28],
        )
    else:
        fig = go.Figure()

    def add_tr(tr, row=None):
        if has_sub and row is not None:
            fig.add_trace(tr, row=row, col=1)
        else:
            fig.add_trace(tr)

    # 1. Main Price Line
    add_tr(go.Scatter(
        x=data.index, y=data["Close"], name="Close",
        line=dict(color=PALETTE["neutral"], width=1.4),
        hovertemplate=f"Close: {curr_sym}%{{y:,.2f}}<extra></extra>",
    ), row=1 if has_sub else None)

    # 2. Strategy Indicator Overlays
    if strategy_name == "SMA Cross":
        n1 = int(params.get("n1", 10))
        n2 = int(params.get("n2", 20))
        ma1 = SMA(data["Close"], n1)
        ma2 = SMA(data["Close"], n2)
        add_tr(go.Scatter(
            x=data.index, y=ma1, name=f"SMA ({n1})",
            line=dict(color=PALETTE["primary"], width=1.5),
            hovertemplate=f"SMA ({n1}): {curr_sym}%{{y:,.2f}}<extra></extra>",
        ), row=1 if has_sub else None)
        add_tr(go.Scatter(
            x=data.index, y=ma2, name=f"SMA ({n2})",
            line=dict(color="#f59e0b", width=1.5),
            hovertemplate=f"SMA ({n2}): {curr_sym}%{{y:,.2f}}<extra></extra>",
        ), row=1 if has_sub else None)

    elif strategy_name == "EMA Cross":
        n1 = int(params.get("n1", 12))
        n2 = int(params.get("n2", 26))
        ema1 = EMA(data["Close"], n1)
        ema2 = EMA(data["Close"], n2)
        add_tr(go.Scatter(
            x=data.index, y=ema1, name=f"EMA ({n1})",
            line=dict(color=PALETTE["primary"], width=1.5),
            hovertemplate=f"EMA ({n1}): {curr_sym}%{{y:,.2f}}<extra></extra>",
        ), row=1 if has_sub else None)
        add_tr(go.Scatter(
            x=data.index, y=ema2, name=f"EMA ({n2})",
            line=dict(color="#f59e0b", width=1.5),
            hovertemplate=f"EMA ({n2}): {curr_sym}%{{y:,.2f}}<extra></extra>",
        ), row=1 if has_sub else None)

    elif strategy_name == "Bollinger Bands":
        n = int(params.get("n", 20))
        k = float(params.get("k", 2.0))
        upper, mid, lower = BOLL(data["Close"], n, k)
        add_tr(go.Scatter(
            x=data.index, y=upper, name=f"Upper Band ({k}σ)",
            line=dict(color="rgba(0, 240, 255, 0.45)", width=1, dash="dash"),
            hovertemplate=f"Upper: {curr_sym}%{{y:,.2f}}<extra></extra>",
        ), row=1 if has_sub else None)
        add_tr(go.Scatter(
            x=data.index, y=mid, name=f"Middle SMA ({n})",
            line=dict(color="#f59e0b", width=1.2),
            hovertemplate=f"Middle: {curr_sym}%{{y:,.2f}}<extra></extra>",
        ), row=1 if has_sub else None)
        add_tr(go.Scatter(
            x=data.index, y=lower, name=f"Lower Band ({k}σ)",
            line=dict(color="rgba(0, 240, 255, 0.45)", width=1, dash="dash"),
            fill="tonexty", fillcolor="rgba(0, 240, 255, 0.05)" if DARK else "rgba(0, 136, 204, 0.05)",
            hovertemplate=f"Lower: {curr_sym}%{{y:,.2f}}<extra></extra>",
        ), row=1 if has_sub else None)

    elif strategy_name == "ATR Trailing Stop":
        ema50 = EMA(data["Close"], 50)
        add_tr(go.Scatter(
            x=data.index, y=ema50, name="EMA (50)",
            line=dict(color=PALETTE["primary"], width=1.4),
            hovertemplate=f"EMA (50): {curr_sym}%{{y:,.2f}}<extra></extra>",
        ), row=1 if has_sub else None)

    # 3. Trade Entry / Exit Markers
    if trades is not None and not trades.empty:
        longs = trades[trades["Size"] > 0]
        shorts = trades[trades["Size"] < 0]
        if not longs.empty:
            add_tr(go.Scatter(
                x=longs["EntryTime"], y=longs["EntryPrice"], name="Long entry",
                mode="markers", marker=dict(symbol="triangle-up", size=11,
                                            color=PALETTE["positive"], line_width=1),
                hovertemplate=f"Long entry: {curr_sym}%{{y:,.2f}}<extra></extra>",
            ), row=1 if has_sub else None)
            add_tr(go.Scatter(
                x=longs["ExitTime"], y=longs["ExitPrice"], name="Long exit",
                mode="markers", marker=dict(symbol="x", size=9, color=PALETTE["positive"]),
                hovertemplate=f"Long exit: {curr_sym}%{{y:,.2f}}<extra></extra>",
            ), row=1 if has_sub else None)
        if not shorts.empty:
            add_tr(go.Scatter(
                x=shorts["EntryTime"], y=shorts["EntryPrice"], name="Short entry",
                mode="markers", marker=dict(symbol="triangle-down", size=11,
                                            color=PALETTE["negative"], line_width=1),
                hovertemplate=f"Short entry: {curr_sym}%{{y:,.2f}}<extra></extra>",
            ), row=1 if has_sub else None)
            add_tr(go.Scatter(
                x=shorts["ExitTime"], y=shorts["ExitPrice"], name="Short exit",
                mode="markers", marker=dict(symbol="x", size=9, color=PALETTE["negative"]),
                hovertemplate=f"Short exit: {curr_sym}%{{y:,.2f}}<extra></extra>",
            ), row=1 if has_sub else None)

    # 4. Strategy Subplots (RSI & MACD)
    if strategy_name == "RSI Oscillator":
        n_rsi = int(params.get("n_rsi", 14))
        lb = float(params.get("lower_bound", 30))
        ub = float(params.get("upper_bound", 70))
        rsi_vals = RSI(data["Close"], n_rsi)

        fig.add_trace(go.Scatter(
            x=data.index, y=rsi_vals, name=f"RSI ({n_rsi})",
            line=dict(color="#a855f7", width=1.5),
            hovertemplate="RSI: %{y:.2f}<extra></extra>",
        ), row=2, col=1)
        fig.add_hline(y=ub, line_dash="dash", line_color="rgba(255, 0, 60, 0.6)",
                      annotation_text=f"Overbought ({ub:.0f})", annotation_position="top right", row=2, col=1)
        fig.add_hline(y=lb, line_dash="dash", line_color="rgba(0, 240, 100, 0.6)",
                      annotation_text=f"Oversold ({lb:.0f})", annotation_position="bottom right", row=2, col=1)
        fig.update_yaxes(range=[0, 100], title_text="RSI", row=2, col=1)

    elif strategy_name == "MACD Cross":
        fast = int(params.get("fast", 12))
        slow = int(params.get("slow", 26))
        sig = int(params.get("signal", 9))
        macd_line, sig_line = MACD(data["Close"], fast, slow, sig)
        hist = macd_line - sig_line

        hist_colors = [PALETTE["positive"] if h >= 0 else PALETTE["negative"] for h in hist]
        fig.add_trace(go.Bar(
            x=data.index, y=hist, name="MACD Hist",
            marker=dict(color=hist_colors),
            hovertemplate="Hist: %{y:,.2f}<extra></extra>",
        ), row=2, col=1)
        fig.add_trace(go.Scatter(
            x=data.index, y=macd_line, name="MACD",
            line=dict(color=PALETTE["primary"], width=1.4),
            hovertemplate="MACD: %{y:,.2f}<extra></extra>",
        ), row=2, col=1)
        fig.add_trace(go.Scatter(
            x=data.index, y=sig_line, name="Signal",
            line=dict(color="#f59e0b", width=1.4),
            hovertemplate="Signal: %{y:,.2f}<extra></extra>",
        ), row=2, col=1)
        fig.update_yaxes(title_text="MACD", row=2, col=1)

    chart_title = f"Price & Trade Markers ({curr_sym.strip()})"
    if strategy_name:
        chart_title = f"{strategy_name} — {chart_title}"
    plotly_layout(fig, chart_title)

    if has_sub:
        fig.update_layout(yaxis=dict(title=dict(text=f"Price ({curr_sym.strip()})", font=dict(size=10))))
    else:
        fig.update_layout(yaxis=dict(title=dict(text=f"Price ({curr_sym.strip()})", font=dict(size=10))))

    return fig


# ─────────────────────────────────────────────────────────────────────────────
# Sidebar
# ─────────────────────────────────────────────────────────────────────────────
with st.sidebar:
    st.markdown("## TradeSim")

    st.markdown("---")

    st.markdown("#### Data Source")
    popular_tickers = [
        "AAPL", "MSFT", "NVDA", "GOOGL", "AMZN", "META", "TSLA", "BRK-B",
        "SPY", "QQQ", "DIA", "IWM", 
        "BTC-USD", "ETH-USD", "SOL-USD",
        "EURUSD=X", "JPY=X", "GBPUSD=X",
        "GC=F", "CL=F", "NG=F", "Custom Symbol..."
    ]
    selected_ticker = st.selectbox(
        "Symbol", popular_tickers, index=0,
        help="Type to search for a popular symbol, or select 'Custom Symbol...' to enter your own."
    )
    if selected_ticker == "Custom Symbol...":
        symbol = st.text_input("Enter Custom Symbol", value="")
    else:
        symbol = selected_ticker
        
    dcol1, dcol2 = st.columns(2)
    start_date = dcol1.date_input("Start", value=datetime.date.today() - datetime.timedelta(days=365 * 2))
    end_date = dcol2.date_input("End", value=datetime.date.today())

    st.markdown("#### Strategy")
    strategy_name = st.selectbox(
        "Strategy", list(STRATEGIES.keys()),
        help=STRATEGY_INFO.get(list(STRATEGIES.keys())[0], ""),
    )
    st.caption(STRATEGY_INFO.get(strategy_name, ""))

    # Dynamic parameter inputs
    params: Dict[str, float] = {}
    if strategy_name in PARAM_SPEC:
        st.markdown("#### Parameters")
        for key, label, mn, mx, default, step in PARAM_SPEC[strategy_name]:
            params[key] = st.number_input(label, min_value=mn, max_value=mx,
                                           value=default, step=step, key=f"p_{strategy_name}_{key}")

    # ── Currency State & Synchronization ─────────────────────────────────────
    if "active_currency" not in st.session_state:
        st.session_state["active_currency"] = init_currency()
    else:
        url_curr = st.query_params.get("currency")
        if url_curr in CURRENCIES and url_curr != st.session_state["active_currency"]:
            st.session_state["active_currency"] = url_curr

    curr_keys = list(CURRENCIES.keys())
    active_curr_name = st.session_state["active_currency"]
    if active_curr_name not in curr_keys:
        active_curr_name = DEFAULT_CURRENCY
        st.session_state["active_currency"] = DEFAULT_CURRENCY

    def on_sidebar_currency_change():
        new_c = st.session_state.get("sidebar_curr_widget")
        if new_c in CURRENCIES:
            st.session_state["active_currency"] = new_c
            st.query_params["currency"] = new_c

    def on_popover_currency_change():
        new_c = st.session_state.get("popover_curr_widget")
        if new_c in CURRENCIES:
            st.session_state["active_currency"] = new_c
            st.query_params["currency"] = new_c

    st.markdown("#### Capital & Currency")
    curr_idx = curr_keys.index(active_curr_name)
    st.selectbox(
        "Display Currency",
        curr_keys,
        index=curr_idx,
        key="sidebar_curr_widget",
        on_change=on_sidebar_currency_change,
        help="Select the currency for pricing, capital, equity, and performance calculations.",
    )

    curr_info = CURRENCIES[st.session_state["active_currency"]]
    curr_sym = curr_info["symbol"]
    curr_code = curr_info["code"]

    fx_rate = get_fx_rate(curr_code)
    if curr_code != "USD":
        st.caption(f"💱 Live Rate: 1 USD ≈ {fx_rate:,.2f} {curr_code}")

    cash = st.number_input(f"Initial cash ({curr_sym.strip()})", min_value=1.0, value=10000.0, step=100.0)
    commission = st.number_input("Commission (%)", min_value=0.0, max_value=1.0,
                                 value=0.02, step=0.01,
                                 help="Charged per trade as a fraction of trade value. "
                                      "0.02% is typical for modern discount brokers.") / 100.0

    run_btn = st.button("Run Backtest 🚀", type="primary")


# ─────────────────────────────────────────────────────────────────────────────
# Header
# ─────────────────────────────────────────────────────────────────────────────
hdr_col1, hdr_col2 = st.columns([11, 1])
with hdr_col1:
    st.markdown(
        f"""
        <div class='ts-header'>
            <h1>📈 TradeSim <span style='color:{PALETTE['primary']}'>Backtesting</span> <span style='font-size:0.75rem; vertical-align:middle; margin-left:0.5rem; padding:0.2rem 0.6rem; border-radius:999px; border:1px solid {PALETTE["border"]}; background:{PALETTE["bg_card"]}; color:{PALETTE["primary"]}; font-weight:600;'>{curr_code} ({curr_sym.strip()})</span></h1>
            <p>Test trading strategies on any symbol — stocks, futures, forex, or crypto — with zero code.</p>
       </div>
        """,
        unsafe_allow_html=True,
    )

with hdr_col2:
    st.markdown("<div style='text-align: right; padding-top: 0.6rem;'>", unsafe_allow_html=True)
    with st.popover("⋮", help="Settings & menu"):
        st.markdown("##### 🎨 Theme")
        theme_choice = st.radio(
            "Theme",
            options=["🌙 Dark", "☀️ Light", "🖥️ System"],
            index=2 if THEME_RAW == "system" else (0 if DARK else 1),
            label_visibility="collapsed",
            horizontal=True,
            key="theme_radio",
        )

        if theme_choice == "🌙 Dark":
            new_theme_raw = "dark"
        elif theme_choice == "☀️ Light":
            new_theme_raw = "light"
        else:
            new_theme_raw = "system"

        if new_theme_raw != THEME_RAW:
            st.query_params["theme"] = new_theme_raw
            st.query_params.pop("resolved_theme", None)
            st.rerun()

        st.markdown("---")
        st.markdown("##### 💵 Currency")
        pop_idx = curr_keys.index(active_curr_name)
        st.selectbox(
            "Currency",
            curr_keys,
            index=pop_idx,
            key="popover_curr_widget",
            on_change=on_popover_currency_change,
            label_visibility="collapsed",
        )

        st.markdown("---")
        st.markdown("##### ℹ️ About")
        st.caption("TradeSim — Professional backtesting dashboard.")
        st.caption("Powered by backtesting.py & Yahoo Finance.")
    st.markdown("</div>", unsafe_allow_html=True)

# ─────────────────────────────────────────────────────────────────────────────
# Validation + execution
# ─────────────────────────────────────────────────────────────────────────────
if run_btn:
    errors = []
    if not symbol.strip():
        errors.append("Symbol cannot be empty.")
    if start_date >= end_date:
        errors.append("Start date must be before end date.")
    if "n1" in params and "n2" in params and params["n1"] >= params["n2"]:
        errors.append("Fast period must be smaller than slow period (SMA/EMA Cross).")
    if "lower_bound" in params and "upper_bound" in params \
            and params["lower_bound"] >= params["upper_bound"]:
        errors.append("Oversold level must be below overbought level (RSI).")
    if errors:
        for e in errors:
            st.error(f"⚠️ {e}")
        st.stop()

    with st.spinner(f"Fetching {symbol.strip().upper()}…"):
        raw_data = fetch_data(symbol.strip().upper(), start_date, end_date)
        if raw_data.empty:
            st.error(f"No data found for **{symbol.strip().upper()}** in that range. "
                     "Check the ticker and dates, then try again.")
            st.stop()

    active_fx = get_fx_rate(curr_code)

    # Sanity: ensure enough bars for the longest lookback among selected params.
    max_lookback = max([int(v) for k, v in params.items() if k in
                        {"n1", "n2", "n_rsi", "fast", "slow", "signal", "n"}] + [2])
    if len(raw_data) <= max_lookback:
        st.warning(
            f"Only {len(raw_data)} bars of data available — strategies with a "
            f"{max_lookback}-bar lookback need more history. Widen the date range."
        )

    run_args = dict(params)
    cash_entered = float(cash)
    # Convert user cash to USD base cash for the backtest engine
    cash_usd = (cash_entered / active_fx) if active_fx > 0 else cash_entered
    run_args["cash"] = cash_usd
    run_args["commission"] = float(commission)

    with st.spinner("Running strategy…"):
        try:
            stats = run_backtest(raw_data, strategy_name, **run_args)
        except Exception as e:
            st.error(f"Backtest failed: {e}")
            st.stop()

    strategy_cls = STRATEGIES[strategy_name]
    base_trades: pd.DataFrame = stats["_trades"].copy()
    base_equity_curve: pd.DataFrame = stats["_equity_curve"].copy()

    # ── Persist base (USD) results in session for dynamic currency switching ──
    st.session_state["raw_data_usd"] = raw_data.copy()
    st.session_state["stats"] = stats
    st.session_state["base_trades"] = base_trades
    st.session_state["base_equity_curve"] = base_equity_curve
    st.session_state["strategy_name"] = strategy_name
    st.session_state["symbol"] = symbol.strip().upper()
    st.session_state["run_params"] = dict(params)
    st.session_state["cash_entered"] = cash_entered
    st.session_state["commission"] = float(commission)


# ─────────────────────────────────────────────────────────────────────────────
# Results (render whenever a backtest has been run in this session)
# ─────────────────────────────────────────────────────────────────────────────
if "stats" in st.session_state:
    stats: pd.Series = st.session_state["stats"]
    strategy_name = st.session_state["strategy_name"]
    sym = st.session_state["symbol"]

    # Active selected currency & current live FX rate
    active_fx = get_fx_rate(curr_code)

    # Dynamically scale data prices from base USD data according to active currency
    raw_data_usd = st.session_state.get("raw_data_usd")
    if raw_data_usd is None or raw_data_usd.empty:
        raw_data_usd = st.session_state.get("data", pd.DataFrame())

    disp_data = raw_data_usd.copy()
    if abs(active_fx - 1.0) > 1e-6:
        for col in ["Open", "High", "Low", "Close"]:
            if col in disp_data.columns:
                disp_data[col] = disp_data[col] * active_fx

    # Dynamically scale base USD equity curve according to active currency
    base_eq = st.session_state.get("base_equity_curve", st.session_state.get("equity_curve", pd.DataFrame()))
    disp_equity_curve = base_eq.copy()
    if abs(active_fx - 1.0) > 1e-6:
        disp_equity_curve["Equity"] = disp_equity_curve["Equity"] * active_fx

    # Dynamically scale base USD trades according to active currency
    base_tr = st.session_state.get("base_trades", st.session_state.get("trades", pd.DataFrame()))
    disp_trades = base_tr.copy()
    if not disp_trades.empty and abs(active_fx - 1.0) > 1e-6:
        disp_trades["EntryPrice"] = disp_trades["EntryPrice"] * active_fx
        disp_trades["ExitPrice"] = disp_trades["ExitPrice"] * active_fx
        disp_trades["PnL"] = disp_trades["PnL"] * active_fx

    rate_str = f" · 1 USD ≈ {active_fx:,.2f} {curr_code}" if curr_code != "USD" else ""
    st.success(f"✅ Backtest complete — {sym} · {strategy_name} · {len(disp_data)} bars · Currency: {curr_code} ({curr_sym.strip()}){rate_str}")

    # ── KPI row ─────────────────────────────────────────────────────────────
    ret = float(stats.get("Return [%]", float("nan")))
    bh = float(stats.get("Buy & Hold Return [%]", float("nan")))
    sharpe = float(stats.get("Sharpe Ratio", float("nan")))
    mdd = float(stats.get("Max. Drawdown [%]", float("nan")))
    win = float(stats.get("Win Rate [%]", float("nan")))
    sqn = float(stats.get("SQN", float("nan")))
    sortino = float(stats.get("Sortino Ratio", float("nan")))
    calmar = float(stats.get("Calmar Ratio", float("nan")))
    n_trades = int(stats.get("# Trades", 0))
    pf = float(stats.get("Profit Factor", float("nan")))
    eq_final = float(stats.get("Equity Final [$]", float("nan"))) * active_fx

    k1, k2, k3, k4, k5, k6 = st.columns(6)
    kpi_card(k1, "Total Return", fmt_pct(ret, sign=True),
             sub=f"B&H {fmt_pct(bh, sign=True)}",
             tone="pos" if ret >= 0 else "neg")
    kpi_card(k2, "Equity Final", f"{curr_sym}{eq_final:,.0f}",
             sub=f"{n_trades} trades")
    kpi_card(k3, "Sharpe", f"{sharpe:.2f}", sub=f"Sortino {sortino:.2f}")
    kpi_card(k4, "Max Drawdown", fmt_pct(mdd),
             sub=f"Calmar {calmar:.2f}", tone="neg")
    kpi_card(k5, "Win Rate", fmt_pct(win),
             sub=f"PF {pf:.2f}", tone="pos" if win >= 50 else "neg")
    kpi_card(k6, "SQN", f"{sqn:.2f}",
             sub=("Strong" if sqn > 3 else "OK" if sqn > 2 else "Weak"))

    st.markdown("")

    # ── Tabs ────────────────────────────────────────────────────────────────
    tab1, tab2, tab3, tab4 = st.tabs(
        ["📊 Charts", "📋 Trades", "📈 Detailed Statistics", "🐚 Raw Plot"])

    with tab1:
        efig = equity_curve_chart = equity_chart(disp_equity_curve, stats, curr_sym=curr_sym)
        st.plotly_chart(efig, width="stretch", theme=None)

        run_params = st.session_state.get("run_params", {})
        pfig = price_chart(
            disp_data, disp_trades,
            curr_sym=curr_sym,
            strategy_name=strategy_name,
            params=run_params,
        )
        st.plotly_chart(pfig, width="stretch", theme=None)

        # Export buttons
        ex1, ex2 = st.columns(2)
        ex1.download_button(
            "⬇️ Download trades (CSV)",
            disp_trades.to_csv(index=False).encode("utf-8"),
            file_name=f"trades_{sym}_{strategy_name}_{curr_code}.csv", mime="text/csv",
        )
        ex2.download_button(
            "⬇️ Download equity curve (CSV)",
            disp_equity_curve.to_csv().encode("utf-8"),
            file_name=f"equity_{sym}_{strategy_name}_{curr_code}.csv", mime="text/csv",
        )

    with tab2:
        if disp_trades.empty:
            st.info("No completed trades for this run.")
        else:
            view = disp_trades[[
                "Size", "EntryTime", "EntryPrice", "ExitTime", "ExitPrice",
                "PnL", "ReturnPct", "Duration",
            ]].copy()
            view.columns = ["Size", "Entry", f"Entry ({curr_sym.strip()})", "Exit", f"Exit ({curr_sym.strip()})",
                            f"PnL ({curr_sym.strip()})", "Return %", "Duration"]
            # Streamlit's arrow serializer rejects pd.Timedelta; render Duration as string.
            if "Duration" in view.columns:
                view["Duration"] = view["Duration"].astype(str)
            st.dataframe(view, width="stretch", hide_index=True)

    with tab3:
        # Drop the private object columns; render the rest as a simple table.
        stats_df = stats.drop(
            labels=["_strategy", "_equity_curve", "_trades"], errors="ignore"
        ).to_frame("Value").reset_index().rename(columns={"index": "Metric"})
        
        for idx_row, row_val in stats_df.iterrows():
            m_name = str(row_val["Metric"])
            if "[$]" in m_name:
                try:
                    val_float = float(row_val["Value"])
                    stats_df.at[idx_row, "Value"] = f"{val_float * active_fx:,.2f}"
                except Exception:
                    pass

        # Update [$] in metric names to selected currency
        stats_df["Metric"] = stats_df["Metric"].str.replace("[$]", f"[{curr_code}]", regex=False)
        # Coerce every Value cell to string so Arrow can serialize the column
        # even when it contains mixed Timestamp/Timedelta/float/str.
        stats_df["Value"] = stats_df["Value"].astype(str)
        st.dataframe(stats_df, width="stretch", hide_index=True)

    with tab4:
        # Native backtesting.py Bokeh plot, embedded via a temp file.
        with st.spinner("Rendering native plot…"):
            try:
                strategy_cls = STRATEGIES[strategy_name]
                run_params = st.session_state.get("run_params", {})
                # Strip cash/commission; pass everything else as strategy kwargs.
                strat_kwargs = {k: v for k, v in run_params.items()
                                if k not in {"cash", "commission"}}
                bt = FractionalBacktest(
                    disp_data, strategy_cls,
                    cash=st.session_state.get("cash_entered", 10000.0),
                    commission=st.session_state.get("commission", 0.0),
                    exclusive_orders=True, finalize_trades=True,
                )
                bt.run(**strat_kwargs)
                with tempfile.NamedTemporaryFile(
                    suffix=".html", delete=False, mode="w", encoding="utf-8"
                ) as tf:
                    html_path = tf.name
                # Pass superimpose=False to prevent text overlapping in the Bokeh plot
                bt.plot(filename=html_path, open_browser=False, superimpose=False)
                with open(html_path, "r", encoding="utf-8") as f:
                    html_content = f.read()
                # Use st.html for embedding HTML properly in Streamlit
                # Wrap in a div to control height and scrolling if necessary
                st.html(f"<div style='height: 800px; overflow-y: auto;'>{html_content}</div>")
            except Exception as e:
                st.warning(f"Could not render native plot: {e}")

    st.markdown(
        f"""
        <div class='ts-foot'>
            TradeSim · data via Yahoo Finance · engine: backtesting.py
            · theme: {THEME_RAW}
        </div>
        """,
        unsafe_allow_html=True,
    )

else:
    st.markdown(
        f"""
        <div class='ts-card' style='text-align:center; padding: 3rem 1rem; margin-top: 2rem;'>
            <div style='font-size:3rem'>📈</div>
            <h3 style='color:{PALETTE['text']}; margin:.5rem 0;'>Configure a run in the sidebar</h3>
            <p style='color:{PALETTE['text_muted']}; max-width:520px; margin:0 auto;'>
                Pick a symbol, date range, and strategy, tweak the parameters,
                then hit <b>Run Backtest</b>. Cached data makes re-runs instant.
            </p>
        </div>
        """,
        unsafe_allow_html=True,
    )
