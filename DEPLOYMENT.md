# TradeSim — Deployment Guide

Everything you need to run TradeSim in production: Docker, Streamlit Community Cloud, Heroku, Render, Fly.io, Railway, AWS/GCP/Azure, and self-hosted VMs.

---

## 🔧 Prerequisites

- Python **3.10+** (tested on 3.10, 3.11, 3.12)
- `pip` / `venv` or `conda`
- Git
- **No API keys, no secrets, no database** — stateless by design

---

## 📦 1) Docker (Recommended for any VM / K8s / Cloud Run)

### `Dockerfile` (create at repo root)

```dockerfile
# syntax = docker/dockerfile:1.7
FROM python:3.11-slim AS base

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    STREAMLIT_SERVER_HEADLESS=true \
    STREAMLIT_BROWSER_GATHER_USAGE_STATS=false

WORKDIR /app

# System deps (yfinance needs nothing extra, but keep minimal)
RUN apt-get update && apt-get install -y --no-install-recommends \
        curl \
    && rm -rf /var/lib/apt/lists/*

# Install Python deps first (layer caching)
COPY requirements_app.txt .
RUN pip install --upgrade pip && pip install -r requirements_app.txt

# Copy app
COPY app.py .

# Non-root user
RUN useradd -m -u 1000 appuser && chown -R appuser:appuser /app
USER appuser

EXPOSE 8501
HEALTHCHECK --interval=30s --timeout=5s --start-period=10s \
    CMD curl -fsS http://localhost:8501/_stcore/health || exit 1

ENTRYPOINT ["streamlit", "run", "app.py", "--server.port=8501", "--server.address=0.0.0.0"]
```

### Build & Run

```bash
docker build -t tradesim .
docker run -d -p 8501:8501 --name tradesim tradesim
# Open http://localhost:8501
```

### Docker Compose (dev + prod)

```yaml
# docker-compose.yml
version: "3.9"
services:
  tradesim:
    build: .
    ports: ["8501:8501"]
    restart: unless-stopped
    environment:
      - TRADESIM_CACHE_TTL=3600
      - TRADESIM_DEFAULT_THEME=dark
```

```bash
docker compose up -d
```

---

## ☁️ 2) Streamlit Community Cloud (Free, zero-ops)

1. Push this repo to **GitHub** (public or private).
2. Go to <https://share.streamlit.io/> → **New app**.
3. Repository: `your-org/tradesim`  
   Branch: `main`  
   Main file path: `app.py`
4. **Advanced settings** → add no secrets (none needed).
5. Deploy 🎉 — you get a `https://tradesim-<hash>.streamlit.app` URL.

> **Note**: Community Cloud puts apps to sleep after inactivity. First load ~30 s cold start.

---

## 🟣 3) Heroku

```bash
heroku create tradesim-prod
heroku buildpacks:set heroku/python
# Procfile is auto-detected from Dockerfile, but you can add:
echo "web: streamlit run app.py --server.port=\$PORT --server.address=0.0.0.0" > Procfile
git push heroku main
heroku open
```

**No add-ons required.**

---

## 🟦 4) Render (Free tier available)

1. Connect GitHub repo → **New Web Service**.
2. Build Command: `pip install -r requirements_app.txt`
3. Start Command: `streamlit run app.py --server.port=$PORT --server.address=0.0.0.0`
4. Instance type: Free / Starter.
5. Deploy.

---

## 🪰 5) Fly.io

```bash
fly launch --name tradesim --region iad --no-deploy
# fly.toml will be created; ensure:
#   [http_service] internal_port = 8501
fly deploy
```

---

## 🚂 6) Railway

```bash
railway login
railway init --from-github your-org/tradesim
railway up
# Railway auto-detects Python + Streamlit; sets $PORT.
```

---

## 🏗️ 7) Self-hosted VM (systemd)

### `/etc/systemd/system/tradesim.service`

```ini
[Unit]
Description=TradeSim Backtesting Dashboard
After=network.target

[Service]
Type=simple
User=ubuntu
WorkingDirectory=/home/ubuntu/tradesim
Environment="PATH=/home/ubuntu/tradesim/.venv/bin"
ExecStart=/home/ubuntu/tradesim/.venv/bin/streamlit run app.py \
          --server.port=8501 --server.address=0.0.0.0 \
          --server.headless=true --browser.gatherUsageStats=false
Restart=on-failure
RestartSec=5

[Install]
WantedBy=multi-user.target
```

