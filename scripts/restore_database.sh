#!/usr/bin/env bash
set -euo pipefail
DUMP_FILE="${1:?Usage: restore_database.sh <path-to-dump-file>}"
test -f "$DUMP_FILE"
docker compose exec -T postgres pg_restore -U "${POSTGRES_USER:-inventory_user}" -d "${POSTGRES_DB:-inventory_db}" --clean --if-exists < "$DUMP_FILE"
echo "Restore complete from ${DUMP_FILE}"
