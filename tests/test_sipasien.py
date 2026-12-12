import os, sys, tempfile, unittest
from datetime import date
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import app
from seed import seed

class TestPure(unittest.TestCase):
    def test_nik_valid(self): self.assertTrue(app.validate_nik("3201234567890001"))
    def test_nik_invalid(self):
        for x in ["123", "320123456789000a", "", None, 3201234567890001]:
            self.assertFalse(app.validate_nik(x))
    def test_age(self): self.assertEqual(app.calc_age("2000-06-15", date(2026, 6, 14)), 25)
    def test_age_birthday(self): self.assertEqual(app.calc_age("2000-06-15", date(2026, 6, 15)), 26)
    def test_age_future(self):
        with self.assertRaises(ValueError): app.calc_age("2999-01-01")
    def test_bmi(self): self.assertEqual(app.calc_bmi(70, 175), 22.9)
    def test_bmi_category(self):
        self.assertEqual(app.bmi_category(17), "Kurus"); self.assertEqual(app.bmi_category(22), "Normal")
        self.assertEqual(app.bmi_category(27), "Gemuk"); self.assertEqual(app.bmi_category(32), "Obesitas")
        self.assertEqual(app.bmi_category(None), "")
    def test_transitions(self):
        self.assertTrue(app.can_transition("MENUNGGU", "DIPERIKSA"))
        self.assertFalse(app.can_transition("SELESAI", "MENUNGGU"))
        self.assertFalse(app.can_transition("BATAL", "DIPERIKSA"))
    def test_password_hash(self):
        h = app.hash_password("rahasia123")
        self.assertTrue(app.verify_password("rahasia123", h))
        self.assertFalse(app.verify_password("salah", h))

