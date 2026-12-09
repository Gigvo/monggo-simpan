# Laporan Hasil Implementasi & Verifikasi Platform Monggo Simpan

Dokumen ini merangkum hasil implementasi teknis, audit keamanan-reliabilitas (*Ponytail Audit*), serta verifikasi *end-to-end* untuk repositori **Monggo Simpan** (`Gigvo/monggo-simpan`) sebagai realisasi dari rancangan pada laporan eksplorasi Data Center Skala Terbatas **Lab SKJ DIKE FMIPA UGM**.

---

## 1. Pemetaan Artefak Implementasi terhadap CPMK (CO-4 hingga CO-7)

| CPMK | Cakupan Implementasi di Repositori | Lokasi Artefak |
|---|---|---|
| **CO-4** (Perancangan, Pembangunan, Pengujian & Penyerahan) | Topologi 3-VLAN (`vlan10_mgmt`, `vlan20_storage`, `vlan30_edge`), klaster 4-node MinIO `EC:4` (16 volume), Nginx TLS 1.3 (`50r/s`, `least_conn`), HashiCorp Vault 1.17 + MinIO KES (`skj-s3-master-key`), Terraform Proxmox VE (7 VM, 26 vCPU, 52 GB RAM, 4 TB raw), Ansible + `nftables`, dan suite uji commissioning 6 skenario (Tabel 2.5). | [docker-compose.yml](../docker-compose.yml), [docker-compose.kms.yml](../docker-compose.kms.yml), [infra/nginx/conf.d/s3-skj.conf](../infra/nginx/conf.d/s3-skj.conf), [infra/proxmox-lab-skj/](../infra/proxmox-lab-skj/), [scripts/commissioning/run_commissioning.py](../scripts/commissioning/run_commissioning.py) |
| **CO-5** (Operasional, Pemeliharaan & Manajemen Kapasitas) | Control Plane FastAPI + PostgreSQL 16 & Web Portal Next.js 15, Restic AES-256 *zero-knowledge* + `systemd` timer, aturan alert Prometheus (Tabel 3.1 termasuk `predict_linear`), Alertmanager, Loki + Promtail audit JSON, 2 dashboard Grafana, serta skrip penggantian disk (`mc admin heal`). | [services/control-plane/](../services/control-plane/), [services/web-portal/](../services/web-portal/), [infra/observability/](../infra/observability/), [scripts/ops/heal-disk.sh](../scripts/ops/heal-disk.sh) |
| **CO-6** (Kinerja, Ekonomi/TCO & SLA) | Skrip benchmark `iperf3`, `fio`, dan `MinIO warp` (mode normal & degraded 3 node), katalog paket flat-rate Rupiah (Tabel 4.5), kalkulator penghematan vs AWS S3 Singapore (`ap-southeast-1`), alur invoice dengan konfirmasi admin, serta matriks SLA (Tabel 4.7). | [scripts/benchmark/](../scripts/benchmark/), [services/control-plane/app/routers/billing.py](../services/control-plane/app/routers/billing.py), [services/web-portal/src/app/billing/page.tsx](../services/web-portal/src/app/billing/page.tsx) |
| **CO-7** (Keberlanjutan/PUE, Keamanan, Regulasi & BCP/DRP) | Simulator PUE (`P_Total / P_IT`, baseline 1,70 → target ≤ 1,50), *Object Lock* WORM (HTTP `403 AccessDenied`), kepatuhan UU PDP (*immutable audit log*, pembatasan *public bucket*, antrean penghapusan kriptografis), isolasi insiden NIST SP 800-61, backup 3-2-1 terenkripsi, dan *graceful shutdown* UPS NUT 3 kVA. | [services/control-plane/app/routers/compliance.py](../services/control-plane/app/routers/compliance.py), [scripts/ops/incident-response.sh](../scripts/ops/incident-response.sh), [scripts/backup/backup-321-controlplane.sh](../scripts/backup/backup-321-controlplane.sh), [infra/proxmox-lab-skj/nut/graceful-shutdown.sh](../infra/proxmox-lab-skj/nut/graceful-shutdown.sh) |

---

## 2. Hasil Audit Teknis & Perbaikan yang Diterapkan

Sebelum disiapkan untuk pengujian lapangan, seluruh kode dan konfigurasi diaudit secara menyeluruh dan diperbaiki pada 16 titik temuan utama:

