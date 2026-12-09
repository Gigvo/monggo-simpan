# SOP Penanganan Insiden Keamanan (NIST SP 800-61) & Kepatuhan UU PDP (BAB V)

## 1. Alur Penanganan Insiden NIST SP 800-61 (Gambar 5.1 Bagian A)

```mermaid
flowchart LR
  D["1. Deteksi & Triase (<= 15 mnt)"] --> C["2. Isolasi / Containment"]
  C --> E["3. Eradikasi & Rotasi Kunci Vault"]
  E --> R["4. Pemulihan & Monitoring 48 Jam"]
  R --> P["5. RCA & Notifikasi UU PDP (<= 3x24 Jam)"]
```

Operator dapat mengeksekusi aksi isolasi cepat menggunakan [incident-response.sh](../scripts/ops/incident-response.sh) atau melalui portal `/ops`:

```zsh
./scripts/ops/incident-response.sh disable-key SKJ_EXAMPLE_KEY
./scripts/ops/incident-response.sh block-ip 203.0.113.45
./scripts/ops/incident-response.sh freeze-bucket backup-umkm-01
./scripts/ops/incident-response.sh export-evidence ./incident-evidence
```

## 2. Playbook Skenario Insiden Utama (Tabel 5.3)

| Skenario Insiden | Indikator Deteksi | Tindakan Isolasi & Pemulihan Cepat |
|---|---|---|
| Kebocoran Access/Secret Key | Akses S3 dari IP/waktu anomali; lonjakan `LIST`/`GET` di Loki | Cabut key (`disable-key`), terbitkan key baru, audit objek diakses, beri tahu pemilik akun. |
| Serangan DDoS / Brute Force | Lonjakan HTTP `429`/`503` di Nginx; saturasi bandwidth | Perketat `limit_req`, aktifkan blokir IP `nftables`/`fail2ban`, koordinasi upstream. |
| Ransomware di Klien Backup | Upaya `DELETE`/overwrite ditolak WORM (`HTTP 403`) | Isolasi key klien, manfaatkan snapshot WORM bersih, lakukan restore Restic ke node bersih. |
| Konten Ilegal / Pelanggaran UU PDP | Laporan kanal abuse report (`/compliance/abuse-reports`) | Bekukan akses publik & bucket (`freeze-bucket`), simpan bukti log, proses takedown. |

## 3. Kepatuhan UU No. 27 Tahun 2022 (UU PDP)

1. **Residensi Data 100% di Indonesia:** Seluruh volume storage dan database berada di fasilitas Lab SKJ UGM / datacenter Indonesia.
2. **Least-Privilege IAM & Enkripsi Berlapis:** TLS 1.3 (in-transit), SSE-S3 dengan Vault KMS (at-rest), dan Restic AES-256 (client-side).
3. **Immutable Audit Trail:** Setiap perubahan akses, pembuatan/penghapusan bucket, dan pencabutan key dicatat di tabel `audit_logs` PostgreSQL serta dikirim ke Loki.
4. **Cryptographic Erasure (Pasal 43):** Penghapusan permanen data pengguna didukung melalui endpoint `POST /api/v1/compliance/uu-pdp/erasure`.
5. **Notifikasi Kegagalan Pelindungan Data (Pasal 46):** SOP menetapkan batas maksimal **3 × 24 jam (72 jam)** untuk penyampaian notifikasi tertulis kepada subjek data dan otoritas.