```bash
sudo systemctl daemon-reload
sudo systemctl enable --now tradesim
sudo journalctl -u tradesim -f
```

**Nginx reverse proxy (port 80/443 → 8501)** — add to `/etc/nginx/sites-available/tradesim`:

```nginx
server {
    listen 80;
    server_name tradesim.yourdomain.com;

    location / {
        proxy_pass http://127.0.0.1:8501;
        proxy_http_version 1.1;
        proxy_set_header Upgrade $http_upgrade;
        proxy_set_header Connection "upgrade";
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_read_timeout 86400;
    }
}
```

```bash
sudo ln -s /etc/nginx/sites-available/tradesim /etc/nginx/sites-enabled/
sudo nginx -t && sudo systemctl reload nginx
# Add TLS with certbot:
sudo certbot --nginx -d tradesim.yourdomain.com
```

---

## ☁️ 8) Cloud Run / Cloud Functions / App Engine (GCP)

```bash
gcloud run deploy tradesim \
  --source . \
  --region us-central1 \
  --allow-unauthenticated \
  --port 8501 \
  --cpu 1 --memory 1Gi \
  --min-instances 0 --max-instances 10
```

---

## 🔧 9) AWS ECS Fargate / App Runner

- Build & push Docker image to ECR.
- Create ECS Service / App Runner service pointing to the image, port 8501.
- Health check path: `/_stcore/health`.

---

## 🔐 10) Environment Variables Reference

| Var | Default | Purpose |
|-----|---------|---------|
| `TRADESIM_CACHE_TTL` | `3600` | Seconds to cache yfinance downloads (per symbol+date range) |
| `TRADESIM_DEFAULT_THEME` | `dark` | `dark` or `light` — initial theme before user toggle |

> No secrets or credentials are used by the app.

---

## 🩺 Health Check

Every platform should hit:

```
GET http://<host>:8501/_stcore/health
```

Returns `200 OK` when Streamlit is ready.

---

## 📈 Scaling Notes

- **Stateless** — run as many replicas as you want behind a load balancer.
- **Cache** is in-process (Python LRU + `st.cache_data`). For multi-replica shared cache, add Redis + `streamlit-cached` (optional, not required).
- **Memory**: ~150–300 MB per instance (data frames + plotly). 1 GiB is comfortable.
- **Cold start**: first request triggers yfinance download + backtest (~3–8 s). Subsequent cached requests < 500 ms.

---

## 🔄 CI/CD (GitHub Actions example)

```yaml
# .github/workflows/deploy.yml
name: Deploy to Fly.io
on:
  push:
    branches: [main]
jobs:
  deploy:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: superfly/flyctl-actions@1.4
        with:
          args: "deploy --ha=false"
        env:
          FLY_API_TOKEN: ${{ secrets.FLY_API_TOKEN }}
```

Adapt for Render, Railway, Cloud Run, etc. — all have native GitHub Actions.

---

## ✅ Pre-deployment Checklist

- [ ] `python -m py_compile app.py` — syntax OK
- [ ] `streamlit run app.py` — launches locally, no errors
- [ ] `requirements_app.txt` includes `plotly`
- [ ] No `.env` or secrets committed
- [ ] Health endpoint `/_stcore/health` returns 200
- [ ] Docker image builds: `docker build -t tradesim .`
- [ ] Theme toggle persists across reloads (localStorage)

---

## 🆘 Troubleshooting

| Symptom | Fix |
|---------|-----|
| `ModuleNotFoundError: plotly` | Add `plotly` to `requirements_app.txt` |
| App sleeps on free tier | Upgrade plan or ping `/health` every 5 min |
| yfinance rate-limit (429) | Increase `TRADESIM_CACHE_TTL`, reduce concurrent users |
| Port already in use | Change `--server.port` or stop conflicting process |
| Theme not persisting | Ensure `localStorage` not blocked; check `st.query_params` |

---

## 📞 Support

- Issues → GitHub Issues
- Architecture questions → `ARCHITECTURE.md`
- Upstream engine → `backtesting.py` repo