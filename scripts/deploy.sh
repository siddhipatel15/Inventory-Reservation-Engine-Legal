#!/usr/bin/env bash
set -euo pipefail
COMPOSE_FILES="-f docker-compose.yml -f docker-compose.prod.yml"
docker compose $COMPOSE_FILES pull || true
docker compose $COMPOSE_FILES build
docker compose $COMPOSE_FILES run --rm migrate
docker compose $COMPOSE_FILES up -d
echo "Deployment complete. Run smoke checks against /health and /ready."
