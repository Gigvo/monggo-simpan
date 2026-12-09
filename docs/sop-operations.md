# SOP Operasional Harian, Pemeliharaan & Manajemen Kapasitas (BAB III)

## 1. Pemantauan & Ambang Batas Alertmanager (Tabel 3.1)

Aturan alert diimplementasikan pada [alerts.yml](../infra/observability/prometheus/alerts.yml) dengan interval scrape `15s`:

| Kategori | Metrik | Warning | Critical | Tindakan Operator |
|---|---|---|---|---|
| Ketersediaan | Status drive / node MinIO | 1 drive offline | 1 node offline / API down | Cek `systemd` & VLAN 20; jalankan failover/restart. |
| Kapasitas Storage | Utilisasi efektif klaster | ≥ 75% | ≥ 85% | Evaluasi kuota, lifecycle prune, siapkan ekspansi disk. |
| Kesehatan Disk | SMART Reallocated Sector / Suhu HDD | > 0 bad sector / > 45 °C | > 10 bad sector / > 52 °C | Siapkan cold spare HDD dan jadwalkan penggantian. |
| Kinerja API | Latensi p95 & Error 5xx | p95 > 500 ms / 5xx > 1% | p95 > 1.500 ms / 5xx > 5% | Audit trafik Nginx, cek disk I/O atau serangan DDoS. |
| Komputasi | CPU & RAM VM/Host | ≥ 80% (10 mnt) | ≥ 92% (5 mnt) | Identifikasi proses dominan; scale-up vCPU/RAM. |
| Fasilitas Lab SKJ | Suhu ruang rak & Baterai UPS | > 25 °C / UPS < 60% | > 28 °C / UPS < 25% | Periksa AC ruang server; jalankan graceful shutdown bila UPS kritis. |

## 2. Jadwal Pemeliharaan Preventif (Tabel 3.2)

- **Harian:** Verifikasi dashboard Grafana (`s3-cluster-overview` & `lab-skj-facility-sla`), tinjau alert Telegram, dan pastikan backup metadata PostgreSQL & Vault berjalan.
- **Mingguan:** Audit log Loki (upaya login gagal, rate-limit hit `429`), cek SMART seluruh disk, dan validasi kuota tenant.
- **Bulanan:** Rolling security patch Ubuntu Server 24.04 & MinIO per node tanpa downtime, uji restore Restic & PostgreSQL (`scripts/ops/dr-drill.sh`), serta rotasi log.
- **Triwulanan:** Pembersihan filter debu rak 12U, pengecekan konektor PDU & kabel SFP+, kalibrasi sensor suhu, dan uji baterai UPS Online 3 kVA.

## 3. Pemeliharaan Korektif Penggantian Disk Rusak

Jalankan skrip 5 langkah pada [heal-disk.sh](../scripts/ops/heal-disk.sh):

```zsh
sudo ./scripts/ops/heal-disk.sh /dev/sdc /mnt/data2 skjs3
```

Skrip ini memverifikasi status via `mc admin info`, melepas mount lama, memformat disk pengganti dengan XFS + UUID persisten, dan menjalankan `mc admin heal skjs3 --recursive`.

## 4. Manajemen Kapasitas

- Prediksi kapasitas menggunakan `predict_linear(minio_cluster_capacity_usable_free_bytes[6h], 7 * 24 * 3600) <= 0`.
- Optimasi otomatis menggunakan lifecycle policy bucket (pembersihan non-current versions dan abort multipart upload gagal > 7 hari).
- Ekspansi horizontal (**Scale-Out**) dilakukan tanpa downtime dengan menambah server pool 4 node baru pada `MINIO_VOLUMES`.
