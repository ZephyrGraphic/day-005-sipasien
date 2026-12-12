# 06 — Audit SIPASIEN
## Hasil uji (apa adanya, 12 Des 2026)
- Unittest: 27 tes LULUS (6,3 dtk) — NIK, umur, BMI, transisi status, hash password, seed idempotent, antrean per poli, antrean dobel ditolak, tagihan+stok, stok kurang atomik, obat kedaluwarsa, tekanan darah invalid, pembayaran dobel, KPI, audit log.
- Uji asap HTTP (server benar-benar jalan, port 8005): /health 200; dashboard tanpa login 401; login salah 401; login dokter 200; dashboard/patients/doctors/medicines/visits 200; complete kunjungan 1 -> total Rp85.000; pay QRIS ok; ekspor CSV 200 dengan isi benar; viewer menulis 403; halaman utama 200.
## Keamanan
Password PBKDF2-HMAC-SHA256 200 ribu iterasi + salt acak; sesi cookie HttpOnly SameSite=Lax; RBAC di server (viewer 403, complete khusus dokter/admin); parameterized query di semua endpoint; output UI di-escape (esc()); tidak ada SELECT *; list berpaginasi.
## Sisa risiko jujur
1. Password demo wajib diganti; belum ada rate limit login & CSRF token (SameSite=Lax membantu, belum cukup untuk internet publik).
2. HTTP lokal tanpa TLS — jangan expose tanpa reverse proxy TLS.
3. Sesi in-memory: restart server = semua login ulang; belum cocok multi-instance.
4. Data pasien sensitif belum terenkripsi at-rest; backup database belum otomatis.
5. Render UI belum diverifikasi browser nyata; baru HTTP/API.
6. Belum ada modul BPJS klaim, rujukan, laboratorium, atau stok batch/FEFO per kedaluwarsa (baru satu tanggal kedaluwarsa per obat).
## Vonis
LULUS DENGAN CATATAN — fitur inti berfungsi dan teruji; catatan di atas wajib dibereskan sebelum dipakai produksi sungguhan.
