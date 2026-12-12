# 03 — Arsitektur Database SIPASIEN
Mengikuti skill database-architecture: pola query dulu, baru skema.
## Pola query utama
1. Antrean hari ini per status -> index visits(visit_date,status).
2. Riwayat kunjungan pasien -> index visits(patient_id,visit_date DESC).
3. Beban dokter per hari -> index visits(doctor_id,visit_date).
4. Cari pasien nama/RM/NIK -> index patients(name) + UNIQUE nik & medical_record_no.
5. Resep per kunjungan -> index prescriptions(visit_id).
## Skema (3NF)
users, poli, doctors(poli_id FK), patients, medicines, visits(patient/doctor/poli FK, UNIQUE poli+tanggal+antrean), prescriptions(visit+medicine FK, UNIQUE pasangan, harga snapshot), audit_log. CHECK untuk status, peran, stok>=0, rentang tanda vital, panjang NIK=16. Foreign key aktif.
## Aturan
Parameterized query selalu, tanpa SELECT *, list berpaginasi (LIMIT/OFFSET, maks 200), snapshot harga jasa & obat agar perubahan tarif tidak mengubah tagihan lama, mutasi resep+stok dalam satu transaksi (rollback bila gagal).
