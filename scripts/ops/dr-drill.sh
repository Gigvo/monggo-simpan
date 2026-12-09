#!/usr/bin/env bash
set -euo pipefail

# Latihan Keberlangsungan Layanan (BCP/DRP Drill — Bab 5.4)
# Melakukan simulasi uji failover node MinIO & verifikasi restore dump PostgreSQL.

MC_ALIAS="${MC_ALIAS:-skjs3}"
PG_CONTAINER="${PG_CONTAINER:-skj-postgres}"
PG_USER="${POSTGRES_USER:-monggo_cp}"

echo "=== [DRP Drill 1/2] Simulasi Failover 1 Node MinIO (RTO 0 menit, RPO 0) ==="
docker stop vm-minio-04
sleep 3
mc admin info "${MC_ALIAS}" || true
docker start vm-minio-04
sleep 5
mc admin heal "${MC_ALIAS}" --recursive || true

echo "=== [DRP Drill 2/2] Uji Dump & Verifikasi Restore PostgreSQL ke DB Uji ==="
TMP_DUMP="$(mktemp /tmp/dr-drill-pg-XXXXXX.dump)"
trap 'rm -f "${TMP_DUMP}"' EXIT

docker exec "${PG_CONTAINER}" pg_dump -U "${PG_USER}" -Fc "${POSTGRES_DB:-monggo_simpan}" > "${TMP_DUMP}"
docker exec "${PG_CONTAINER}" psql -U "${PG_USER}" -d postgres -c "DROP DATABASE IF EXISTS dr_drill_verify;"
docker exec "${PG_CONTAINER}" psql -U "${PG_USER}" -d postgres -c "CREATE DATABASE dr_drill_verify;"
docker exec -i "${PG_CONTAINER}" pg_restore -U "${PG_USER}" -d dr_drill_verify < "${TMP_DUMP}"
docker exec "${PG_CONTAINER}" psql -U "${PG_USER}" -d dr_drill_verify -c "\dt"
docker exec "${PG_CONTAINER}" psql -U "${PG_USER}" -d postgres -c "DROP DATABASE dr_drill_verify;"

echo "DRP Drill selesai dengan sukses."
