#!/usr/bin/env bash
set -euo pipefail

# Prosedur Pemeliharaan Korektif Penggantian Disk Rusak 5 Langkah (Bab 3.3)
# Penggunaan: ./heal-disk.sh <device> <mount_point> [alias]
# Contoh:    sudo ./heal-disk.sh /dev/sdc /mnt/data2 skjs3

DEVICE="${1:?Masukkan device block disk baru, misal /dev/sdc}"
MOUNT_POINT="${2:?Masukkan mount point, misal /mnt/data2}"
MC_ALIAS="${3:-skjs3}"

echo "[1/5] Memeriksa status drive saat ini pada klaster ${MC_ALIAS}..."
mc admin info "${MC_ALIAS}"

echo "[2/5] Melepas mount point lama ${MOUNT_POINT} (jika masih terpasang)..."
if mountpoint -q "${MOUNT_POINT}"; then
  umount "${MOUNT_POINT}"
fi

echo "[3/5] Memformat ${DEVICE} ke sistem berkas XFS dan memperbarui mount..."
mkfs.xfs -f "${DEVICE}"
UUID="$(blkid -s UUID -o value "${DEVICE}")"
mkdir -p "${MOUNT_POINT}"
mount -U "${UUID}" "${MOUNT_POINT}"
chown -R minio-user:minio-user "${MOUNT_POINT}" || true
echo "Pastikan /etc/fstab diperbarui ke: UUID=${UUID} ${MOUNT_POINT} xfs defaults,noatime 0 0"

echo "[4/5] Menjalankan pemulihan blok paritas EC:4 (mc admin heal --recursive)..."
mc admin heal "${MC_ALIAS}" --recursive

echo "[5/5] Verifikasi akhir status seluruh drive..."
mc admin info "${MC_ALIAS}"
