#!/usr/bin/env bash
set -euo pipefail

# 3-2-1 Backup Strategy for Control Plane Metadata (Section 5.4):
# - PostgreSQL pg_dump
# - HashiCorp Vault snapshot/file archive
# - Infrastructure configuration (Nginx, Prometheus, Alertmanager, Ansible)
# Encrypts bundle with AES-256-CBC (PBKDF2) for local NAS + offsite replication.

BACKUP_ROOT="${BACKUP_ROOT:-./backups}"
TIMESTAMP="$(date -u +%Y%m%dT%H%M%SZ)"
WORK_DIR="$(mktemp -d)"
trap 'rm -rf "${WORK_DIR}"' EXIT

PASSPHRASE="${BACKUP_321_PASSPHRASE:?Set BACKUP_321_PASSPHRASE for AES-256 encryption}"
PG_CONTAINER="${PG_CONTAINER:-skj-postgres}"
PG_USER="${POSTGRES_USER:-monggo_cp}"
PG_DB="${POSTGRES_DB:-monggo_simpan}"

mkdir -p "${BACKUP_ROOT}/copy1-local" "${BACKUP_ROOT}/copy2-nas"

echo "[1/3] Dumping PostgreSQL metadata database (${PG_DB})..."
if docker ps --format '{{.Names}}' | grep -qx "${PG_CONTAINER}"; then
  docker exec "${PG_CONTAINER}" pg_dump -U "${PG_USER}" -Fc "${PG_DB}" > "${WORK_DIR}/postgres.dump"
else
  echo "Warning: ${PG_CONTAINER} not running; creating placeholder marker." >&2
  echo "pg_container_offline_${TIMESTAMP}" > "${WORK_DIR}/postgres.offline"
fi

echo "[2/3] Archiving Vault data & infra configs..."
tar -czf "${WORK_DIR}/infra-and-vault.tar.gz" infra/nginx/conf.d infra/observability infra/vault/config infra/vault/kes infra/vault/data

echo "[3/3] Creating encrypted 3-2-1 bundle..."
TAR_OUT="${WORK_DIR}/monggo-321-${TIMESTAMP}.tar.gz"
ENC_OUT="${BACKUP_ROOT}/copy1-local/monggo-321-${TIMESTAMP}.tar.gz.enc"
tar -czf "${TAR_OUT}" -C "${WORK_DIR}" .
openssl enc -aes-256-cbc -pbkdf2 -salt -in "${TAR_OUT}" -out "${ENC_OUT}" -pass env:BACKUP_321_PASSPHRASE

# Copy 2 (Secondary Media / Local NAS mount)
cp "${ENC_OUT}" "${BACKUP_ROOT}/copy2-nas/"

# Optional Copy 3 (Offsite S3 / rclone remote if configured)
if [[ -n "${OFFSITE_RCLONE_TARGET:-}" ]] && command -v rclone >/dev/null 2>&1; then
  rclone copy "${ENC_OUT}" "${OFFSITE_RCLONE_TARGET}"
  echo "Offsite copy 3 synced to ${OFFSITE_RCLONE_TARGET}."
fi

echo "3-2-1 encrypted backup completed: ${ENC_OUT}"
