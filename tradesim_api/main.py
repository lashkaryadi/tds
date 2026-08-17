"""TradeSim REST API — FastAPI server with API key auth and tiered rate limits.

Endpoints
---------
POST   /v1/backtest        Run a backtest
POST   /v1/data            Fetch market data
GET    /v1/indicators      List available indicators
GET    /v1/strategies      List strategies with parameter schemas
GET    /v1/health          Health check

Auth
----
Authorization: Bearer <api_key>

Tiers (requests per minute):
- free:    10
- pro:     100
- enterprise: 1000
"""

from __future__ import annotations

import time
from contextlib import asynccontextmanager
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional

import pandas as pd

from fastapi import Depends, FastAPI, HTTPException, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, RedirectResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, Field, field_validator
from slowapi import Limiter, _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded

from tradesim import (
    BacktestRunner,
    BacktestResult,
    STRATEGIES,
    PARAM_SPEC,
    STRATEGY_INFO,
    fetch_data,
)
from tradesim_api.store import (
    init_db as store_init_db,
    verify_key,
    log_usage,
    get_tier,
    hash_key,
    generate_api_key as store_generate_api_key,
)


# ─────────────────────────────────────────────────────────────────────────────
# Configuration
# ─────────────────────────────────────────────────────────────────────────────

RATE_LIMITS = {
    "free": "10/minute",
    "pro": "100/minute",
    "enterprise": "1000/minute",
}


# ─────────────────────────────────────────────────────────────────────────────
# Auth
# ─────────────────────────────────────────────────────────────────────────────

def verify_api_key(credentials: HTTPAuthorizationCredentials = Depends(HTTPBearer())) -> Dict[str, Any]:
    """Validate API key and return tier info."""
    raw_key = credentials.credentials
    result = verify_key(raw_key)
    if not result:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or disabled API key",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return result


# ─────────────────────────────────────────────────────────────────────────────
# Rate Limiter
# ─────────────────────────────────────────────────────────────────────────────

def tier_limiter(request: Request) -> str:
    """Get rate limit string based on API key tier."""
    auth = request.headers.get("Authorization", "")
    if auth.startswith("Bearer "):
        raw = auth[7:]
        key_hash = hash_key(raw)
        tier = get_tier(key_hash)
        return RATE_LIMITS.get(tier, RATE_LIMITS["free"])
    return RATE_LIMITS["free"]


limiter = Limiter(key_func=tier_limiter)


# ─────────────────────────────────────────────────────────────────────────────
# Lifespan
# ─────────────────────────────────────────────────────────────────────────────

@asynccontextmanager
async def lifespan(app: FastAPI):
    store_init_db()
    yield


# ─────────────────────────────────────────────────────────────────────────────
# FastAPI App
# ─────────────────────────────────────────────────────────────────────────────

app = FastAPI(
    title="TradeSim API",
    version="0.1.0",
    description="Professional backtesting API for trading strategies",
    lifespan=lifespan,
)

app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ─────────────────────────────────────────────────────────────────────────────
# Request/Response Models
# ─────────────────────────────────────────────────────────────────────────────

class BacktestRequest(BaseModel):
    symbol: str = Field(..., description="Yahoo Finance ticker (e.g. AAPL, BTC-USD)")
    start: str = Field(..., description="Start date (YYYY-MM-DD)")
    end: str = Field(..., description="End date (YYYY-MM-DD)")
    strategy: str = Field(..., description="Strategy name from /v1/strategies")
    params: Dict[str, Any] = Field(default_factory=dict, description="Strategy parameters")
    cash: float = Field(10000, gt=0, description="Starting capital")
    commission: float = Field(0.0002, ge=0, lt=1, description="Commission per trade")

    @field_validator("strategy")
    @classmethod
    def validate_strategy(cls, v):
        if v not in STRATEGIES:
            raise ValueError(f"Unknown strategy. Available: {list(STRATEGIES.keys())}")
        return v


class BacktestResponse(BaseModel):
    stats: Dict[str, Any]
    trades: List[Dict[str, Any]]
    equity_curve: List[Dict[str, Any]]
    strategy: str
    params: Dict[str, Any]
    symbol: str
    data_points: int


class DataRequest(BaseModel):
    symbol: str
    start: str
    end: str
    interval: str = "1d"


class DataResponse(BaseModel):
    data: List[Dict[str, Any]]
    symbol: str
    interval: str
    rows: int


class StrategyInfo(BaseModel):
    name: str
    description: str
    params: List[Dict[str, Any]]


# ─────────────────────────────────────────────────────────────────────────────
# Endpoints
# ─────────────────────────────────────────────────────────────────────────────

@app.get("/", include_in_schema=False)
async def root():
    """Redirect to API docs."""
    return RedirectResponse(url="/docs")


@app.get("/v1/health")
async def health():
    return {"status": "ok", "version": "0.1.0"}


@app.get("/v1/strategies", response_model=List[StrategyInfo])
@limiter.limit("100/minute")
async def list_strategies(request: Request, auth: Dict = Depends(verify_api_key)):
    """List all available strategies with their parameter schemas."""
    result = []
    for name, info in STRATEGY_INFO.items():
        params = []
        for key, label, mn, mx, default, step in PARAM_SPEC.get(name, []):
            params.append({
                "key": key,
                "label": label,
                "min": mn,
                "max": mx,
                "default": default,
                "step": step,
            })
        result.append(StrategyInfo(name=name, description=info, params=params))
    return result


