#!/usr/bin/env bash
set -euo pipefail
TARGET_TAG="${1:?Usage: rollback.sh <previous-image-tag>}"
echo "Rolling back application image tag to ${TARGET_TAG}"
export APP_IMAGE_TAG="$TARGET_TAG"
docker compose -f docker-compose.yml -f docker-compose.prod.yml up -d api-1 api-2 celery-worker celery-beat outbox-worker frontend
echo "Rollback triggered. Do NOT automatically downgrade database migrations with data loss."