class TestDB(unittest.TestCase):
    def setUp(self):
        fd, self.path = tempfile.mkstemp(suffix=".db"); os.close(fd); os.unlink(self.path)
        self.conn = app.init_db(self.path); seed(self.conn)
    def tearDown(self):
        self.conn.close(); os.unlink(self.path)
    def test_seed_idempotent(self):
        self.assertFalse(seed(self.conn))
        self.assertEqual(self.conn.execute("SELECT COUNT(*) n FROM patients").fetchone()["n"], 3)
    def test_create_patient_mrn_and_dup_nik(self):
        pid = app.create_patient(self.conn, {"nik": "3201234567890099", "name": "Tes Pasien",
            "birth_date": "2000-01-01", "gender": "L"})
        row = self.conn.execute("SELECT medical_record_no FROM patients WHERE id=?", (pid,)).fetchone()
        self.assertTrue(row["medical_record_no"].startswith("RM-"))
        with self.assertRaises(ValueError):
            app.create_patient(self.conn, {"nik": "3201234567890099", "name": "Duplikat",
                "birth_date": "2000-01-01", "gender": "P"})
    def test_create_patient_bad_nik(self):
        with self.assertRaises(ValueError):
            app.create_patient(self.conn, {"nik": "123", "name": "X", "birth_date": "2000-01-01", "gender": "L"})
    def test_queue_number_per_poli(self):
        # seed sudah ada antrean 1 di Poli Umum hari ini -> berikutnya 2
        vid = app.create_visit(self.conn, {"patient_id": 2, "doctor_id": 1, "complaint": "Pusing"})
        self.assertEqual(self.conn.execute("SELECT queue_no FROM visits WHERE id=?", (vid,)).fetchone()["queue_no"], 2)
    def test_duplicate_active_queue_rejected(self):
        with self.assertRaises(ValueError):
            app.create_visit(self.conn, {"patient_id": 1, "doctor_id": 1, "complaint": "Kontrol"})
    def test_empty_complaint_rejected(self):
        with self.assertRaises(ValueError):
            app.create_visit(self.conn, {"patient_id": 2, "doctor_id": 1, "complaint": "  "})
    def test_complete_visit_billing_and_stock(self):
        before = self.conn.execute("SELECT stock FROM medicines WHERE id=1").fetchone()["stock"]
        total = app.complete_visit(self.conn, 1, {"diagnosis": "Faringitis akut", "action_taken": "Edukasi",
            "systolic": 120, "diastolic": 80, "weight_kg": 55, "height_cm": 160,
            "prescriptions": [{"medicine_id": 1, "qty": 10, "dosage": "3x1"}]})
        self.assertEqual(total, 75000 + 10 * 1000)
        self.assertEqual(self.conn.execute("SELECT stock FROM medicines WHERE id=1").fetchone()["stock"], before - 10)
        v = self.conn.execute("SELECT status,payment_status FROM visits WHERE id=1").fetchone()
        self.assertEqual((v["status"], v["payment_status"]), ("SELESAI", "BELUM_BAYAR"))
    def test_complete_requires_diagnosis(self):
        with self.assertRaises(ValueError):
            app.complete_visit(self.conn, 1, {"diagnosis": "", "prescriptions": []})
    def test_complete_insufficient_stock_atomic(self):
        before = self.conn.execute("SELECT stock FROM medicines WHERE id=3").fetchone()["stock"]
        with self.assertRaises(ValueError):
            app.complete_visit(self.conn, 1, {"diagnosis": "Flu",
                "prescriptions": [{"medicine_id": 3, "qty": 9999}]})
        self.assertEqual(self.conn.execute("SELECT stock FROM medicines WHERE id=3").fetchone()["stock"], before)
        self.assertEqual(self.conn.execute("SELECT status FROM visits WHERE id=1").fetchone()["status"], "MENUNGGU")
    def test_complete_expired_medicine_rejected(self):
        self.conn.execute("UPDATE medicines SET expiry_date='2020-01-01' WHERE id=2"); self.conn.commit()
        with self.assertRaises(ValueError):
            app.complete_visit(self.conn, 1, {"diagnosis": "Flu", "prescriptions": [{"medicine_id": 2, "qty": 1}]})
    def test_bad_blood_pressure_rejected(self):
        with self.assertRaises(ValueError):
            app.complete_visit(self.conn, 1, {"diagnosis": "Flu", "systolic": 80, "diastolic": 120})
    def test_double_complete_rejected(self):
        app.complete_visit(self.conn, 1, {"diagnosis": "Flu"})
        with self.assertRaises(ValueError):
            app.complete_visit(self.conn, 1, {"diagnosis": "Flu lagi"})
    def test_pay_flow(self):
        with self.assertRaises(ValueError): app.pay_visit(self.conn, 1, "QRIS")  # belum selesai
        app.complete_visit(self.conn, 1, {"diagnosis": "Flu"})
        app.pay_visit(self.conn, 1, "QRIS")
        with self.assertRaises(ValueError): app.pay_visit(self.conn, 1, "TUNAI")  # sudah lunas
    def test_pay_bad_method(self):
        app.complete_visit(self.conn, 1, {"diagnosis": "Flu"})
        with self.assertRaises(ValueError): app.pay_visit(self.conn, 1, "KARTU_KREDIT")
    def test_status_flow_and_cancel(self):
        app.set_visit_status(self.conn, 1, "DIPERIKSA")
        app.set_visit_status(self.conn, 1, "BATAL")
        with self.assertRaises(ValueError): app.set_visit_status(self.conn, 1, "DIPERIKSA")
    def test_status_seleai_via_status_rejected(self):
        with self.assertRaises(ValueError): app.set_visit_status(self.conn, 1, "SELESAI")
    def test_dashboard_kpi(self):
        app.complete_visit(self.conn, 1, {"diagnosis": "Faringitis akut"})
        app.pay_visit(self.conn, 1, "TUNAI")
        d = app.dashboard(self.conn)
        self.assertEqual(d["kunjungan_hari_ini"], 2)
        self.assertEqual(d["selesai_hari_ini"], 1)
        self.assertEqual(d["pendapatan_lunas_hari_ini"], 75000)
        self.assertEqual(d["total_pasien"], 3)
        self.assertGreaterEqual(d["obat_stok_menipis"], 1)
    def test_audit_log_written(self):
        app.complete_visit(self.conn, 1, {"diagnosis": "Flu"}, user_id=1)
        n = self.conn.execute("SELECT COUNT(*) n FROM audit_log WHERE action='COMPLETE'").fetchone()["n"]
        self.assertEqual(n, 1)

if __name__ == "__main__":
    unittest.main()
