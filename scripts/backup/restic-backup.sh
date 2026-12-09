#!/usr/bin/env bash
set -euo pipefail

# Client-side Zero-Knowledge AES-256 Automated Backup via Restic (Cuplikan 2.3)
# Retains 14 daily and 4 weekly snapshots on WORM Object Lock bucket.

BACKUP_SOURCE="${BACKUP_SOURCE:-/srv/data-penting}"
export AWS_ACCESS_KEY_ID="${AWS_ACCESS_KEY_ID:?Set AWS_ACCESS_KEY_ID}"
export AWS_SECRET_ACCESS_KEY="${AWS_SECRET_ACCESS_KEY:?Set AWS_SECRET_ACCESS_KEY}"
export RESTIC_REPOSITORY="${RESTIC_REPOSITORY:-s3:https://s3.labskj.internal/backup-umkm-01}"
export RESTIC_PASSWORD="${RESTIC_PASSWORD:?Set RESTIC_PASSWORD}"
CA_CERT_FLAG=()
if [[ -n "${RESTIC_CACERT:-}" ]]; then
  CA_CERT_FLAG=(--cacert "${RESTIC_CACERT}")
fi

if ! restic "${CA_CERT_FLAG[@]}" snapshots >/dev/null 2>&1; then
  echo "Initializing Restic repository at ${RESTIC_REPOSITORY}..."
  restic "${CA_CERT_FLAG[@]}" init
fi

echo "Running encrypted deduplicated backup of ${BACKUP_SOURCE}..."
restic "${CA_CERT_FLAG[@]}" backup "${BACKUP_SOURCE}" --exclude-caches --tag harian

echo "Pruning expired snapshots (keep-daily=14, keep-weekly=4)..."
restic "${CA_CERT_FLAG[@]}" forget --keep-daily 14 --keep-weekly 4 --prune

echo "Restic backup complete."
