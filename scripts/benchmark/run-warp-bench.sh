#!/usr/bin/env bash
set -euo pipefail

# Benchmark S3 API End-to-End Menggunakan MinIO warp (Cuplikan 4.1 & Tabel 4.2)
# Menguji ukuran objek 1MiB, 10MiB, 100MiB dengan concurrency=16, durasi=5m, 60% GET / 40% PUT.

MODE="normal"
if [[ "${1:-}" == "--mode" && -n "${2:-}" ]]; then
  MODE="$2"
fi

HOST="${WARP_HOST:-s3.labskj.internal:443}"
ACCESS_KEY="${MINIO_ROOT_USER:-skj-s3-admin}"
SECRET_KEY="${MINIO_ROOT_PASSWORD:-dev-only-change-in-env-9981}"
BUCKET="${S3_BUCKET_BENCH:-benchmark-skj}"
CONCURRENCY="${WARP_CONCURRENCY:-16}"
DURATION="${WARP_DURATION:-5m}"
OUT_DIR="${WARP_OUT_DIR:-./backups/warp-${MODE}}"

mkdir -p "${OUT_DIR}"

if ! command -v warp >/dev/null 2>&1; then
  echo "Binary 'warp' tidak ditemukan. Unduh dari https://github.com/minio/warp/releases" >&2
  exit 1
fi

if [[ "${MODE}" == "degraded" ]]; then
  echo "[MODE DEGRADED] Menghentikan vm-minio-04 untuk simulasi failover 1 node..."
  docker stop vm-minio-04
  trap 'echo "Menyalakan kembali vm-minio-04..."; docker start vm-minio-04' EXIT
fi

for SIZE in 1MiB 10MiB 100MiB; do
  echo "=== Menjalankan warp mixed (${SIZE}, concurrent=${CONCURRENCY}, duration=${DURATION}, mode=${MODE}) ==="
  warp mixed \
    --host="${HOST}" \
    --tls \
    --insecure \
    --access-key="${ACCESS_KEY}" \
    --secret-key="${SECRET_KEY}" \
    --bucket="${BUCKET}" \
    --obj.size="${SIZE}" \
    --concurrent="${CONCURRENCY}" \
    --duration="${DURATION}" \
    --get-distrib=60 \
    --put-distrib=40 \
    --benchdata="${OUT_DIR}/warp-${SIZE}"
done

echo "Benchmark warp (${MODE}) selesai. Hasil disimpan di ${OUT_DIR}."
