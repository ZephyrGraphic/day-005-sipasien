# 01 — SRS SIPASIEN
## Masalah
Klinik pratama mencatat pendaftaran, antrean poli, rekam kunjungan, resep, dan pembayaran di buku/kertas terpisah: antrean dobel, stok obat tidak sinkron dengan resep, tagihan dihitung manual, riwayat pasien sulit dicari.
## Aktor
Admin (semua), Resepsionis (daftar pasien & kunjungan, pembayaran), Dokter (pemeriksaan, diagnosis, resep), Viewer (hanya baca laporan).
## Kebutuhan fungsional
1. Login + RBAC; viewer tidak bisa menulis; hanya dokter/admin menyelesaikan pemeriksaan.
2. Pasien: NIK unik tepat 16 digit, no. rekam medis otomatis RM-XXXXXX, umur terhitung, alergi & golongan darah tercatat.
3. Kunjungan: nomor antrean otomatis per poli per hari; pasien tidak boleh punya dua antrean aktif di poli sama pada hari sama; keluhan wajib.
4. Alur status MENUNGGU -> DIPERIKSA -> SELESAI, atau BATAL; SELESAI hanya lewat penyelesaian pemeriksaan.
5. Penyelesaian: diagnosis wajib; tanda vital tervalidasi (diastolik < sistolik); resep mengurangi stok atomik, ditolak bila stok kurang/obat kedaluwarsa/dobel.
6. Tagihan = jasa konsultasi dokter (snapshot saat daftar) + total obat (harga snapshot per resep); pembayaran hanya untuk kunjungan SELESAI dan tidak bisa dobel.
7. Dashboard KPI, ekspor CSV kunjungan, audit log (admin).
## Non-fungsional
Satu perintah jalan, tanpa dependensi eksternal, parameterized query, password PBKDF2, sesi cookie HttpOnly.
