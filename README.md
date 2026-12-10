# Monggo Simpan — S3-Compatible Object Storage & Automated Backup Platform

Implementasi platform **Layanan S3-Compatible Object Storage dan Automated Backup Lokal** berbasis **MinIO Distributed (`EC:4`)** dan **Restic (AES-256 Zero-Knowledge)** yang dirancang untuk fasilitas skala terbatas data center **Laboratorium Sistem Komputer dan Jaringan (Lab SKJ), DIKE FMIPA UGM**.

---

## Arsitektur Sistem (3-VLAN & Two-Layer Separation)

```mermaid
flowchart TB
  User["Klien S3 / Restic / Browser"] -->|"HTTPS TLS 1.3 (Port 443) - VLAN 30"| Nginx["Edge Nginx (least_conn + 50 r/s rate limit)"]
  Nginx -->|"VLAN 20 Storage"| MinIO["Klaster MinIO Distributed 4 Node × 4 Volume (EC:4)"]
  Nginx -->|"/api/ - VLAN 20"| CP["Control Plane FastAPI + PostgreSQL 16"]
  User -->|"Port 3000"| Portal["Web Portal Next.js 15"]
  Portal --> CP
  MinIO <-->|"SSE-S3 Master Key (Port 7373)"| KMS["HashiCorp Vault 1.17 + MinIO KES"]
  Obs["Prometheus + Alertmanager + Loki + Grafana"] -->|"Scrape 15s - VLAN 10"| MinIO
  Obs --> CP
  Obs --> Nginx
```

---

## Struktur Repositori

- `docker-compose.yml` — Simulasi klaster lengkap: 4 node MinIO (`EC:4`), Nginx TLS 1.3, PostgreSQL 16, FastAPI Control Plane, Next.js 15 Web Portal, HashiCorp Vault + KES (`--profile kms`), Prometheus, Alertmanager, Loki, Promtail, dan Grafana.
- `services/control-plane/` — Backend FastAPI (Python 3.12) untuk manajemen tenant (auto-deteksi email `.ac.id`), bucket & kuota, Object Lock WORM, penerbitan Access Key, generator bundel Restic, kalkulator flat-rate Rupiah vs AWS S3, audit trail UU PDP, dan aksi isolasi insiden NIST SP 800-61.
- `services/web-portal/` — Portal manajemen berbasis Next.js 15 + React 19 + Tailwind CSS.
- `infra/nginx/` — Konfigurasi reverse proxy TLS 1.3, rate limiting `50r/s`, dan generator sertifikat lokal.
- `infra/vault/` — Konfigurasi HashiCorp Vault 1.17, MinIO KES, dan skrip inisialisasi kunci `skj-s3-master-key`.
- `infra/observability/` — Aturan alert Prometheus (Tabel 3.1), Alertmanager (Telegram/Email), Loki/Promtail, dan 2 dashboard Grafana siap pakai.
- `infra/proxmox-lab-skj/` — Infrastructure as Code (Terraform Proxmox VE untuk 7 VM / 26 vCPU / 52 GB RAM / 4 TB raw, Ansible playbook + `nftables` + Keepalived VRRP, dan skrip graceful shutdown UPS NUT 3 kVA).
- `scripts/` — Skrip otomasi backup Restic & 3-2-1 (`scripts/backup/`), uji commissioning 6 skenario (`scripts/commissioning/`), benchmark `iperf3`/`fio`/`warp` (`scripts/benchmark/`), dan SOP korektif/insiden/DRP (`scripts/ops/`).
- `docs/` — Dokumentasi lengkap [Arsitektur](docs/architecture.md), [SOP Operasional](docs/sop-operations.md), [Keamanan NIST SP 800-61 & UU PDP](docs/sop-security-nist-800-61.md), [BCP/DRP](docs/bcp-drp.md), dan [Ekonomi, SLA & PUE](docs/economics-sla-pue.md).

---

## Quickstart (Zsh / Git Bash)

1. Salin berkas environment dan sesuaikan kredensial lokal (port default Nginx sudah diset ke `8080`/`8443` agar tidak bentrok dengan port `80`/`443` Windows/macOS):

```zsh
cp .env.example .env
```

2. Buat sertifikat TLS lokal dan jalankan seluruh layanan:

```zsh
make up
```

Atau tanpa `make` (misalnya di Git Bash Windows):

```zsh
./infra/nginx/generate-certs.sh
docker compose up -d --build
```

3. Inisialisasi klaster MinIO (`backup-umkm-01` dengan Object Lock WORM 30 hari & kuota 250 GB):

```zsh
make init-cluster
# atau langsung: ./infra/minio/init-cluster.sh
```

4. Akses antarmuka layanan:
- **Web Portal (Next.js 15):** `http://localhost:3000`
- **Control Plane API (Swagger):** `http://localhost:8000/docs`
- **S3 Endpoint (Nginx TLS 1.3):** `https://localhost:8443` (`s3.labskj.internal`)
- **Grafana Observability:** `http://localhost:3001`
- **Prometheus / Alertmanager:** `http://localhost:9090` / `http://localhost:9093`

---

## Pengujian, Commissioning & Benchmark

Menjalankan unit/integration test Control Plane (target coverage ≥ 80%) dan Web Portal:

```zsh
make test-backend
make test-frontend
```

Menjalankan verifikasi Commissioning (Tabel 2.5) terhadap klaster aktif:

```zsh
python3 scripts/commissioning/run_commissioning.py --endpoint https://localhost
```

Menjalankan benchmark S3 API (`MinIO warp`) dalam mode normal maupun degraded (1 node mati):

```zsh
./scripts/benchmark/run-warp-bench.sh --mode normal
./scripts/benchmark/run-warp-bench.sh --mode degraded
```
