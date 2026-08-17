# TradeSim — Professional Backtesting Engine, SDK & REST API

An interactive, production-grade trading strategy backtesting dashboard built with **Streamlit** and **backtesting.py**, plus a **Python SDK** and **FastAPI REST API** with API key authentication and tiered rate limits for external developers.

Test strategies on any stocks, futures, forex, or crypto symbol — zero code required for the dashboard, or integrate programmatically via SDK/API.

---

## ✨ Features

| Category | Capabilities |
|----------|--------------|
| **Streamlit Dashboard** | Interactive web UI with 6 curated strategies, custom Plotly charts, CSV exports, dark/light theme |
| **Python SDK** | `tradesim` package — `BacktestRunner`, `fetch_data`, 8 vectorized indicators, 6 strategy classes |
| **REST API** | FastAPI server with 7 endpoints: backtest, data, strategies, indicators, admin (keys, usage) |
| **Auth & Rate Limits** | Bearer token auth, SHA-256 hashed keys, tiers: free (10/min), pro (100/min), enterprise (1000/min) |
| **Strategy Library** | SMA Cross, EMA Cross, RSI Oscillator, MACD Cross, Bollinger Bands, ATR Trailing Stop — fully configurable |
| **Data** | Yahoo Finance via `yfinance` (stocks, futures `ES=F`, forex `EURUSD=X`, crypto `BTC-USD`) — cached |
| **Charts** | Custom **Plotly** visualisations: equity curve + drawdown, price with entry/exit trade markers |
| **Native Plot** | Backtesting.py's Bokeh chart preserved in a dedicated tab |
| **Metrics** | 6 KPI cards: Total Return, Equity Final, Sharpe/Sortino, Max DD/Calmar, Win Rate/Profit Factor, SQN |
| **Exports** | Download trades & equity curve as CSV (dashboard); full JSON response (API) |
| **Theme** | Professional dark trading-desk default, persisted light/dark toggle |
| **Validation** | Input guards for symbol, date range, parameter sanity (n1 < n2, oversold < overbought) |
| **Caching** | `@st.cache_data` on data fetch & backtest runs — instant re-runs |

---

## 🚀 Quick Start

### 1. Streamlit Dashboard (No API needed)

```bash
# Clone
git clone https://github.com/<your-org>/tradesim.git
cd tradesim

# Create venv (recommended)
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate

# Install dashboard dependencies
pip install -r requirements.txt

# Run locally
streamlit run app.py
```

Open **http://localhost:8501**.

---

### 2. Python SDK

```bash
# SDK is included in the repo — just import it
from tradesim import BacktestRunner, fetch_data

data = fetch_data("AAPL", "2022-01-01", "2024-01-01")
result = BacktestRunner(data).run("SMA Cross", n1=10, n2=20)
print(result.stats["Return [%]"])
print(result.trades.head())
```

**SDK imports:**
```python
from tradesim import (
    # Indicators
    SMA, EMA, RSI, MACD, BOLL, ATR, crossover, crossunder,
    # Strategies
    SmaCross, EmaCross, RsiOscillator, MacdCross, BollingerReversion, AtrTrailing,
    STRATEGIES, PARAM_SPEC, STRATEGY_INFO,
    # Data & Backtest
    fetch_data, BacktestRunner, BacktestResult
)
```

---

### 3. REST API (FastAPI)

```bash
# Install API dependencies
pip install -r requirements_api.txt

# Initialize DB & create your first API key
python -m tradesim_api.keys create --tier pro --name "my-app"

# Start the API server
python -m tradesim_api.main
# → Running on http://0.0.0.0:8000
```

**API Endpoints:**

| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/v1/health` | Health check |
| GET | `/v1/strategies` | List all strategies with parameter schemas |
| GET | `/v1/indicators` | List available vectorized indicators |
| POST | `/v1/data` | Fetch OHLCV market data |
| POST | `/v1/backtest` | Execute a backtest |
| POST | `/v1/admin/keys` | Create a new API key (requires valid key) |
| GET | `/v1/admin/usage` | Usage stats for your key |

**Example API call:**
```bash
curl -X POST http://localhost:8000/v1/backtest \
  -H "Authorization: Bearer ts_pro_xxxxxxxxxxxx" \
  -H "Content-Type: application/json" \
  -d '{
    "symbol": "AAPL",
    "start": "2023-01-01",
    "end": "2023-12-31",
    "strategy": "SMA Cross",
    "params": {"n1": 10, "n2": 20}
  }'
```

**Python requests example:**
```python
import requests

