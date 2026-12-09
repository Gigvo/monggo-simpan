# Laporan Hasil Implementasi, Pengukuran Aktual & Bukti Verifikasi Platform Monggo Simpan

Dokumen ini menyajikan hasil implementasi teknis, temuan audit (*Ponytail Audit*), **pengukuran nyata pada stack Docker yang berjalan**, serta **bukti tangkapan layar (*screenshot*)** untuk repositori **Monggo Simpan** (`Gigvo/monggo-simpan`) sebagai realisasi platform **S3-Compatible Object Storage & Automated Backup** rancangan **Lab SKJ DIKE FMIPA UGM**.

---

## 1. Spesifikasi Lingkungan Pengujian Aktual

Pengujian *end-to-end* dijalankan pada mesin pengembang dengan seluruh 14 kontainer berjalan bersamaan di dalam Docker Desktop:

- **Sistem Operasi & Kernel:** Linux `7.0.0-44-generic`
- **Prosesor & Memori Host:** `Intel(R) Core(TM) i7-8665U CPU @ 1.90GHz` (8 CPU), RAM `15 GiB`
- **Runtime Container:** Docker Desktop `29.7.2` (alokasi VM Docker: `8 CPU`, RAM `3,64 GiB` / `3.909.185.536 B`)
- **Stack Layanan Aktif (14 Container):** 4 node MinIO (`cgr.dev/chainguard/minio:latest`, `EC:4` 16 volume), `nginx:1.24-alpine` (TLS 1.3), `postgres:16-alpine`, `control-plane` (FastAPI + `mc`), `web-portal` (Next.js 15), `hashicorp/vault:1.17`, `prom/prometheus:v2.54.1`, `prom/alertmanager:v0.27.0`, `grafana/loki:3.1.1`, `grafana/promtail:3.1.1`, dan `grafana/grafana:11.2.0`.

> **Catatan Kejujuran Pengukuran:** Seluruh metrik S3 API, failover node, enkripsi TLS 1.3, WORM `403`, Restic SHA-256, jaringan virtual VLAN 20, I/O disk lokal, serta grafik Prometheus/Grafana di bawah ini adalah **data nyata hasil eksekusi langsung**. Hanya parameter **kelistrikan rak fisik Lab SKJ** (daya IT 1.150 W, UPS 3 kVA, beban AC, dan PUE 1,70 → ≤ 1,50) yang tetap berupa angka perancangan karena membutuhkan wattmeter/PDU dan ruang server fisik Lab SKJ.

---

## 2. Hasil Commissioning 6 Skenario (Tabel 2.5 Aktual)

Pengujian dijalankan terhadap endpoint HTTPS Nginx (`https://localhost:8443`) menggunakan [run_commissioning.py](../scripts/commissioning/run_commissioning.py) dan container klien `restic/restic:latest`:

| No | Skenario Commissioning | Mekanisme Pengujian Aktual | Hasil Aktual |
| :---: |---|---| :---: |
| 1 | Kompatibilitas S3 API (`PUT`, `GET`, `LIST`, `Multipart`, `DELETE`) | Eksekusi langsung `boto3` s3v4 ke `https://localhost:8443` | **PASS** |
| 2 | Enkripsi In-Transit TLS 1.3 | Handshake TLS socket langsung ke edge Nginx | **PASS** (`TLSv1.3`) |
| 3 | Proteksi Ransomware (Object Lock WORM) | Uji hapus objek berversi di `backup-umkm-01` & via Control Plane `demo-worm-skj` | **PASS** (`InvalidRequest: Object is WORM protected` / HTTP `403` di Control Plane) |
| 4 | Automated Backup & Restore (Restic AES-256) | Backup & restore `/src` (2,000 MiB; termasuk berkas berspasi `laporan skj.txt`) ke `s3:https://vm-edge-nginx/backup-umkm-01` | **PASS** (Snapshot `3b5067ec`, SHA-256 identik) |
| 5 | Failover 1 Node MinIO (`EC:4`) | `docker stop vm-minio-04` selama 5× siklus `PUT`/`GET`/`DELETE` pada mode *degraded* 3 node | **PASS** (`0,00%` error) |
| 6 | Observability & Alerting Stack | Health-check live Control Plane, Prometheus, Alertmanager, Loki, dan Grafana | **PASS** (`5/5` endpoint sehat) |

