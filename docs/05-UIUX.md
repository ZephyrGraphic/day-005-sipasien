# 05 — UI/UX SIPASIEN
Mengikuti skill enterprise-ui: layar kerja padat, tenang, konsisten; bukan landing page.
- Persona: resepsionis (cepat daftar/antrean), dokter (selesaikan pemeriksaan), admin/viewer (pantau KPI).
- Hierarki: kartu KPI di atas, tabel antrean sebagai tugas utama, lalu formulir kunjungan, penyelesaian, pasien, stok obat.
- Satu palet: teal klinik #0f766e di atas latar abu terang; status & angka rupiah mudah dipindai.
- Keadaan: kosong ("Belum ada kunjungan..."), error manusiawi dari server (role=alert), fokus keyboard terlihat (:focus-visible), label aria pada kontrol tanpa label visual, responsif (tabel mengecil di layar sempit).
- Aksi berbahaya (Batal) dipisah sebagai tombol ghost; aksi utama (Ambil antrean, Selesaikan, Bayar) menonjol.
- Catatan jujur: render UI belum diverifikasi lewat browser nyata pada run ini; yang terverifikasi adalah HTTP + isi respons API.
