# TradeSim — Architecture & Math Reference

This document describes the system architecture, indicator formulas, performance metrics, deployment options, and request/response flow for the **TradeSim** backtesting dashboard.

---

## 1. System Architecture

The application uses a **View–Controller–Engine** pattern tailored for Streamlit:

| Layer | Role |
|-------|------|
| **View (Streamlit)** | Renders the sidebar (symbol, dates, strategy, parameters, capital), KPI cards, themed Plotly charts, trades table, detailed stats, and the embedded native Bokeh plot. Dark/light theme via `st.markdown` CSS injection. |
| **Controller (`app.py`)** | Validates inputs, calls cached `fetch_data()` and `run_backtest()`, persists results to `st.session_state`, and dispatches renders to tabs. |
| **Engine (`backtesting.py`)** | Computes indicators (via `self.I`), runs the broker bar-by-bar, fills orders, and computes the statistics `Series`. |
| **Visualisation (Plotly + Bokeh)** | Two layers: themed Plotly for first-class responsive charts; native Bokeh embedded in an iframe for the familiar `bt.plot()` output. |

```mermaid
graph TD
    A[User UI / Streamlit] -->|1. User Configuration| B(Controller / app.py)
    B -->|2. Fetch Data cached| C[yfinance API]
    C -->|3. Historical DataFrame| B
    B -->|4. Initialize Backtest| D[backtesting.py Engine]
    D -->|5. Run Strategy & Calculate Metrics| D
    D -->|6. Return Stats| B
    B -->|7a. Render Plotly charts| A
    B -->|7b. Embed Bokeh html| A
```

### State & Caching
- `fetch_data(symbol, start, end)` is `@st.cache_data(ttl=3600)` — Yahoo data is cached for an hour per `(symbol, range)` tuple.
- `run_backtest(data, strategy_key, **params)` is `@st.cache_data` — same `(data hash, strategy, params)` returns the cached `stats` `Series` instantly.
- `st.session_state` holds the last run's `stats`, `trades`, `equity_curve`, `data`, `strategy_name`, `symbol`, `run_params` so result tabs persist across re-runs.

### Theme System
- Theme selection stored in `st.query_params["theme"]` and persisted to `localStorage` via a tiny JS shim.
- PALETTE dictionary provides 9 colour tokens used by both CSS and Plotly layouts (`plotly_layout()` helper).
- Switching themes triggers `st.rerun()` so the entire UI re-paints.

---

## 2. Strategy Library

| Strategy | Class | Parameters |
|----------|-------|------------|
| SMA Cross | `SmaCross` | n1, n2 |
| EMA Cross | `EmaCross` | n1, n2 |
| RSI Oscillator | `RsiOscillator` | n_rsi, lower_bound, upper_bound |
| MACD Cross | `MacdCross` | fast, slow, signal |
| Bollinger Bands | `BollingerReversion` | n, k |
| ATR Trailing Stop | `AtrTrailing` (extends `TrailingStrategy`) | n_atr |

Each class declares its tunable parameters as class variables; the sidebar builds the editor from `PARAM_SPEC`. `run_backtest()` enforces integer typing for period-style parameters.

---

## 3. Mathematical Formulas

### 3.1 Indicators

#### Simple Moving Average (SMA)
Unweighted mean of the previous $n$ closes:
$$ SMA_n = \frac{1}{n}\sum_{i=0}^{n-1} p_{t-i} $$

#### Exponential Moving Average (EMA)
Recursive with span $\alpha = 2/(n+1)$:
$$ EMA_t = \alpha\, p_t + (1-\alpha)\, EMA_{t-1} $$