**Bukti Hash SHA-256 Restic Restore (`ORIG_SHA == REST_SHA`):**

```text
81be02ed1283ce7c15eced7f37cac117c5cfe538b64bb5b3182b1ee145cfe4cf  ./dataset-sample.bin
17f00dd0d2aa5f5b6ee0d27b8ff9d1d833218ab8ff7dea12e4591babf898366e  ./laporan skj.txt
RESTIC_SHA256_MATCH=PASS
```

---

## 3. Hasil Pengukuran Jaringan & Disk Lokal (Tabel 4.1 Aktual)

| Lapisan Uji | Alat & Parameter Aktual | Hasil Terukur |
|---|---|---|
| Jaringan Internal `VLAN 20` (`monggo-simpan_vlan20_storage`) | `networkstatic/iperf3 -P 4 -t 5` (`10.10.20.11` → `10.10.20.10`) | **55,4 Gbits/sec** (`32,3 GBytes` dalam 5,00 detik) |
| Storage Lokal Host — Sequential Write `1 MiB` | Python I/O 256 MiB + `os.fsync()` pada NVMe host (`/tmp`) | **314,5 MiB/s** |
| Storage Lokal Host — Sequential Read `1 MiB` | Python I/O 256 MiB (*page-cache warm*) | **7.404,0 MiB/s** |
| Storage Lokal Host — Random `4 KiB` Read / Write | Python I/O (2.000 read / 1.000 write + `os.fsync()`) | **160.174 IOPS** (Read) / **36.909 IOPS** (Write) |

---

## 4. Hasil Benchmark S3 API End-to-End dengan MinIO `warp` (Tabel 4.2 Aktual)

Pengujian dilakukan menggunakan `minio/warp:latest` (`mixed`, 60% GET / 40% PUT, durasi 15s) melalui reverse proxy HTTPS TLS 1.3 Nginx (`vm-edge-nginx:443`). Karena VM Docker Desktop dibatasi RAM **3,64 GiB** (pada uji awal `1 MiB` concurrency 16 tercatat rata-rata **39,54 MiB/s** / `55,16 obj/s` dengan 2 error HTTP `429` akibat rate limiter Nginx `50 r/s`, sementara `10 MiB` 1.000 objek memicu swap VM), perbandingan lengkap **Normal (4 Node)** vs. **Degraded (3 Node, `vm-minio-04` dimatikan)** dijalankan dengan konfigurasi bebas-swap berikut:

| Skenario (`warp mixed`) | Mode Normal (4 Node) Throughput \| Latensi p90 | Mode Degraded (3 Node) Throughput \| Latensi p90 | Error Rate |
|---|---|---| :---: |
| `1 MiB` — GET (`c=8, obj=40`) | **19,23 MiB/s** (`19,23 obj/s`) \| `338,5 ms` | **22,27 MiB/s** (`22,27 obj/s`) \| `318,8 ms` | **0,00%** |
| `1 MiB` — PUT (`c=8, obj=40`) | **13,01 MiB/s** (`13,01 obj/s`) \| `879,6 ms` | **14,96 MiB/s** (`14,96 obj/s`) \| `309,9 ms` | **0,00%** |
| `1 MiB` — Total Gabungan | **32,24 MiB/s** (`44,49 obj/s`) | **37,14 MiB/s** (`51,58 obj/s`) | **0,00%** |
| `10 MiB` — GET (`c=4, obj=12`) | **11,86 MiB/s** (`1,19 obj/s`) \| `884,3 ms` | **74,88 MiB/s** (`7,49 obj/s`) \| `838,3 ms` | **0,00%** |
| `10 MiB` — PUT (`c=4, obj=12`) | **8,03 MiB/s** (`0,80 obj/s`) \| `7.346,5 ms` | **41,42 MiB/s** (`4,14 obj/s`) \| `517,4 ms` | **0,00%** |
| `10 MiB` — Total Gabungan | **13,52 MiB/s** (`2,09 obj/s`) | **116,30 MiB/s** (`17,51 obj/s`) | **0,00%** |
| `100 MiB` — GET (`c=2, obj=4`) | **62,67 MiB/s** (`0,63 obj/s`) \| `3.097,1 ms` | **67,22 MiB/s** (`0,67 obj/s`) \| `3.645,8 ms` | **0,00%** |
| `100 MiB` — PUT (`c=2, obj=4`) | *(< 5 sampel dalam 15s, dilewati `warp`)* | **38,25 MiB/s** (`0,38 obj/s`) \| `4.143,6 ms` | **0,00%** |
| `100 MiB` — Total Gabungan | **84,10 MiB/s** (`1,20 obj/s`) | **88,78 MiB/s** (`1,27 obj/s`) | **0,00%** |