@app.get("/v1/indicators")
@limiter.limit("100/minute")
async def list_indicators(request: Request, auth: Dict = Depends(verify_api_key)):
    """List available vectorised indicators."""
    return {
        "indicators": [
            {"name": "SMA", "params": ["series", "period"]},
            {"name": "EMA", "params": ["series", "period"]},
            {"name": "RSI", "params": ["series", "period"]},
            {"name": "MACD", "params": ["series", "fast", "slow", "signal"]},
            {"name": "BOLL", "params": ["series", "period", "std_dev"]},
            {"name": "ATR", "params": ["high", "low", "close", "period"]},
            {"name": "crossover", "params": ["series1", "series2"]},
            {"name": "crossunder", "params": ["series1", "series2"]},
        ]
    }


@app.post("/v1/data", response_model=DataResponse)
@limiter.limit("100/minute")
async def get_data(request: Request, req: DataRequest, auth: Dict = Depends(verify_api_key)):
    """Fetch OHLCV market data."""
    start_time = time.time()
    try:
        data = fetch_data(req.symbol, req.start, req.end, req.interval)
        response = DataResponse(
            data=data.reset_index().to_dict("records"),
            symbol=req.symbol.upper(),
            interval=req.interval,
            rows=len(data),
        )
        log_usage(auth["key_hash"], "/v1/data", int((time.time() - start_time) * 1000), 200)
        return response
    except Exception as e:
        log_usage(auth["key_hash"], "/v1/data", int((time.time() - start_time) * 1000), 500)
        raise HTTPException(status_code=400, detail=str(e))


@app.post("/v1/backtest", response_model=BacktestResponse)
@limiter.limit("100/minute")
async def run_backtest(request: Request, req: BacktestRequest, auth: Dict = Depends(verify_api_key)):
    """Execute a backtest with the given strategy and parameters."""
    start_time = time.time()
    try:
        data = fetch_data(req.symbol, req.start, req.end)
        runner = BacktestRunner(data, cash=req.cash, commission=req.commission)
        result: BacktestResult = runner.run(req.strategy, **req.params)

        # Convert trades and equity to serialisable format
        trades_df = result.trades.copy() if not result.trades.empty else pd.DataFrame()
        if not trades_df.empty:
            # Remove Strategy column if present (not JSON serializable)
            if "Strategy" in trades_df.columns:
                trades_df = trades_df.drop(columns=["Strategy"])
        trades_records = trades_df.reset_index().to_dict("records") if not trades_df.empty else []

        # Convert pandas Timestamps/Timedeltas to strings for JSON
        def _jsonify(v):
            if isinstance(v, (pd.Timestamp,)):
                return v.isoformat()
            if isinstance(v, pd.Timedelta):
                return str(v)
            if hasattr(v, "item"):
                return v.item()
            # Skip non-serializable objects like Strategy classes
            if hasattr(v, "__class__") and not isinstance(v, (str, int, float, bool, type(None), dict, list)):
                return str(v)
            return v

        trades = [{k: _jsonify(v) for k, v in rec.items()} for rec in trades_records]
        equity_records = result.equity_curve.reset_index().to_dict("records")
        equity = [{k: _jsonify(v) for k, v in rec.items()} for rec in equity_records]

        # Filter stats to remove non-serializable items (like _strategy)
        stats = {}
        for k, v in result.stats.items():
            try:
                _jsonify(v)  # Test if serializable
                stats[k] = _jsonify(v)
            except Exception:
                stats[k] = str(v)

        response = BacktestResponse(
            stats=stats,
            trades=trades,
            equity_curve=equity,
            strategy=req.strategy,
            params=req.params,
            symbol=req.symbol.upper(),
            data_points=len(data),
        )
        log_usage(auth["key_hash"], "/v1/backtest", int((time.time() - start_time) * 1000), 200)
        return response
    except ValueError as e:
        log_usage(auth["key_hash"], "/v1/backtest", int((time.time() - start_time) * 1000), 400)
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        log_usage(auth["key_hash"], "/v1/backtest", int((time.time() - start_time) * 1000), 500)
        raise HTTPException(status_code=500, detail="Internal server error")


# ─────────────────────────────────────────────────────────────────────────────
# Admin endpoints (for key management)
# ─────────────────────────────────────────────────────────────────────────────

class CreateKeyRequest(BaseModel):
    tier: str = Field("free", pattern="^(free|pro|enterprise)$")


class CreateKeyResponse(BaseModel):
    api_key: str
    tier: str
    prefix: str


@app.post("/v1/admin/keys", response_model=CreateKeyResponse)
async def create_key(req: CreateKeyRequest, auth: Dict = Depends(verify_api_key)):
    """Create a new API key (requires existing valid key)."""
    # In production, add role-based access control here
    from tradesim_api.store import SQLiteStore
    store = SQLiteStore()
    raw = store_generate_api_key(req.tier)
    # Get the prefix from the store
    prefix = raw[:12] + "..."
    return CreateKeyResponse(api_key=raw, tier=req.tier, prefix=prefix)


@app.get("/v1/admin/usage")
async def usage_stats(days: int = 7, auth: Dict = Depends(verify_api_key)):
    """Get usage statistics for the authenticated key."""
    from tradesim_api.store import SQLiteStore
    from datetime import datetime, timedelta

    since = (datetime.now() - timedelta(days=days)).isoformat()
    store = SQLiteStore()
    with store._connect() as conn:
        rows = conn.execute(
            "SELECT endpoint, COUNT(*) as count, AVG(latency_ms) as avg_latency "
            "FROM usage_log WHERE key_hash = ? AND timestamp > ? GROUP BY endpoint",
            (auth["key_hash"], since),
        ).fetchall()
    return {
        "key_prefix": auth["key_hash"][:12] + "...",
        "tier": auth["tier"],
        "usage": [
            {"endpoint": r[0], "requests": r[1], "avg_latency_ms": round(r[2], 2) if r[2] else 0}
            for r in rows
        ],
    }


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)