# Rencana Keberlangsungan Layanan & Pemulihan Bencana (BCP / DRP — BAB V)

## 1. Matriks Target RTO, RPO & Prosedur Failover/Failback (Tabel 5.4)

| Skenario Gangguan | RTO | RPO | Prosedur Failover, Pemulihan & Failback |
|---|---|---|---|
| Kegagalan 1–4 Disk atau 1 Node MinIO | **0 menit** (Zero Downtime) | **0** (Zero Data Loss) | Nginx (`fail_timeout=10s`) otomatis mengalihkan trafik ke 3 node sehat; ganti disk rusak dan jalankan `mc admin heal skjs3 --recursive`. |
| Kegagalan VM Edge Nginx atau Control Plane | **< 30 menit** | **≤ 1 jam** | Data plane MinIO tetap aktif; pulihkan VM dari snapshot Proxmox serta restore dump PostgreSQL & Vault; verifikasi endpoint HTTPS. |
| Pemadaman Listrik PLN Lab SKJ | **< 30 menit** (pascalistrik pulih) | **0** (Zero Data Loss) | UPS Online 3 kVA menopang beban (20–25 mnt). Pada baterai < 25%, NUT mengeksekusi graceful shutdown terurut. |
| Kegagalan Total Host / Bencana Lokal | **< 4 jam** | **≤ 24 jam** | Aktivasi host cadangan, deploy stack dari repo IaC, restore kunci Vault & database PostgreSQL dari salinan offsite 3-2-1. |

## 2. Urutan Graceful Shutdown & Startup (UPS Online 3 kVA)

Dikonfigurasi pada [upsmon.conf](../infra/proxmox-lab-skj/nut/upsmon.conf) dan [graceful-shutdown.sh](../infra/proxmox-lab-skj/nut/graceful-shutdown.sh):

- **Urutan Shutdown (Baterai UPS < 25%):** `vm-edge-nginx` → `vm-control-kms` → `vm-observability` → `vm-minio-01..04` → `Proxmox Host`
- **Urutan Startup (Listrik Stabil):** `Proxmox Host` → `vm-minio-01..04` → `Vault` → `Control Plane` → `vm-edge-nginx`

## 3. Strategi Pencadangan 3-2-1 Komponen Kritis

Metadata PostgreSQL, konfigurasi infrastruktur, dan arsip Vault dicadangkan dalam bundel terenkripsi AES-256-CBC menggunakan [backup-321-controlplane.sh](../scripts/backup/backup-321-controlplane.sh):

```zsh
export BACKUP_321_PASSPHRASE="masukkan-passphrase-kuat"
make backup-321
```

## 4. Uji Berkala (DRP Drill)

Latihan simulasi failover node MinIO dan uji restore PostgreSQL dijalankan secara rutin menggunakan [dr-drill.sh](../scripts/ops/dr-drill.sh):

```zsh
./scripts/ops/dr-drill.sh
```