API_KEY = "ts_pro_xxxxxxxxxxxx"
BASE = "http://localhost:8000"

r = requests.post(
    f"{BASE}/v1/backtest",
    headers={"Authorization": f"Bearer {API_KEY}"},
    json={
        "symbol": "AAPL",
        "start": "2023-01-01",
        "end": "2023-12-31",
        "strategy": "SMA Cross",
        "params": {"n1": 10, "n2": 20}
    }
)
print(r.json()["stats"]["Return [%]"])
```

---

## 📦 Run Commands

| Environment | Command |
|-------------|---------|
| **Dashboard (local dev)** | `streamlit run app.py` |
| **Dashboard (prod)** | `streamlit run app.py --server.port 8501 --server.headless true` |
| **Dashboard (Docker)** | `docker build -t tradesim . && docker run -p 8501:8501 tradesim` |
| **API (local dev)** | `python -m tradesim_api.main` (port 8000) |
| **API (prod)** | `uvicorn tradesim_api.main:app --host 0.0.0.0 --port 8000 --workers 4` |
| **API (Docker)** | `docker build -f Dockerfile.api -t tradesim-api . && docker run -p 8000:8000 -e TRADESIM_DB=/data/tradesim.db tradesim-api` |

---

## ⚙️ Configuration

### Dashboard
No `.env` or API keys required — `yfinance` uses public Yahoo Finance endpoints.

Optional env vars:
```bash
# Override default cache TTL (seconds)
export TRADESIM_CACHE_TTL=7200

# Force light theme on first load
export TRADESIM_DEFAULT_THEME=light
```

### API
| Env Var | Default | Description |
|---------|---------|-------------|
| `TRADESIM_DB` | `tradesim.db` | SQLite database path |
| `TRADESIM_HOST` | `0.0.0.0` | Bind address |
| `TRADESIM_PORT` | `8000` | Port |
| `TRADESIM_WORKERS` | `1` | Uvicorn workers (prod) |

---

## 📁 Project Structure

```
tradesim/
├── app.py                 # Streamlit dashboard (single file)
├── requirements.txt       # Dashboard deps: streamlit, yfinance, pandas, backtesting, bokeh, plotly, numpy
├── requirements_api.txt   # API deps: fastapi, uvicorn, slowapi, pydantic, python-multipart
├── requirements_dev.txt   # Dev deps: pytest, black, ruff, mypy
├── pyproject.toml         # backtesting.py library package metadata
├── README.md              # You are here
├── DEPLOYMENT.md          # Full deployment guide
├── ARCHITECTURE.md        # System architecture & math formulas
├── CHANGELOG.md           # Release notes
├── LICENSE.md             # MIT
├── tradesim.db            # SQLite API keys & usage (auto-created)
├── backtesting/           # Core backtesting engine (library)
├── tradesim/              # Python SDK package
│   ├── __init__.py        # Public exports, version 0.1.0
│   ├── indicators.py      # 8 vectorized indicator functions
│   ├── strategies.py      # 6 Strategy classes + registries
│   ├── data.py            # fetch_data() with caching
│   └── backtest.py        # BacktestRunner, BacktestResult
└── tradesim_api/          # REST API package
    ├── __init__.py
    ├── main.py            # FastAPI app + 7 endpoints
    ├── store.py           # SQLite storage (keys, usage logs)
    └── keys.py            # CLI: create/list/revoke API keys
```

---

## 🧪 Testing

### Dashboard
```bash
# Quick syntax check
python -m py_compile app.py

# Run headless (if tests/ folder exists)
pytest tests/ -v
```

### SDK
```bash
# Quick smoke test
python -c "
from tradesim import fetch_data, BacktestRunner
data = fetch_data('AAPL', '2023-01-01', '2023-12-31')
result = BacktestRunner(data).run('SMA Cross', n1=10, n2=20)
assert len(result.trades) > 0
print('SDK test: PASSED')
"
```

### API
```bash
# Start server in background
python -m tradesim_api.main &
SERVER_PID=$!
sleep 3

# Create test key
KEY=$(python -m tradesim_api.keys create --tier pro --name "test" 2>&1 | grep "Key:" | awk '{print $2}')

# Test endpoints
curl -s -H "Authorization: Bearer $KEY" http://localhost:8000/v1/health
curl -s -H "Authorization: Bearer $KEY" http://localhost:8000/v1/strategies | jq length
curl -s -X POST -H "Authorization: Bearer $KEY" -H "Content-Type: application/json" \
  -d '{"symbol":"AAPL","start":"2023-01-01","end":"2023-12-31","strategy":"SMA Cross","params":{"n1":10,"n2":20}}' \
  http://localhost:8000/v1/backtest | jq .stats["Return [%]"]

