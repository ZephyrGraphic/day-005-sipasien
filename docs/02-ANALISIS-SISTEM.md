# 02 — Analisis Sistem SIPASIEN
## Proses usulan
Resepsionis mendaftarkan pasien -> memilih dokter/poli + keluhan -> sistem memberi nomor antrean -> dokter memeriksa (tanda vital, diagnosis, tindakan, resep) -> sistem menghitung tagihan & mengurangi stok -> kasir/resepsionis menerima pembayaran -> dashboard & CSV untuk laporan.
## Surface-area scan
- Sumber data: input manual petugas; seed contoh Bahasa Indonesia (3 pasien, 4 poli, 4 dokter, 5 obat, 2 kunjungan hari ini).
- Komponen bersama: autentikasi/RBAC, audit log, ekspor CSV — pola baku pipeline harian.
- Kesegaran data: dashboard dihitung langsung dari SQLite saat diminta (tanpa cache basi).
- Privasi: data pasien sensitif — akses wajib login, viewer read-only, audit log mencatat pelaku aksi; NIK tampil hanya untuk pengguna login. Catatan jujur: belum ada enkripsi kolom/enkripsi at-rest; jangan expose ke internet tanpa TLS & kontrol akses jaringan.
- Edge state: antrean kosong (pesan kosong di UI), pasien belum ada, stok obat habis/kedaluwarsa (resep ditolak utuh, tidak parsial), kunjungan batal tidak bisa dihidupkan lagi, pembayaran dobel ditolak, diagnosis kosong ditolak.