1. **Perlindungan Data Backup (`init-cluster.sh`):** Menghapus `--expire-days "7"` yang berpotensi menghapus backup aktif setelah 7 hari; diganti ke `--noncurrent-expire-days "30" --expire-delete-marker` agar selaras dengan retensi Restic (14 harian, 4 mingguan).
2. **Kelengkapan Backup 3-2-1 (`backup-321-controlplane.sh`):** Menambahkan `infra/vault/data` ke dalam arsip terenkripsi AES-256-CBC agar kunci master SSE-S3 ikut tercadangkan.
3. **Sinkronisasi IAM MinIO (`keys.py`, `admin.py`, `s3_service.py`):** Penerbitan dan pencabutan `SKJ_...` Access Key kini disinkronkan langsung ke MinIO melalui `mc admin user svcacct add/disable` (dan diblokir dengan HTTP 502 bila gagal).
4. **Penegakan Kuota & Streaming Upload (`buckets.py`, `objects.py`):** Menjumlahkan kuota seluruh bucket per tenant saat pembuatan bucket (mencegah bypass kuota), membaca unggahan secara *chunked* (1 MiB per iterasi) sebelum melewati batas kuota (HTTP 413), serta mengurangi `used_bytes` saat objek ditimpa atau dihapus.
5. **Validasi WORM pada MinIO Berversi (`s3_service.py`, `run_commissioning.py`):** Mengambil `VersionId` saat penghapusan objek WORM agar MinIO mengembalikan HTTP `403 AccessDenied` (bukan sekadar membuat *delete marker*).
6. **Keamanan Bootstrap & Secret Produksi (`config.py`, `auth.py`):** Menolak startup di luar mode `development`/`test` bila masih memakai secret placeholder `"dev-only"`, memblokir login akun non-aktif (`is_active=False`), mengubah paket bawaan non-`.ac.id` ke `free-trial` (5 GB), dan mendukung `ADMIN_BOOTSTRAP_EMAIL`.
7. **Alertmanager & KMS TLS (`alertmanager.yml`, `docker-compose.yml`, `docker-compose.kms.yml`):** Membersihkan sintaks `${VAR}` literal yang tidak didukung Alertmanager, menghapus `--auth=off` pada KES, serta menyediakan `docker-compose.kms.yml` untuk mengaktifkan `MINIO_KMS_KES_*` pada 4 node MinIO.
8. **Optimasi & Konsistensi (`security.py`, `s3_service.py`, `billing.py`, `objects.py`):** Menghapus middleware rate limiter in-memory yang redundan (digantikan rate limit Nginx per IP klien), melakukan caching instance `MinIOStorageBackend` + `asyncio.to_thread(...)`, sanitasi header `Content-Disposition`, zona waktu `Asia/Jakarta` (WIB) serta status `pending` → konfirmasi admin untuk invoice berbayar, dan pembersihan kode mati (`vault_addr`, endpoint duplikat `/compare-aws`).
9. **Kesiapan Provisioning Lab SKJ (`terraform/main.tf`, `ansible/site.yml`, `restic-restore-verify.sh`):** Menambahkan antarmuka VLAN 10 pada `vm-edge-nginx` agar Ansible tidak terblokir `nftables`, men-template konfigurasi Nginx bare-metal (`10.10.20.x`), mounting disk berdasarkan `UUID` dari `blkid`, serta mendukung nama berkas berspasi pada verifikasi SHA-256 Restic (`-print0` / `xargs -0`).

---

## 3. Hasil Verifikasi Aktual

Seluruh pengujian berikut dijalankan ulang secara lokal **setelah perbaikan akhir**:

| Komponen / Pengujian | Perintah Verifikasi (`zsh`) | Hasil Aktual |
|---|---|---|
| **Control Plane — Linter** | `.venv/bin/ruff check app tests` | **Lulus** (0 error) |
| **Control Plane — Unit & Integration Tests** | `.venv/bin/pytest --cov=app --cov-report=term-missing --cov-fail-under=80` | **13 passed, coverage 92,07%** (DB SQLite async terisolasi + `InMemoryStorageBackend`; `MinIOStorageBackend` diuji via mock `boto3`/`subprocess`) |
| **Control Plane — Live HTTP E2E** | `uvicorn app.main:app --port 18080` + skrip klien `httpx` | **LIVE_HTTP_E2E_ALL_PASSED** (`/health`, `/metrics`, `.ac.id` admin + tenant register, WORM 403, delete `used_bytes`, key + Restic bundle, billing `pending` → konfirmasi admin, NIST containment, UU PDP erasure, PUE = 1,48, audit log) |
| **Web Portal — Lint, Typecheck, Test & Build** | `npm run lint && npx tsc --noEmit && npm test && npm run build` | **Lulus penuh** (ESLint 0 error, TypeScript 0 error, Vitest 4/4 passed, Next.js build 10/10 halaman statis) |
| **Docker Compose & Skrip Infra** | `docker compose config --quiet`, `docker compose -f docker-compose.yml -f docker-compose.kms.yml --profile kms config --quiet`, `bash -n`, `py_compile` | **Valid** seluruhnya |

---

## 4. Batasan Pengujian & Langkah Uji Lapangan di Lab SKJ

Karena daemon Docker (`dockerd`) dan perangkat keras fisik Proxmox VE Lab SKJ tidak aktif pada mesin pengerjaan saat verifikasi ini dijalankan, pengujian runtime kontainer penuh belum dieksekusi secara langsung. Pada lingkungan Lab SKJ atau mesin dengan Docker aktif, jalankan urutan berikut untuk pengambilan data lapangan:

```zsh
cd /home/dika/monggo-simpan
cp .env.example .env
# Sesuaikan secret di .env sebelum menjalankan stack
make up
make init-cluster
python3 scripts/commissioning/run_commissioning.py --endpoint https://localhost --test-failover
./scripts/benchmark/run-network-storage-bench.sh 10.10.20.11 /mnt/data1
./scripts/benchmark/run-warp-bench.sh --mode normal
./scripts/benchmark/run-warp-bench.sh --mode degraded
```
