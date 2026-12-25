#!/usr/bin/env bash
set -euo pipefail
TIMESTAMP="$(date -u +%Y%m%dT%H%M%SZ)"
BACKUP_DIR="${BACKUP_DIR:-./backups}"
mkdir -p "$BACKUP_DIR"
OUT_FILE="${BACKUP_DIR}/inventory_db_${TIMESTAMP}.dump"
docker compose exec -T postgres pg_dump -U "${POSTGRES_USER:-inventory_user}" -d "${POSTGRES_DB:-inventory_db}" -Fc > "$OUT_FILE"
echo "Backup written to ${OUT_FILE}"
