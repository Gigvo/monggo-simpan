#!/usr/bin/env bash
set -euo pipefail
export MSYS_NO_PATHCONV=1

# Initialize MinIO Distributed Cluster (Cuplikan 2.3):
# - Alias skjs3
# - Bucket backup-umkm-01 with Object Lock (WORM), 30d default governance retention, 250GB quota
# - Bucket benchmark-skj for MinIO warp performance tests
# - 30-day noncurrent version & delete-marker cleanup lifecycle rule

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
if [[ -f "${REPO_ROOT}/.env" ]]; then
  while IFS= read -r line || [[ -n "${line}" ]]; do
    line="${line%$'\r'}"
    [[ -z "${line}" || "${line}" == \#* || "${line}" != *=* ]] && continue
    key="${line%%=*}"
    val="${line#*=}"
    key="${key// /}"
    val="${val#\"}" ; val="${val%\"}"
    val="${val#\'}" ; val="${val%\'}"
    case "${key}" in
      MINIO_ROOT_USER|MINIO_ROOT_PASSWORD|MINIO_INTERNAL_ENDPOINT|DOCKER_NETWORK)
        if [[ -z "${!key:-}" ]]; then
          export "${key}=${val}"
        fi
        ;;
    esac
  done < "${REPO_ROOT}/.env"
fi

MINIO_ENDPOINT="${MINIO_INTERNAL_ENDPOINT:-http://minio1:9000}"
MINIO_USER="${MINIO_ROOT_USER:-skj-s3-admin}"
MINIO_PASS="${MINIO_ROOT_PASSWORD:-dev-only-change-in-env-9981}"
DOCKER_NETWORK="${DOCKER_NETWORK:-monggo-simpan_vlan20_storage}"

run_mc() {
  docker run --rm --network "${DOCKER_NETWORK}" \
    -e "MC_HOST_skjs3=http://${MINIO_USER}:${MINIO_PASS}@minio1:9000" \
    cgr.dev/chainguard/minio-client:latest "$@"
}

echo "Checking MinIO cluster health via ${MINIO_ENDPOINT}..."
run_mc admin info skjs3

echo "Creating WORM bucket backup-umkm-01 with 30-day governance retention & 250 GB quota..."
run_mc mb --ignore-existing --with-lock skjs3/backup-umkm-01
run_mc retention set --default governance "30d" skjs3/backup-umkm-01
run_mc quota set skjs3/backup-umkm-01 --size 250GB

echo "Creating benchmark bucket benchmark-skj..."
run_mc mb --ignore-existing skjs3/benchmark-skj

echo "Applying 30-day noncurrent version & delete-marker cleanup rule..."
run_mc ilm rule add --noncurrent-expire-days "30" --expire-delete-marker skjs3/backup-umkm-01 || true

echo "Cluster initialization complete."
