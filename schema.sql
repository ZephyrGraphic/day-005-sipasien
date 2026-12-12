PRAGMA foreign_keys=ON;
CREATE TABLE IF NOT EXISTS users(
 id INTEGER PRIMARY KEY, username TEXT NOT NULL UNIQUE, password_hash TEXT NOT NULL,
 full_name TEXT NOT NULL, role TEXT NOT NULL CHECK(role IN ('admin','resepsionis','dokter','viewer')),
 is_active INTEGER NOT NULL DEFAULT 1 CHECK(is_active IN (0,1)), created_at TEXT NOT NULL DEFAULT (datetime('now')));
CREATE TABLE IF NOT EXISTS poli(
 id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, name TEXT NOT NULL, is_active INTEGER NOT NULL DEFAULT 1);
CREATE TABLE IF NOT EXISTS doctors(
 id INTEGER PRIMARY KEY, poli_id INTEGER NOT NULL REFERENCES poli(id), name TEXT NOT NULL,
 specialty TEXT NOT NULL, sip_no TEXT NOT NULL UNIQUE, consultation_fee INTEGER NOT NULL CHECK(consultation_fee>=0),
 is_active INTEGER NOT NULL DEFAULT 1);
CREATE TABLE IF NOT EXISTS patients(
 id INTEGER PRIMARY KEY, medical_record_no TEXT NOT NULL UNIQUE, nik TEXT NOT NULL UNIQUE CHECK(length(nik)=16),
 name TEXT NOT NULL, birth_date TEXT NOT NULL, gender TEXT NOT NULL CHECK(gender IN ('L','P')),
 phone TEXT NOT NULL DEFAULT '', address TEXT NOT NULL DEFAULT '', allergy TEXT NOT NULL DEFAULT '',
 blood_type TEXT NOT NULL DEFAULT '' CHECK(blood_type IN ('','A','B','AB','O')),
 created_at TEXT NOT NULL DEFAULT (datetime('now')));
CREATE TABLE IF NOT EXISTS medicines(
 id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, name TEXT NOT NULL, unit TEXT NOT NULL DEFAULT 'tablet',
 stock INTEGER NOT NULL DEFAULT 0 CHECK(stock>=0), price INTEGER NOT NULL CHECK(price>=0),
 expiry_date TEXT NOT NULL DEFAULT '', is_active INTEGER NOT NULL DEFAULT 1);
CREATE TABLE IF NOT EXISTS visits(
 id INTEGER PRIMARY KEY, patient_id INTEGER NOT NULL REFERENCES patients(id),
 doctor_id INTEGER NOT NULL REFERENCES doctors(id), poli_id INTEGER NOT NULL REFERENCES poli(id),
 visit_date TEXT NOT NULL, queue_no INTEGER NOT NULL CHECK(queue_no>0),
 complaint TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'MENUNGGU'
   CHECK(status IN ('MENUNGGU','DIPERIKSA','SELESAI','BATAL')),
 systolic INTEGER CHECK(systolic IS NULL OR systolic BETWEEN 40 AND 300),
 diastolic INTEGER CHECK(diastolic IS NULL OR diastolic BETWEEN 20 AND 200),
 weight_kg REAL CHECK(weight_kg IS NULL OR weight_kg>0), height_cm REAL CHECK(height_cm IS NULL OR height_cm>0),
 temperature_c REAL CHECK(temperature_c IS NULL OR temperature_c BETWEEN 30 AND 45),
 diagnosis TEXT NOT NULL DEFAULT '', action_taken TEXT NOT NULL DEFAULT '',
 consultation_fee INTEGER NOT NULL DEFAULT 0 CHECK(consultation_fee>=0),
 medicine_total INTEGER NOT NULL DEFAULT 0 CHECK(medicine_total>=0),
 total_amount INTEGER NOT NULL DEFAULT 0 CHECK(total_amount>=0),
 payment_status TEXT NOT NULL DEFAULT 'BELUM_BAYAR' CHECK(payment_status IN ('BELUM_BAYAR','LUNAS')),
 payment_method TEXT NOT NULL DEFAULT '' CHECK(payment_method IN ('','TUNAI','QRIS','TRANSFER','BPJS')),
 created_by INTEGER REFERENCES users(id), created_at TEXT NOT NULL DEFAULT (datetime('now')),
 completed_at TEXT, UNIQUE(poli_id, visit_date, queue_no));
CREATE TABLE IF NOT EXISTS prescriptions(
 id INTEGER PRIMARY KEY, visit_id INTEGER NOT NULL REFERENCES visits(id),
 medicine_id INTEGER NOT NULL REFERENCES medicines(id), qty INTEGER NOT NULL CHECK(qty>0),
 dosage TEXT NOT NULL DEFAULT '', unit_price INTEGER NOT NULL CHECK(unit_price>=0),
 subtotal INTEGER NOT NULL CHECK(subtotal>=0), UNIQUE(visit_id, medicine_id));
CREATE TABLE IF NOT EXISTS audit_log(
 id INTEGER PRIMARY KEY, user_id INTEGER REFERENCES users(id), action TEXT NOT NULL,
 entity TEXT NOT NULL, entity_id INTEGER, detail TEXT NOT NULL DEFAULT '',
 created_at TEXT NOT NULL DEFAULT (datetime('now')));
CREATE INDEX IF NOT EXISTS idx_visits_date_status ON visits(visit_date,status);
CREATE INDEX IF NOT EXISTS idx_visits_patient ON visits(patient_id,visit_date DESC);
CREATE INDEX IF NOT EXISTS idx_visits_doctor_date ON visits(doctor_id,visit_date);
CREATE INDEX IF NOT EXISTS idx_patients_name ON patients(name);
CREATE INDEX IF NOT EXISTS idx_prescriptions_visit ON prescriptions(visit_id);
CREATE INDEX IF NOT EXISTS idx_audit_created ON audit_log(created_at DESC);
