# 04 — Analisis Data SIPASIEN
## KPI dashboard & definisi
- Kunjungan hari ini: COUNT visits visit_date=hari ini (semua status).
- Menunggu / Diperiksa / Selesai / Batal hari ini: COUNT per status pada tanggal hari ini.
- Total pasien: COUNT patients.
- Pendapatan lunas hari ini: SUM total_amount kunjungan hari ini payment_status=LUNAS.
- Piutang belum bayar: SUM total_amount status SELESAI dan BELUM_BAYAR (semua tanggal) — uang yang sudah jadi tagihan tapi belum masuk.
- Obat stok menipis: COUNT medicines aktif stock<=10 — sinyal pesan ulang.
- Kunjungan per poli hari ini & diagnosis teratas (10): untuk penjadwalan dokter dan pengadaan obat.
## Insight dari data contoh
Seed: 2 kunjungan menunggu (Poli Umum, Poli Anak), 1 obat stok menipis (Vitamin C, 8 tablet). Setelah 1 kunjungan diselesaikan+resep 10 Paracetamol dan dibayar QRIS pada uji asap: pendapatan lunas hari ini Rp85.000 (jasa Rp75.000 + obat Rp10.000), piutang Rp0.
