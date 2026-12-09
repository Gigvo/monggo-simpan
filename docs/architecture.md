# Arsitektur & Topologi Platform Monggo Simpan (Lab SKJ UGM)

Dokumen ini merujuk pada **BAB II (Gambar 2.1)**, **BAB III (Gambar 3.1)**, dan **BAB V (Gambar 5.1)** Laporan Dokumentasi Eksplorasi Platform Layanan S3-Compatible Object Storage dan Automated Backup Lokal pada Data Center Skala Terbatas Lab SKJ DIKE FMIPA UGM.

## 1. Topologi Jaringan 3-VLAN & Alokasi VM (Gambar 2.1)

Seluruh trafik dipisahkan ke dalam tiga segmen VLAN terisolasi:

- **VLAN 10 (`10.10.10.0/24`) — Management & Observability:** SSH admin, Proxmox VE, Prometheus, Grafana, Loki, Alertmanager, NUT UPS.
- **VLAN 20 (`10.10.20.0/24`) — Storage & Control Plane Internal:** Replikasi MinIO Distributed (`EC:4`), komunikasi Nginx → MinIO, HashiCorp Vault & MinIO KES KMS, PostgreSQL.
- **VLAN 30 (`10.10.30.0/24`) — Layanan Publik/Kampus:** Hanya membuka port `443/tcp` (HTTPS/TLS 1.3) menuju `vm-edge-nginx`.

```mermaid
flowchart LR
  Client["Klien S3 / Restic / Browser"] -->|"HTTPS TLS 1.3 (Port 443) - VLAN 30"| Edge["vm-edge-nginx (2 vCPU, 4 GB RAM)"]
  Edge -->|"least_conn + rate_limit 50r/s - VLAN 20"| M1["vm-minio-01 (4x250GB XFS)"]
  Edge -->|"VLAN 20"| M2["vm-minio-02 (4x250GB XFS)"]
  Edge -->|"VLAN 20"| M3["vm-minio-03 (4x250GB XFS)"]
  Edge -->|"VLAN 20"| M4["vm-minio-04 (4x250GB XFS)"]

  Edge -->|"/api/ - VLAN 20"| CP["vm-control-kms (FastAPI, Next.js, PostgreSQL, Vault/KES)"]
  M1 <-->|"SSE-S3 Master Key (Port 7373)"| CP
  M1 <-->|"EC:4 Erasure Coding (12 Data + 4 Parity)"| M2
  M2 <--> M3
  M3 <--> M4

  Obs["vm-observability (Prometheus, Grafana, Loki, Alertmanager)"] -->|"Scrape 15s - VLAN 10"| M1
  Obs -->|"VLAN 10"| CP
  Obs -->|"VLAN 10"| Edge
```

## 2. Alokasi Sumber Daya & Kapasitas (Tabel 2.3 & Tabel 2.4)

| Node / VM | vCPU | RAM | Storage | VLAN & IP |
|---|---:|---:|---|---|
| `vm-edge-nginx` | 2 | 4 GB | 30 GB SSD | VLAN 30 (`10.10.30.10`), VLAN 20 (`10.10.20.10`) |
| `vm-control-kms` | 4 | 8 GB | 60 GB SSD | VLAN 10 (`10.10.10.11`), VLAN 20 (`10.10.20.9`) |
| `vm-observability` | 4 | 8 GB | 100 GB SSD | VLAN 10 (`10.10.10.12`) |
| `vm-minio-01..04` | 4 × 4 | 4 × 8 GB | 4 × (30 GB SSD + 4 × 250 GB) | VLAN 20 (`10.10.20.11..14`), VLAN 10 (`10.10.10.21..24`) |
| **Total** | **26 vCPU** | **52 GB** | **310 GB SSD + 4,00 TB Raw (2,70 TB Efektif EC:4)** | **3 VLAN Terisolasi** |

## 3. Alur Proses Operasional (Runtime Workflow — Gambar 3.1)

1. **Alur Permintaan S3 API:** Klien menandatangani request dengan AWS Signature v4 → HTTPS TLS 1.3 ke Nginx → rate limit `50 r/s` (`burst=100`) → `least_conn` ke salah satu node MinIO sehat → validasi IAM & ambil kunci SSE-S3 dari Vault/KES → tulis 12 blok data + 4 blok paritas (`EC:4`) ke 16 volume XFS → HTTP `200 OK` + audit log ke Loki.
2. **Alur Automated Backup Restic (Zero-Knowledge):** Agen Restic pada perangkat klien memindai delta berkas, melakukan deduplikasi chunk, mengenkripsi secara lokal dengan AES-256, dan mengunggahnya melalui HTTPS ke bucket dengan **Object Lock (WORM)** (`30d` governance retention) sehingga snapshot tetap aman dari ransomware.
