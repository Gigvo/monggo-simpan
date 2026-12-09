# Analisis Ekonomi, SLA, & Efisiensi Energi / PUE (BAB IV & BAB V)

## 1. Ringkasan Investasi (CAPEX), OPEX & TCO 3 Tahun (Tabel 4.3, 4.4, 4.6)

| Indikator | Skala Terbatas Lab SKJ (2,7 TB Efektif) | Skala Produksi Fase 1 (324 TB Siap Jual) |
|---|---|---|
| **Total CAPEX** | Rp88.000.000 (valuasi aset lab) | Rp480.000.000 |
| **Total OPEX / Tahun** | Rp36.000.000 / tahun (Rp3,00 Jt/bln) | Rp144.000.000 / tahun (Rp12,00 Jt/bln) |
| **TCO 3 Tahun (36 Bulan)** | Rp196.000.000 | Rp912.000.000 (Rp25,33 Jt/bln) |
| **Biaya Kepemilikan Efektif / TB / Bln** | Rp2.016.460 / TB / bln | **Rp78.189 / TB / bln** |
| **BEP Operasional** | Non-komersial (riset & edukasi) | **120 TB terjual** (utilisasi 37,0%) |
| **Laba Operasional (Utilisasi 80% = 260 TB)** | — | Rp168.000.000 / tahun (EBITDA 53,8%) |
| **Payback Period (Utilisasi 80%)** | — | **2,86 tahun (~34 bulan)** |
| **Perbandingan vs AWS S3 + 1× Egress/bln** | Hemat signifikan untuk riset lokal | **Hemat > 90%** (Rp100 rb vs Rp1,84 Jt / TB / bln) |

## 2. Skema Paket Flat-Rate Rupiah (Tabel 4.5)

| Paket Layanan | Kuota | Egress | Harga / Bulan | Target Segmen |
|---|---:|---|---:|---|
| Mahasiswa / Starter | 15 GB | Unlimited (FUP) | Gratis (KTM / `.ac.id`) | Portofolio & tugas kuliah |
| Developer Pro | 250 GB | Unlimited | Rp35.000 | Developer & aplikasi web |
| Kreator / UMKM | 1 TB | Unlimited | Rp110.000 | Automated backup Restic (3 perangkat) |
| Tim / Bisnis | 5 TB | Unlimited | Rp475.000 | Multi-user IAM, Object Lock WORM |
| Enterprise / Riset | ≥ 10 TB | Dedicated | Rp90.000 / TB | SLA 99,9%, IP whitelisting, dataset riset |

## 3. Matriks Komitmen SLA (Tabel 4.7)

- **Ketersediaan (Availability):** 99,5% / bulan (Lab SKJ, maks. downtime 3,6 jam/bln) · 99,9% / bulan (Produksi, maks. downtime 43,8 mnt/bln).
- **Durabilitas Data:** 99,999999% (8 nines, Lab SKJ) · 99,9999999% (9 nines, Produksi) melalui `EC:4`, HighwayHash bitrot check, dan Object Lock.
- **Target Latensi API (p95, objek ≤ 10 MB):** < 150 ms (Lab SKJ) · < 100 ms (Produksi).
- **Kredit SLA (Produksi):** 10% (uptime < 99,9%), 25% (< 99,0%), 50% (< 95,0%).

## 4. Efisiensi Energi & PUE Lab SKJ (Tabel 5.1)

- **Beban IT (`P_IT`):** 1.150 W (1,15 kW) → beban panas 3.924 BTU/jam (`1 W = 3,412 BTU/jam`).
- **Baseline Lab SKJ (`P_Total`):** 1.950 W (IT 1.150 W + AC ~650 W + rugi UPS ~120 W + lampu/panel ~30 W) → **PUE = 1,70**.
- **Target Optimasi:** Konsolidasi 7 layanan pada 2 host Proxmox VE, PSU 80+ Platinum, penyesuaian setpoint AC ke 23–24 °C (sesuai ASHRAE TC 9.9 18–27 °C), blanking panel, dan `EC:4` (33% lebih hemat disk dibanding RAID-10) → menekan **PUE menuju ≤ 1,50**.
