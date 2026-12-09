#!/usr/bin/env bash
set -euo pipefail

# Verify Restic backup integrity by restoring latest snapshot and comparing SHA-256 checksums (Tabel 2.5 #4).

SOURCE_DIR="$(realpath "${1:-/srv/data-penting}")"
RESTORE_DIR="$(mktemp -d /tmp/restic-verify-XXXXXX)"
trap 'rm -rf "${RESTORE_DIR}"' EXIT

export AWS_ACCESS_KEY_ID="${AWS_ACCESS_KEY_ID:?Set AWS_ACCESS_KEY_ID}"
export AWS_SECRET_ACCESS_KEY="${AWS_SECRET_ACCESS_KEY:?Set AWS_SECRET_ACCESS_KEY}"
export RESTIC_REPOSITORY="${RESTIC_REPOSITORY:-s3:https://s3.labskj.internal/backup-umkm-01}"
export RESTIC_PASSWORD="${RESTIC_PASSWORD:?Set RESTIC_PASSWORD}"
CA_CERT_FLAG=()
if [[ -n "${RESTIC_CACERT:-}" ]]; then
  CA_CERT_FLAG=(--cacert "${RESTIC_CACERT}")
fi

echo "Restoring latest snapshot to ${RESTORE_DIR}..."
restic "${CA_CERT_FLAG[@]}" restore latest --target "${RESTORE_DIR}"

echo "Comparing SHA-256 checksums..."
ORIG_HASH=$(cd "${SOURCE_DIR}" && find . -type f -print0 | sort -z | xargs -0 sha256sum)
REST_HASH=$(cd "${RESTORE_DIR}${SOURCE_DIR}" && find . -type f -print0 | sort -z | xargs -0 sha256sum)

if [[ "${ORIG_HASH}" == "${REST_HASH}" ]]; then
  echo "PASS: Restored files match source SHA-256 checksums identically."
else
  echo "FAIL: Checksum mismatch detected!" >&2
  exit 1
fi