# Cleanup
kill $SERVER_PID
```

---

## 🔐 API Key Management

```bash
# Create keys with different tiers
python -m tradesim_api.keys create --tier free --name "demo-user"
python -m tradesim_api.keys create --tier pro --name "production-app"
python -m tradesim_api.keys create --tier enterprise --name "hft-firm"

# List all keys
python -m tradesim_api.keys list

# Revoke a key
python -m tradesim_api.keys revoke 1

# Check usage stats (requires valid key)
curl -H "Authorization: Bearer $YOUR_KEY" http://localhost:8000/v1/admin/usage
```

**Tiers & Rate Limits:**
| Tier | Requests/minute | Use Case |
|------|-----------------|----------|
| `free` | 10 | Exploration, prototyping |
| `pro` | 100 | Production apps, regular backtesting |
| `enterprise` | 1000 | High-frequency, multiple concurrent users |

---

## 🐳 Docker

### Dashboard
```dockerfile
# Dockerfile (included)
FROM python:3.11-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
EXPOSE 8501
CMD ["streamlit", "run", "app.py", "--server.port=8501", "--server.headless=true"]
```

### API
```dockerfile
# Dockerfile.api
FROM python:3.11-slim
WORKDIR /app
COPY requirements_api.txt .
RUN pip install --no-cache-dir -r requirements_api.txt
COPY tradesim ./tradesim
COPY tradesim_api ./tradesim_api
EXPOSE 8000
CMD ["uvicorn", "tradesim_api.main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "4"]
```

Build & run:
```bash
# Dashboard
docker build -t tradesim .
docker run -p 8501:8501 tradesim

# API (with persistent DB volume)
docker build -f Dockerfile.api -t tradesim-api .
docker run -p 8000:8000 -v $(pwd)/data:/data -e TRADESIM_DB=/data/tradesim.db tradesim-api
```

---

## ☁️ Deployment

See [`DEPLOYMENT.md`](DEPLOYMENT.md) for full guides on:

- **Streamlit Cloud** — Push to GitHub, select `app.py`
- **Heroku / Render / Fly.io / Railway** — `web: streamlit run app.py --server.port $PORT`
- **Docker / Kubernetes** — See Dockerfiles above
- **API Production** — Uvicorn with workers, reverse proxy (nginx), HTTPS, rate limiting

---

## 📚 Documentation

- **Architecture & Math** → [`ARCHITECTURE.md`](ARCHITECTURE.md)
- **Deployment Guide** → [`DEPLOYMENT.md`](DEPLOYMENT.md)
- **Changelog** → [`CHANGELOG.md`](CHANGELOG.md)

---

## 🛡️ Security

- **No `eval`/`exec`/`os.system`/subprocess/network exfiltration**
- **Dashboard**: No secrets, no `.env`, no API keys — `yfinance` is unauthenticated public API
- **API**: SHA-256 hashed keys (never stored in plaintext), Bearer token auth, tiered rate limiting
- **Only outbound calls**: HTTPS to `query1.finance.yahoo.com` (yfinance)

---

## 📄 License

MIT — see [`LICENSE.md`](LICENSE.md).

---

## 🤝 Contributing

See [`CONTRIBUTING.md`](CONTRIBUTING.md) for guidelines.

---

## Quick Reference Card

```bash
# ─────────────────────────────────────────────────
# DASHBOARD
# ─────────────────────────────────────────────────
streamlit run app.py                    # Local dev
streamlit run app.py --server.port 8501 --server.headless true  # Prod

# ─────────────────────────────────────────────────
# SDK (Python)
# ─────────────────────────────────────────────────
from tradesim import BacktestRunner, fetch_data
data = fetch_data("AAPL", "2023-01-01", "2023-12-31")
result = BacktestRunner(data).run("SMA Cross", n1=10, n2=20)
print(result.stats["Return [%]"])

# ─────────────────────────────────────────────────
# REST API
# ─────────────────────────────────────────────────
pip install -r requirements_api.txt
python -m tradesim_api.keys create --tier pro --name "my-app"
python -m tradesim_api.main

# Test
curl -H "Authorization: Bearer YOUR_KEY" http://localhost:8000/v1/strategies
curl -X POST -H "Authorization: Bearer YOUR_KEY" -H "Content-Type: application/json" \
  -d '{"symbol":"AAPL","start":"2023-01-01","end":"2023-12-31","strategy":"SMA Cross","params":{"n1":10,"n2":20}}' \
  http://localhost:8000/v1/backtest
```