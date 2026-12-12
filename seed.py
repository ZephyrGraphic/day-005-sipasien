"""Seed data contoh Bahasa Indonesia untuk SIPASIEN (idempotent)."""
from datetime import date
from app import hash_password

USERS = [("admin", "admin123", "Admin Klinik Sehat Sentosa", "admin"),
         ("resepsionis", "resepsi123", "Sari Resepsionis", "resepsionis"),
         ("dokter", "dokter123", "dr. Andi Pratama", "dokter"),
         ("viewer", "viewer123", "Pengamat Laporan", "viewer")]
POLI = [("UMUM", "Poli Umum"), ("ANAK", "Poli Anak"), ("GIGI", "Poli Gigi"), ("KANDUNGAN", "Poli Kandungan")]
DOCTORS = [("UMUM", "dr. Andi Pratama", "Dokter Umum", "SIP-001/2026", 75000),
           ("ANAK", "dr. Maya Lestari, Sp.A", "Spesialis Anak", "SIP-002/2026", 125000),
           ("GIGI", "drg. Budi Hartono", "Dokter Gigi", "SIP-003/2026", 100000),
           ("KANDUNGAN", "dr. Rina Amelia, Sp.OG", "Spesialis Kandungan", "SIP-004/2026", 150000)]
PATIENTS = [("3201234567890001", "Dewi Anggraini", "1995-04-12", "P", "081234567801", "Jl. Merdeka No. 10, Sukabumi", "Penisilin", "O"),
            ("3201234567890002", "Joko Santoso", "1988-11-03", "L", "081234567802", "Jl. Cipelang No. 5, Sukabumi", "", "A"),
            ("3201234567890003", "Putri Nadia", "2018-07-21", "P", "081234567803", "Jl. Pelabuhan II No. 88", "", "B")]
MEDICINES = [("OBT-001", "Paracetamol 500 mg", "tablet", 200, 1000, "2027-12-31"),
             ("OBT-002", "Amoxicillin 500 mg", "kapsul", 120, 2500, "2027-06-30"),
             ("OBT-003", "Vitamin C 500 mg", "tablet", 8, 1500, "2027-03-31"),
             ("OBT-004", "Antasida Doen", "tablet", 90, 800, "2027-09-30"),
             ("OBT-005", "Sirup Batuk 100 ml", "botol", 40, 28000, "2027-01-31")]

def seed(conn):
    if conn.execute("SELECT COUNT(*) n FROM users").fetchone()["n"]:
        return False
    for u, pw, name, role in USERS:
        conn.execute("INSERT INTO users(username,password_hash,full_name,role) VALUES(?,?,?,?)",
                     (u, hash_password(pw), name, role))
    poli_ids = {}
    for code, name in POLI:
        poli_ids[code] = conn.execute("INSERT INTO poli(code,name) VALUES(?,?)", (code, name)).lastrowid
    doc_ids = []
    for code, name, spec, sip, fee in DOCTORS:
        doc_ids.append(conn.execute(
            "INSERT INTO doctors(poli_id,name,specialty,sip_no,consultation_fee) VALUES(?,?,?,?,?)",
            (poli_ids[code], name, spec, sip, fee)).lastrowid)
    pat_ids = []
    for i, (nik, name, birth, g, phone, addr, allergy, blood) in enumerate(PATIENTS, 1):
        pat_ids.append(conn.execute(
            "INSERT INTO patients(medical_record_no,nik,name,birth_date,gender,phone,address,allergy,blood_type)"
            " VALUES(?,?,?,?,?,?,?,?,?)", (f"RM-{i:06d}", nik, name, birth, g, phone, addr, allergy, blood)).lastrowid)
    for code, name, unit, stock, price, exp in MEDICINES:
        conn.execute("INSERT INTO medicines(code,name,unit,stock,price,expiry_date) VALUES(?,?,?,?,?,?)",
                     (code, name, unit, stock, price, exp))
    today = date.today().isoformat()
    conn.execute("INSERT INTO visits(patient_id,doctor_id,poli_id,visit_date,queue_no,complaint,consultation_fee)"
                 " VALUES(?,?,?,?,?,?,?)", (pat_ids[0], doc_ids[0], poli_ids["UMUM"], today, 1, "Demam dan nyeri tenggorokan 2 hari", 75000))
    conn.execute("INSERT INTO visits(patient_id,doctor_id,poli_id,visit_date,queue_no,complaint,consultation_fee)"
                 " VALUES(?,?,?,?,?,?,?)", (pat_ids[2], doc_ids[1], poli_ids["ANAK"], today, 1, "Batuk pilek sejak kemarin", 125000))
    conn.commit(); return True
