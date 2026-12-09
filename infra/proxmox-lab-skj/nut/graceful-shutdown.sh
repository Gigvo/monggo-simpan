#!/usr/bin/env bash
set -euo pipefail

# Lab SKJ Graceful Shutdown Sequence (Tabel 5.4)
# Triggered when UPS Online 3 kVA battery < 25%.
# Order: Edge (vm-edge-nginx) -> Control (vm-control-kms) -> MinIO (01..04) -> Proxmox Host
# Startup reverse order: Host -> MinIO -> Vault -> Control -> Edge

SSH_USER="${SSH_USER:-skjadmin}"
DRY_RUN="${DRY_RUN:-false}"

remote_shutdown() {
  local host="$1"
  echo "[NUT] Shutting down ${host}..."
  if [[ "${DRY_RUN}" == "true" ]]; then
    echo "DRY_RUN: ssh ${SSH_USER}@${host} sudo systemctl poweroff"
    return 0
  fi
  ssh -o ConnectTimeout=5 -o BatchMode=yes "${SSH_USER}@${host}" "sudo systemctl poweroff" || true
}

echo "[NUT] Starting Lab SKJ ordered graceful shutdown..."

# 1. Edge Nginx
remote_shutdown "10.10.20.10"
sleep 5

# 2. Control Plane & KMS Vault
remote_shutdown "10.10.10.11"
sleep 5

# 3. Observability
remote_shutdown "10.10.10.12"

# 4. Distributed MinIO Nodes (flush XFS buffers safely)
for ip in 10.10.10.21 10.10.10.22 10.10.10.23 10.10.10.24; do
  remote_shutdown "${ip}"
done

sleep 15

# 5. Proxmox Host (local)
if [[ "${DRY_RUN}" == "true" ]]; then
  echo "DRY_RUN: sudo systemctl poweroff"
else
  echo "[NUT] All VMs signaled. Powering off Proxmox host..."
  sudo systemctl poweroff
fi
