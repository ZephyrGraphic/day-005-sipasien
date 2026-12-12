# SIPASIEN — Sistem Informasi Rekam Kunjungan Klinik

Hari ke-5 Program 365 Aplikasi Enterprise. Aplikasi klinik pratama: pendaftaran pasien (no. rekam medis otomatis, NIK unik 16 digit), antrean per poli per hari, pemeriksaan dokter (tanda vital, diagnosis wajib, resep dengan pengurangan stok obat atomik + cek kedaluwarsa), tagihan otomatis (jasa dokter + obat), pembayaran (Tunai/QRIS/Transfer/BPJS), dashboard KPI, ekspor CSV, RBAC, dan audit log.

## Screenshot

**Halaman login**

![Halaman login](docs/screenshots/login.png)

**Dashboard klinik dan antrean kunjungan hari ini**

![Dashboard klinik dan antrean kunjungan hari ini](docs/screenshots/dashboard.png)

**Data pasien dan stok obat**

![Data pasien dan stok obat](docs/screenshots/pasien.png)

## Menjalankan
```bash
python3 app.py
# buka http://127.0.0.1:8005
```
Port dapat diganti lewat variabel `PORT`, lokasi database lewat `SIPASIEN_DB`.

## Akun demo (ganti sebelum produksi)
| Username | Password | Peran |
|---|---|---|
| admin | admin123 | admin |
| resepsionis | resepsi123 | resepsionis |
| dokter | dokter123 | dokter |
| viewer | viewer123 | viewer (hanya baca) |

## Uji
```bash
python3 -m unittest discover -s tests -v
```

## Stack
Python 3.12 standard library + SQLite + frontend vanilla dalam satu aplikasi. Tanpa dependensi eksternal. Dokumen pipeline lengkap ada di `docs/`.
