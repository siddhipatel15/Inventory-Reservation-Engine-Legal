# Deployment Guide

## Prerequisites
- Docker Engine 24+ and Docker Compose v2
- Strong random `JWT_SECRET_KEY` (32+ bytes), `POSTGRES_PASSWORD`, `GRAFANA_ADMIN_PASSWORD`, and `METRICS_API_KEY`
- TLS termination certificate (Let's Encrypt / corporate CA) for production HTTPS

## Quick Local Deployment
```bash
cp .env.example .env
# Edit .env with strong random secrets
docker compose up --build -d
docker compose ps
docker compose exec api-1 python scripts/seed_data.py
```

- Web Dashboard (Nginx): `http://localhost:8080`
- Swagger UI (dev only): `http://localhost:8080/docs`
- Health / Readiness: `http://localhost:8080/health`, `http://localhost:8080/ready`
- Prometheus (localhost only): `http://127.0.0.1:9090`
- Grafana (localhost only): `http://127.0.0.1:3000`

## Production Deployment
```bash
docker compose -f docker-compose.yml -f docker-compose.prod.yml up --build -d
```
Ensure `APP_ENV=production`, `APP_DEBUG=false`, `ENABLE_DOCS=false`, `COOKIE_SECURE=true`, and a non-placeholder `JWT_SECRET_KEY` are set (enforced at startup by `Settings.validate_production_defaults`).