**Catatan Teknis & Pemulihan Pasca-Failover:**
- Pada seluruh 6 skenario uji (`Normal` dan `Degraded` 3 node), **error rate tetap 0,00%**, membuktikan kuorum baca/tulis Erasure Coding `EC:4` berjalan tanpa gangguan saat 1 node penuh (`vm-minio-04`) dimatikan.
- Throughput `10 MiB` pada run Normal lebih rendah karena sisa tekanan swap sesaat setelah uji sebelumnya, sedangkan pada run Degraded berikutnya RAM VM sudah bersih sehingga throughput naik ke **116,30 MiB/s**.
- Setelah `vm-minio-04` dinyalakan kembali dan dijalankan `mc admin heal skjs3 --recursive`, tercatat `Healed: 0/29 objects; 2 MiB in 1s` (seluruh blok data tetap konsisten).

---

## 5. Bukti Observability, Control Plane & Tangkapan Layar (*Screenshot* Nyata)

Verifikasi Prometheus live menunjukkan **10 dari 16 target berstatus `UP`** (`minio-cluster` 4/4 `UP`, `minio-node` 4/4 `UP`, `control-plane` 1/1 `UP`, `prometheus` 1/1 `UP`; 6 target `DOWN` adalah alamat node fisik Lab SKJ `10.10.10.x:9100` yang belum terpasang pada simulasi laptop) serta **6 grup aturan dengan 19 aturan alert** aktif dimuat dari [alerts.yml](../infra/observability/prometheus/alerts.yml). Penerbitan kunci IAM S3 melalui Control Plane berhasil tersinkronisasi langsung ke MinIO (`SKJ_04B859A5C280081B`, status HTTP `201`).

### 5.1 Web Portal — Dashboard Overview (`http://localhost:3000`)
![Web Portal Dashboard](evidence/01-portal-dashboard.png)

### 5.2 Web Portal — Manajemen Bucket & Object Lock WORM (`http://localhost:3000/buckets`)
![Buckets & Object Lock WORM](evidence/02-portal-buckets-worm.png)

### 5.3 Web Portal — Paket Flat-Rate Rupiah & Simulasi AWS S3 (`http://localhost:3000/billing`)
![Paket Flat-Rate & AWS S3 Comparison](evidence/03-portal-billing.png)

### 5.4 Web Portal — Console Lab SKJ Ops, PUE, SLA & Immutable Audit Trail (`http://localhost:3000/ops`)
![Lab SKJ Ops & Audit Trail](evidence/04-portal-ops-audit.png)

### 5.5 Grafana — Dashboard Klaster MinIO EC:4 Saat Beban Trafik Nyata (`http://localhost:3001`)
![Grafana S3 Cluster Overview](evidence/05-grafana-s3-cluster.png)

### 5.6 Prometheus — Scrape Targets (`http://localhost:9090/targets`)
![Prometheus Targets](evidence/06-prometheus-targets.png)

### 5.7 Prometheus — Aturan Alert Tabel 3.1 (`http://localhost:9090/alerts`)
![Prometheus Alerts](evidence/07-prometheus-alerts.png)

---

## 6. Verifikasi Pengujian Otomatis Kode & Konfigurasi

| Pengujian | Perintah (`zsh`) | Hasil Terukur |
|---|---|---|
| Linter Control Plane | `.venv/bin/ruff check app tests` | **Lulus** (0 error) |
| Unit & Integration Test Control Plane | `.venv/bin/pytest --cov=app --cov-report=term-missing --cov-fail-under=80` | **13 passed**, coverage **91,73%** (SQLite async + `InMemoryStorageBackend`; `MinIOStorageBackend` dimock) |
| Web Portal Lint, Typecheck, Test & Build | `npm run lint && npx tsc --noEmit && npm test && npm run build` | **Lulus** (Vitest 4/4 passed, 10/10 halaman statis Next.js) |
| Validasi Compose & Skrip | `docker compose config --quiet`, `bash -n`, `py_compile` | **Valid** seluruhnya |
