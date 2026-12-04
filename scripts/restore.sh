#!/usr/bin/env bash
# Restauracion verificable de respaldo PostgreSQL 16 (RNF-01 / CP-05)
# Uso: ./scripts/restore.sh backups/backup_lab_ulsa_YYYYMMDD_HHMMSS.sql [nombre_bd_destino]

set -euo pipefail

if [ $# -lt 1 ]; then
  echo "Uso: $0 <archivo_backup.sql> [bd_destino]" >&2
  exit 1
fi

BACKUP_FILE="$1"
if [ ! -f "${BACKUP_FILE}" ]; then
  echo "[restore.sh] ERROR: Archivo no encontrado: ${BACKUP_FILE}" >&2
  exit 1
fi

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"

if [ -f "${ROOT_DIR}/.env" ]; then
  set -a
  # shellcheck disable=SC1091
  source "${ROOT_DIR}/.env"
  set +a
fi

TARGET_DB="${2:-${POSTGRES_DB:-lab_ulsa_db}}"
POSTGRES_USER="${POSTGRES_USER:-lab_ulsa_user}"
CONTAINER_NAME="${PG_CONTAINER:-ulsa_lab_db}"

echo "[restore.sh] Verificando/creando base de datos destino '${TARGET_DB}'..."
docker exec -i "${CONTAINER_NAME}" psql -U "${POSTGRES_USER}" -d postgres -tc \
  "SELECT 1 FROM pg_database WHERE datname = '${TARGET_DB}'" | grep -q 1 || \
  docker exec -i "${CONTAINER_NAME}" psql -U "${POSTGRES_USER}" -d postgres -c \
  "CREATE DATABASE \"${TARGET_DB}\";"

echo "[restore.sh] Restaurando ${BACKUP_FILE} en '${TARGET_DB}'..."
docker exec -i "${CONTAINER_NAME}" psql -v ON_ERROR_STOP=1 -U "${POSTGRES_USER}" -d "${TARGET_DB}" < "${BACKUP_FILE}" >/dev/null

echo "[restore.sh] Verificacion de conteo de registros en '${TARGET_DB}':"
docker exec -i "${CONTAINER_NAME}" psql -U "${POSTGRES_USER}" -d "${TARGET_DB}" -c \
  "SELECT 'zonas_puestos' AS tabla, COUNT(*) AS filas FROM zonas_puestos
   UNION ALL SELECT 'lecturas_laboratorio', COUNT(*) FROM lecturas_laboratorio
   UNION ALL SELECT 'alertas', COUNT(*) FROM alertas
   UNION ALL SELECT 'telemetria_equipos', COUNT(*) FROM telemetria_equipos
   UNION ALL SELECT 'usuarios', COUNT(*) FROM usuarios;"
