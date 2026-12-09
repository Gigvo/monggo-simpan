#!/usr/bin/env bash
set -euo pipefail

# Benchmark Lapisan Jaringan (iperf3) & Storage Lokal (fio) — Tabel 4.1
# Jalankan pada node Lab SKJ sebelum atau selama pengujian kinerja.

IPERF_TARGET="${1:-10.10.20.11}"
FIO_MOUNT="${2:-/mnt/data1}"

echo "=== 1. Pengukuran Bandwidth Jaringan (iperf3) ke ${IPERF_TARGET} ==="
if command -v iperf3 >/dev/null 2>&1; then
  iperf3 -c "${IPERF_TARGET}" -P 4 -t 15
else
  echo "iperf3 belum terpasang. Pasang dengan: sudo apt install -y iperf3"
fi

echo "=== 2. Pengukuran Storage Lokal (fio) pada ${FIO_MOUNT} ==="
if command -v fio >/dev/null 2>&1; then
  fio --name=seq_rw_1m \
    --directory="${FIO_MOUNT}" \
    --rw=readwrite --rwmixread=50 --bs=1M --size=1G \
    --numjobs=1 --iodepth=8 --direct=1 --group_reporting \
    --unlink=1

  fio --name=rand_4k_qd16 \
    --directory="${FIO_MOUNT}" \
    --rw=randrw --rwmixread=60 --bs=4k --size=256M \
    --numjobs=1 --iodepth=16 --direct=1 --group_reporting \
    --unlink=1
else
  echo "fio belum terpasang. Pasang dengan: sudo apt install -y fio"
fi