#### Relative Strength Index (RSI) — Wilder's smoothing
Average gains/losses use an EMA with $\alpha = 1/n$ (Wilder's smoothing), then:
$$ RS = \frac{\overline{\text{Gain}}}{\overline{\text{Loss}}} \quad\quad RSI = 100 - \frac{100}{1 + RS} $$
When $\overline{\text{Loss}}=0$ (sustained uptrend) the implementation clamps $RSI=100$ to avoid division-by-zero.

#### MACD
$$ MACD = EMA_{fast} - EMA_{slow} \quad\quad \text{Signal} = EMA_{\text{signal}}(MACD) $$
Enter long when `MACD` crosses above `Signal`; exit on opposite cross.

#### Bollinger Bands
$$ \text{Mid} = SMA_n \quad\quad \text{Upper} = Mid + k\sigma \quad\quad \text{Lower} = Mid - k\sigma $$
Mean-reversion: buy when price re-enters above the lower band; exit at the middle.

#### Average True Range (ATR) — Trailing Stop
$$ TR = \max\big(H-L,\, |H-C_{\text{prev}}|,\, |L-C_{\text{prev}}|\big) $$
$$ ATR = EMA_\alpha(TR),\ \alpha = 1/n $$
Stop-loss is set $n_{ATR} \times ATR$ behind price.

### 3.2 Performance Metrics

All metrics are computed by `backtesting._stats.compute_stats`.

**Total Return:**
$$ \text{Return} = \left(\frac{\text{Equity}_{\text{final}} - \text{Equity}_{\text{initial}}}{\text{Equity}_{\text{initial}}}\right) \times 100 $$

**Sharpe Ratio** (risk-free rate = 0 default; configurable via `lib.compute_stats(risk_free_rate=...)`):
$$ \text{Sharpe} = \frac{\bar{r}}{\sigma_r} $$

**Sortino Ratio:** like Sharpe but using downside deviation as the denominator.

**Maximum Drawdown:**
$$ \text{MaxDD} = \min_t \left(\frac{E_t - \max_{s\le t} E_s}{\max_{s\le t} E_s}\right) \times 100 $$

**Calmar Ratio:** `CAGR / |MaxDD|`.

**SQN (System Quality Number):**
$$ SQN = \frac{\sqrt{N} \cdot \mu_{\text{trade}}}{\sigma_{\text{trade}}} $$
where $N$ = number of trades, $\mu$/$\sigma$ are the mean/std of per-trade returns.

**Win Rate:** % of trades with positive PnL.

**Profit Factor:** $\sum \text{gains} / |\sum \text{losses}|$.

---

## 4. Infrastructure & Deployment

TradeSim is **stateless**, requires **no API keys, no database, no secrets**. The only outbound call is `yfinance` HTTPS to Yahoo.

### 4.1 Dependencies (`requirements_app.txt`)
| Package | Purpose |
|---------|---------|
| `streamlit` | Web framework |
| `yfinance` | Historical OHLCV data |
| `pandas`, `numpy` | Data manipulation |
| `backtesting` | Core backtesting engine |
| `bokeh` | Native `bt.plot()` renderer |
| `plotly` | Custom interactive charts |

> Streamlit serves its own React-based frontend — no Node.js required.

### 4.2 Deployment Options (full guide in `DEPLOYMENT.md`)
| Platform | Path |
|----------|------|
| **Docker** | `docker build -t tradesim . && docker run -p 8501:8501 tradesim` |
| **Streamlit Community Cloud** | Push to GitHub → `share.streamlit.io` → point at `app.py` |
| **Render / Railway / Fly.io / Heroku** | Trivial: `streamlit run app.py --server.port=$PORT` |
| **Self-hosted (systemd + nginx)** | Service unit + reverse proxy + certbot |

### 4.3 Health Check
`GET /_stcore/health` → `200 OK` once Streamlit is ready.

### 4.4 Environment Variables (optional)
| Var | Default | Purpose |
|-----|---------|---------|
| `TRADESIM_CACHE_TTL` | `3600` | Seconds to cache yfinance fetches |
| `TRADESIM_DEFAULT_THEME` | `dark` | Initial theme |

---

## 5. Request/Response Flow

1. **Initial Load (GET)** — Streamlit renders the sidebar and header; the "Configure a run" card is shown.
2. **User Interaction (WebSocket)** — Inputs change; session_state mutates; widget keys (`p_<strategy>_<param>`) preserve values when the strategy changes.
3. **Run Click** —
   1. Validate inputs (symbol, dates, parameter sanity).
   2. `fetch_data()` (cached) → Yahoo Finance.
   3. `run_backtest()` (cached) → `Backtest.run(**strategy_params)`.
   4. Pull `_trades`, `_equity_curve` from the returned `Series`.
   5. Cache into `st.session_state`; render tabs.
4. **Charting** —
   - **Plotly**: `equity_chart()` renders Strategy equity + drawdown on a twin y-axis; `price_chart()` renders close price with long/short entry/exit markers. Both use the `plotly_dark` or `plotly_white` template, themed via the `PALETTE` dict.
   - **Bokeh**: `bt.plot()` writes HTML to a `tempfile.NamedTemporaryFile`; embedded via `st.iframe()`.
5. **Export** — Trades and equity curve are downloaded via `st.download_button` as CSV.

---

## 6. Security

- No `eval`/`exec`/`subprocess`/`os.system`.
- No outbound network calls beyond `yfinance`.
- No `.env`, secrets, tokens, or credentials required.
- Strict input validation; failing-fast on invalid symbols/dates/parameters.