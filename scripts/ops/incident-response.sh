#!/usr/bin/env bash
set -euo pipefail

# SOP Penanganan Insiden Keamanan NIST SP 800-61 Tahap 2 Containment (Bab 5.3)
# Penggunaan:
#   ./incident-response.sh disable-key <access_key_id>
#   ./incident-response.sh block-ip <ip_address>
#   ./incident-response.sh freeze-bucket <bucket_name>
#   ./incident-response.sh export-evidence <output_dir>

ACTION="${1:?Gunakan aksi: disable-key | block-ip | freeze-bucket | export-evidence}"
TARGET="${2:?Masukkan target parameter}"
MC_ALIAS="${MC_ALIAS:-skjs3}"
CP_API="${CP_API:-http://localhost:8000}"

case "${ACTION}" in
  disable-key)
    echo "[NIST Containment] Menonaktifkan IAM Access Key ${TARGET}..."
    mc admin user svcacct disable "${MC_ALIAS}" "${TARGET}" || true
    if [[ -n "${ADMIN_JWT:-}" ]]; then
      curl -sf -X POST "${CP_API}/api/v1/admin/containment/revoke-key/${TARGET}" \
        -H "Authorization: Bearer ${ADMIN_JWT}" >/dev/null
    fi
    echo "Key ${TARGET} dinonaktifkan."
    ;;

  block-ip)
    echo "[NIST Containment] Memblokir IP ${TARGET} pada nftables..."
    sudo nft add rule inet filter input ip saddr "${TARGET}" drop
    echo "IP ${TARGET} diblokir."
    ;;

  freeze-bucket)
    echo "[NIST Containment] Membekukan bucket ${TARGET} ke mode isolasi read-only..."
    mc anonymous set none "${MC_ALIAS}/${TARGET}" || true
    if [[ -n "${ADMIN_JWT:-}" ]]; then
      curl -sf -X POST "${CP_API}/api/v1/admin/containment/freeze-bucket/${TARGET}?freeze=true" \
        -H "Authorization: Bearer ${ADMIN_JWT}" >/dev/null
    fi
    echo "Bucket ${TARGET} dibekukan."
    ;;

  export-evidence)
    mkdir -p "${TARGET}"
    echo "[NIST Eradication/Post-Incident] Mengumpulkan bukti log Nginx & audit API ke ${TARGET}..."
    docker logs vm-edge-nginx --since 24h > "${TARGET}/nginx-edge-24h.log" 2>&1 || true
    docker logs vm-control-cp --since 24h > "${TARGET}/control-plane-24h.log" 2>&1 || true
    echo "Bukti log tersimpan di ${TARGET}."
    ;;

  *)
    echo "Aksi tidak dikenal: ${ACTION}" >&2
    exit 1
    ;;
esac
