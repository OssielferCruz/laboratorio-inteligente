#!/usr/bin/env bash
# Respaldo logico automatizado de PostgreSQL 16 (RNF-01 / CP-05)
# Uso: ./scripts/backup.sh

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"
LOCAL_BACKUP_DIR="${ROOT_DIR}/backups"

if [ -f "${ROOT_DIR}/.env" ]; then
  set -a
  # shellcheck disable=SC1091
  source "${ROOT_DIR}/.env"
  set +a
fi

POSTGRES_DB="${POSTGRES_DB:-lab_ulsa_db}"
POSTGRES_USER="${POSTGRES_USER:-lab_ulsa_user}"
CONTAINER_NAME="${PG_CONTAINER:-ulsa_lab_db}"

mkdir -p "${LOCAL_BACKUP_DIR}"
TIMESTAMP="$(date +%Y%m%d_%H%M%S)"
BACKUP_FILE="${LOCAL_BACKUP_DIR}/backup_lab_ulsa_${TIMESTAMP}.sql"

echo "[backup.sh] Iniciando respaldo de '${POSTGRES_DB}' desde contenedor '${CONTAINER_NAME}'..."
docker exec "${CONTAINER_NAME}" pg_dump -U "${POSTGRES_USER}" -d "${POSTGRES_DB}" --clean --if-exists > "${BACKUP_FILE}"

if [ ! -s "${BACKUP_FILE}" ]; then
  echo "[backup.sh] ERROR: El archivo de respaldo esta vacio." >&2
  rm -f "${BACKUP_FILE}"
  exit 1
fi

SIZE_KB=$(( $(wc -c < "${BACKUP_FILE}") / 1024 ))
echo "[backup.sh] Respaldo completado exitosamente: ${BACKUP_FILE} (${SIZE_KB} KB)"
