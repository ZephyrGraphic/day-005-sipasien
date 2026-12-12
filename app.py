#!/usr/bin/env python3
"""SIPASIEN — Sistem Informasi Rekam Kunjungan Klinik. Python 3.12 stdlib + SQLite."""
import csv, hashlib, hmac, io, json, os, re, secrets, sqlite3
from datetime import date, datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse, parse_qs

BASE = Path(__file__).resolve().parent
DB_PATH = Path(os.environ.get("SIPASIEN_DB", BASE / "sipasien.db"))
SESSIONS = {}
ROLES_WRITE = {"admin", "resepsionis", "dokter"}
TRANSITIONS = {"MENUNGGU": {"DIPERIKSA", "BATAL"}, "DIPERIKSA": {"SELESAI", "BATAL"},
               "SELESAI": set(), "BATAL": set()}

def hash_password(pw, salt=None):
    salt = salt or secrets.token_hex(16)
    dk = hashlib.pbkdf2_hmac("sha256", pw.encode(), bytes.fromhex(salt), 200_000)
    return f"{salt}${dk.hex()}"

def verify_password(pw, stored):
    try:
        salt, _ = stored.split("$", 1)
        return hmac.compare_digest(hash_password(pw, salt), stored)
    except Exception:
        return False

def validate_nik(nik):
    return isinstance(nik, str) and re.fullmatch(r"\d{16}", nik) is not None

def calc_age(birth, today=None):
    b = date.fromisoformat(birth); t = today or date.today()
    if b > t: raise ValueError("Tanggal lahir tidak boleh di masa depan")
    return t.year - b.year - ((t.month, t.day) < (b.month, b.day))

def calc_bmi(weight_kg, height_cm):
    if not weight_kg or not height_cm: return None
    if weight_kg <= 0 or height_cm <= 0: raise ValueError("Berat/tinggi harus positif")
    return round(weight_kg / ((height_cm / 100) ** 2), 1)

def bmi_category(bmi):
    if bmi is None: return ""
    return "Kurus" if bmi < 18.5 else "Normal" if bmi < 25 else "Gemuk" if bmi < 30 else "Obesitas"

def can_transition(old, new):
    return new in TRANSITIONS.get(old, set())

def connect(db_path=None):
    conn = sqlite3.connect(db_path or DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys=ON")
    return conn

def init_db(db_path=None):
    conn = connect(db_path)
    conn.executescript((BASE / "schema.sql").read_text(encoding="utf-8"))
    conn.commit(); return conn

def audit(conn, user_id, action, entity, entity_id=None, detail=""):
    conn.execute("INSERT INTO audit_log(user_id,action,entity,entity_id,detail) VALUES(?,?,?,?,?)",
                 (user_id, action, entity, entity_id, detail))

def next_queue(conn, poli_id, visit_date):
    row = conn.execute("SELECT COALESCE(MAX(queue_no),0)+1 AS n FROM visits WHERE poli_id=? AND visit_date=?",
                       (poli_id, visit_date)).fetchone()
    return row["n"]

def create_patient(conn, data, user_id=None):
    nik = str(data.get("nik", "")).strip()
    if not validate_nik(nik): raise ValueError("NIK harus tepat 16 digit angka")
    name = str(data.get("name", "")).strip()
    if not name: raise ValueError("Nama pasien wajib diisi")
    birth = str(data.get("birth_date", "")).strip()
    calc_age(birth)  # validasi format & masa depan
    gender = data.get("gender")
    if gender not in ("L", "P"): raise ValueError("Jenis kelamin harus L atau P")
    if conn.execute("SELECT id FROM patients WHERE nik=?", (nik,)).fetchone():
        raise ValueError("NIK sudah terdaftar")
    seq = conn.execute("SELECT COALESCE(MAX(id),0)+1 AS n FROM patients").fetchone()["n"]
    mrn = f"RM-{seq:06d}"
    cur = conn.execute(
        "INSERT INTO patients(medical_record_no,nik,name,birth_date,gender,phone,address,allergy,blood_type)"
        " VALUES(?,?,?,?,?,?,?,?,?)",
        (mrn, nik, name, birth, gender, str(data.get("phone","")), str(data.get("address","")),
         str(data.get("allergy","")), str(data.get("blood_type",""))))
    audit(conn, user_id, "CREATE", "patients", cur.lastrowid, mrn)
    conn.commit(); return cur.lastrowid

def create_visit(conn, data, user_id=None):
    patient_id, doctor_id = int(data["patient_id"]), int(data["doctor_id"])
    complaint = str(data.get("complaint", "")).strip()
    if not complaint: raise ValueError("Keluhan wajib diisi")
    visit_date = str(data.get("visit_date") or date.today().isoformat())
    date.fromisoformat(visit_date)
    doc = conn.execute("SELECT id,poli_id,consultation_fee,is_active FROM doctors WHERE id=?", (doctor_id,)).fetchone()
    if not doc or not doc["is_active"]: raise ValueError("Dokter tidak ditemukan/tidak aktif")
    if not conn.execute("SELECT id FROM patients WHERE id=?", (patient_id,)).fetchone():
        raise ValueError("Pasien tidak ditemukan")
    # cegah antrean ganda aktif pasien sama di poli sama hari sama
    dup = conn.execute("SELECT id FROM visits WHERE patient_id=? AND poli_id=? AND visit_date=? AND status IN ('MENUNGGU','DIPERIKSA')",
                       (patient_id, doc["poli_id"], visit_date)).fetchone()
    if dup: raise ValueError("Pasien sudah punya antrean aktif di poli ini hari ini")
    q = next_queue(conn, doc["poli_id"], visit_date)
    cur = conn.execute(
        "INSERT INTO visits(patient_id,doctor_id,poli_id,visit_date,queue_no,complaint,consultation_fee,created_by)"
        " VALUES(?,?,?,?,?,?,?,?)",
        (patient_id, doctor_id, doc["poli_id"], visit_date, q, complaint, doc["consultation_fee"], user_id))
    audit(conn, user_id, "CREATE", "visits", cur.lastrowid, f"antrean {q}")
    conn.commit(); return cur.lastrowid

def set_visit_status(conn, visit_id, new_status, user_id=None):
    v = conn.execute("SELECT id,status FROM visits WHERE id=?", (visit_id,)).fetchone()
    if not v: raise ValueError("Kunjungan tidak ditemukan")
    if new_status == "SELESAI": raise ValueError("Selesaikan lewat endpoint complete (diagnosis wajib)")
    if not can_transition(v["status"], new_status):
        raise ValueError(f"Transisi {v['status']} -> {new_status} tidak diizinkan")
    conn.execute("UPDATE visits SET status=? WHERE id=?", (new_status, visit_id))
    audit(conn, user_id, "STATUS", "visits", visit_id, f"{v['status']}->{new_status}")
    conn.commit()

def complete_visit(conn, visit_id, data, user_id=None):
    v = conn.execute("SELECT id,status,consultation_fee FROM visits WHERE id=?", (visit_id,)).fetchone()
    if not v: raise ValueError("Kunjungan tidak ditemukan")
    if v["status"] not in ("MENUNGGU", "DIPERIKSA"):
        raise ValueError(f"Kunjungan berstatus {v['status']} tidak bisa diselesaikan")
    diagnosis = str(data.get("diagnosis", "")).strip()
    if not diagnosis: raise ValueError("Diagnosis wajib diisi untuk menyelesaikan kunjungan")
    items = data.get("prescriptions") or []
    # validasi semua stok dulu sebelum mutasi apa pun (atomik)
    prepared, seen = [], set()
    for it in items:
        mid, qty = int(it["medicine_id"]), int(it["qty"])
        if qty <= 0: raise ValueError("Qty obat harus positif")
        if mid in seen: raise ValueError("Obat yang sama tidak boleh dobel dalam satu resep")
        seen.add(mid)
        med = conn.execute("SELECT id,name,stock,price,expiry_date FROM medicines WHERE id=? AND is_active=1", (mid,)).fetchone()
        if not med: raise ValueError("Obat tidak ditemukan/tidak aktif")
        if med["expiry_date"] and med["expiry_date"] < date.today().isoformat():
            raise ValueError(f"Obat {med['name']} sudah kedaluwarsa")
        if med["stock"] < qty: raise ValueError(f"Stok {med['name']} tidak cukup (sisa {med['stock']})")
        prepared.append((med, qty, str(it.get("dosage", ""))))
    def num(key):
        val = data.get(key); return None if val in (None, "") else float(val)
    sys_, dia = num("systolic"), num("diastolic")
    if sys_ and dia and dia >= sys_: raise ValueError("Diastolik harus lebih kecil dari sistolik")
    medicine_total = sum(m["price"] * q for m, q, _ in prepared)
    total = v["consultation_fee"] + medicine_total
    try:
        for med, qty, dosage in prepared:
            conn.execute("UPDATE medicines SET stock=stock-? WHERE id=? AND stock>=?", (qty, med["id"], qty))
            conn.execute("INSERT INTO prescriptions(visit_id,medicine_id,qty,dosage,unit_price,subtotal) VALUES(?,?,?,?,?,?)",
                         (visit_id, med["id"], qty, dosage, med["price"], med["price"] * qty))
        conn.execute(
            "UPDATE visits SET status='SELESAI',diagnosis=?,action_taken=?,systolic=?,diastolic=?,weight_kg=?,"
            "height_cm=?,temperature_c=?,medicine_total=?,total_amount=?,completed_at=datetime('now') WHERE id=?",
            (diagnosis, str(data.get("action_taken","")), sys_, dia, num("weight_kg"), num("height_cm"),
             num("temperature_c"), medicine_total, total, visit_id))
        audit(conn, user_id, "COMPLETE", "visits", visit_id, f"total {total}")
        conn.commit()
    except Exception:
        conn.rollback(); raise
    return total

def pay_visit(conn, visit_id, method, user_id=None):
    if method not in ("TUNAI", "QRIS", "TRANSFER", "BPJS"): raise ValueError("Metode bayar tidak valid")
    v = conn.execute("SELECT id,status,payment_status,total_amount FROM visits WHERE id=?", (visit_id,)).fetchone()
    if not v: raise ValueError("Kunjungan tidak ditemukan")
    if v["status"] != "SELESAI": raise ValueError("Hanya kunjungan SELESAI yang bisa dibayar")
    if v["payment_status"] == "LUNAS": raise ValueError("Kunjungan sudah lunas")
    conn.execute("UPDATE visits SET payment_status='LUNAS',payment_method=? WHERE id=?", (method, visit_id))
    audit(conn, user_id, "PAY", "visits", visit_id, method); conn.commit()

def dashboard(conn, today=None):
    t = today or date.today().isoformat()
    q = lambda sql, p=(t,): conn.execute(sql, p).fetchone()["n"]
    return {
        "tanggal": t,
        "kunjungan_hari_ini": q("SELECT COUNT(*) n FROM visits WHERE visit_date=?"),
        "menunggu": q("SELECT COUNT(*) n FROM visits WHERE visit_date=? AND status='MENUNGGU'"),
        "diperiksa": q("SELECT COUNT(*) n FROM visits WHERE visit_date=? AND status='DIPERIKSA'"),
        "selesai_hari_ini": q("SELECT COUNT(*) n FROM visits WHERE visit_date=? AND status='SELESAI'"),
        "batal_hari_ini": q("SELECT COUNT(*) n FROM visits WHERE visit_date=? AND status='BATAL'"),
        "total_pasien": conn.execute("SELECT COUNT(*) n FROM patients").fetchone()["n"],
        "pendapatan_lunas_hari_ini": q("SELECT COALESCE(SUM(total_amount),0) n FROM visits WHERE visit_date=? AND payment_status='LUNAS'"),
        "piutang_belum_bayar": conn.execute("SELECT COALESCE(SUM(total_amount),0) n FROM visits WHERE status='SELESAI' AND payment_status='BELUM_BAYAR'").fetchone()["n"],
        "obat_stok_menipis": conn.execute("SELECT COUNT(*) n FROM medicines WHERE is_active=1 AND stock<=10").fetchone()["n"],
        "per_poli": [dict(r) for r in conn.execute(
            "SELECT p.name AS poli, COUNT(v.id) AS kunjungan FROM poli p LEFT JOIN visits v ON v.poli_id=p.id AND v.visit_date=?"
            " GROUP BY p.id ORDER BY kunjungan DESC, p.name LIMIT 20", (t,))],
        "diagnosis_teratas": [dict(r) for r in conn.execute(
            "SELECT diagnosis, COUNT(*) AS jumlah FROM visits WHERE status='SELESAI' AND diagnosis<>''"
            " GROUP BY diagnosis ORDER BY jumlah DESC LIMIT 10")],
    }

HTML = r"""<!doctype html><html lang="id"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>SIPASIEN — Rekam Kunjungan Klinik</title>
<style>
:root{--bg:#f4f6f8;--card:#fff;--ink:#17202a;--mut:#5b6b7a;--acc:#0f766e;--line:#d9e1e8;--bad:#b42318}
*{box-sizing:border-box}body{margin:0;font-family:system-ui,Segoe UI,Arial,sans-serif;background:var(--bg);color:var(--ink)}
header{background:#0b3b39;color:#fff;padding:14px 20px;display:flex;justify-content:space-between;align-items:center}
main{max-width:1180px;margin:20px auto;padding:0 16px 40px}.card{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:16px;margin:14px 0}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:12px}.kpi b{font-size:26px;display:block}.kpi span{color:var(--mut);font-size:13px}
table{width:100%;border-collapse:collapse;font-size:14px}th,td{border-bottom:1px solid var(--line);padding:8px;text-align:left}th{color:var(--mut)}
input,select,textarea{padding:9px;border:1px solid var(--line);border-radius:7px;margin:4px 4px 4px 0;font:inherit}
button{background:var(--acc);color:#fff;border:0;border-radius:7px;padding:9px 14px;cursor:pointer;font:inherit}
button.ghost{background:#e6eef2;color:var(--ink)}.err{color:var(--bad)}.mut{color:var(--mut)}.row{display:flex;flex-wrap:wrap;gap:6px;align-items:center}
:focus-visible{outline:3px solid #99d5cf;outline-offset:2px}@media(max-width:640px){table{font-size:12px}}
</style></head><body>
<header><strong>SIPASIEN — Klinik Sehat Sentosa</strong><span id="who"></span></header>
<main>
<section class="card" id="loginBox"><h2>Masuk</h2>
<p class="mut">Demo: admin/admin123 · resepsionis/resepsi123 · dokter/dokter123 · viewer/viewer123</p>
<div class="row"><input id="u" placeholder="Username" autocomplete="username"><input id="p" type="password" placeholder="Password" autocomplete="current-password">
<button onclick="login()">Masuk</button></div><p class="err" id="loginErr" role="alert"></p></section>
<div id="app" hidden>
<section class="grid" id="kpis" aria-live="polite"></section>
<section class="card"><h2>Antrean & Kunjungan Hari Ini</h2><div class="row"><button class="ghost" onclick="loadAll()">Muat ulang</button>
<a href="/api/export/visits.csv"><button class="ghost" type="button">Ekspor CSV kunjungan</button></a></div>
<table><thead><tr><th>Antrean</th><th>Pasien</th><th>Poli / Dokter</th><th>Keluhan</th><th>Status</th><th>Total</th><th>Bayar</th><th>Aksi</th></tr></thead>
<tbody id="visits"></tbody></table><p class="mut" id="visitEmpty"></p></section>
<section class="card"><h2>Daftar Kunjungan Baru</h2><div class="row">
<select id="vPatient" aria-label="Pasien"></select><select id="vDoctor" aria-label="Dokter"></select>
<input id="vComplaint" placeholder="Keluhan utama" size="34"><button onclick="addVisit()">Ambil antrean</button></div></section>
<section class="card"><h2>Selesaikan Pemeriksaan</h2><div class="row">
<input id="cVisit" type="number" placeholder="ID kunjungan" style="width:130px">
<input id="cDiag" placeholder="Diagnosis (wajib)" size="28"><input id="cAction" placeholder="Tindakan" size="22">
<input id="cSys" type="number" placeholder="Sistolik" style="width:100px"><input id="cDia" type="number" placeholder="Diastolik" style="width:100px">
<input id="cW" type="number" step="0.1" placeholder="Berat kg" style="width:100px"><input id="cH" type="number" step="0.1" placeholder="Tinggi cm" style="width:100px">
<select id="cMed" aria-label="Obat"></select><input id="cQty" type="number" value="1" min="1" style="width:70px" aria-label="Qty obat">
<button onclick="completeVisit()">Selesaikan + resep</button></div><p class="mut">Stok obat otomatis berkurang; resep ditolak bila stok kurang/kedaluwarsa.</p></section>
<section class="card"><h2>Pasien</h2><div class="row"><input id="q" placeholder="Cari nama / no. RM / NIK" oninput="loadPatients()">
</div><table><thead><tr><th>No. RM</th><th>Nama</th><th>Umur</th><th>JK</th><th>Telepon</th><th>Alergi</th></tr></thead><tbody id="patients"></tbody></table>
<h3>Pasien baru</h3><div class="row"><input id="npNik" placeholder="NIK 16 digit" maxlength="16"><input id="npName" placeholder="Nama lengkap">
<input id="npBirth" type="date" aria-label="Tanggal lahir"><select id="npGender"><option value="P">Perempuan</option><option value="L">Laki-laki</option></select>
<input id="npPhone" placeholder="Telepon"><input id="npAllergy" placeholder="Alergi"><button onclick="addPatient()">Simpan pasien</button></div></section>
<section class="card"><h2>Stok Obat</h2><table><thead><tr><th>Kode</th><th>Obat</th><th>Stok</th><th>Harga</th><th>Kedaluwarsa</th></tr></thead><tbody id="meds"></tbody></table></section>
<p class="err" id="err" role="alert"></p>
</div></main>
<script>
const $=id=>document.getElementById(id), rp=n=>'Rp'+Number(n||0).toLocaleString('id-ID');
const esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
async function api(path,opt={}){const r=await fetch(path,{headers:{'Content-Type':'application/json'},...opt});
 const d=await r.json().catch(()=>({})); if(!r.ok) throw new Error(d.error||('HTTP '+r.status)); return d;}
async function login(){try{const me=await api('/api/login',{method:'POST',body:JSON.stringify({username:$('u').value,password:$('p').value})});
 $('who').textContent=me.full_name+' ('+me.role+')';$('loginBox').hidden=true;$('app').hidden=false;loadAll();}
 catch(e){$('loginErr').textContent=e.message}}
async function loadAll(){try{$('err').textContent='';const d=await api('/api/dashboard');
 const k=[['Kunjungan hari ini',d.kunjungan_hari_ini],['Menunggu',d.menunggu],['Sedang diperiksa',d.diperiksa],
 ['Selesai hari ini',d.selesai_hari_ini],['Total pasien',d.total_pasien],['Pendapatan lunas hari ini',rp(d.pendapatan_lunas_hari_ini)],
 ['Piutang belum bayar',rp(d.piutang_belum_bayar)],['Obat stok menipis (≤10)',d.obat_stok_menipis]];
 $('kpis').innerHTML=k.map(x=>`<div class="card kpi"><b>${esc(x[1])}</b><span>${esc(x[0])}</span></div>`).join('');
 const [vis,docs,meds]=await Promise.all([api('/api/visits?limit=50'),api('/api/doctors'),api('/api/medicines')]);
 $('visits').innerHTML=vis.items.map(v=>`<tr><td>${esc(v.poli)}-${v.queue_no}<br><span class="mut">#${v.id}</span></td><td>${esc(v.patient_name)}<br><span class="mut">${esc(v.medical_record_no)}</span></td>
 <td>${esc(v.poli)}<br><span class="mut">${esc(v.doctor_name)}</span></td><td>${esc(v.complaint)}${v.diagnosis?'<br><span class="mut">Dx: '+esc(v.diagnosis)+'</span>':''}</td>
 <td>${esc(v.status)}</td><td>${rp(v.total_amount)}</td><td>${esc(v.payment_status)}</td>
 <td>${v.status==='MENUNGGU'?`<button class="ghost" onclick="setStatus(${v.id},'DIPERIKSA')">Periksa</button>`:''}
 ${v.status==='SELESAI'&&v.payment_status!=='LUNAS'?`<button onclick="pay(${v.id})">Bayar QRIS</button>`:''}
 ${['MENUNGGU','DIPERIKSA'].includes(v.status)?`<button class="ghost" onclick="setStatus(${v.id},'BATAL')">Batal</button>`:''}</td></tr>`).join('');
 $('visitEmpty').textContent=vis.items.length?'':'Belum ada kunjungan. Daftarkan kunjungan baru di bawah.';
 $('vDoctor').innerHTML=docs.items.map(d=>`<option value="${d.id}">${esc(d.name)} — ${esc(d.poli)} (${rp(d.consultation_fee)})</option>`).join('');
 $('cMed').innerHTML='<option value="">Tanpa obat</option>'+meds.items.map(m=>`<option value="${m.id}">${esc(m.name)} (stok ${m.stock})</option>`).join('');
 $('meds').innerHTML=meds.items.map(m=>`<tr><td>${esc(m.code)}</td><td>${esc(m.name)}</td><td>${m.stock} ${esc(m.unit)}</td><td>${rp(m.price)}</td><td>${esc(m.expiry_date)}</td></tr>`).join('');
 await loadPatients();}catch(e){$('err').textContent=e.message}}
async function loadPatients(){const d=await api('/api/patients?limit=50&q='+encodeURIComponent($('q').value));
 $('patients').innerHTML=d.items.map(p=>`<tr><td>${esc(p.medical_record_no)}</td><td>${esc(p.name)}</td><td>${p.age} th</td><td>${p.gender}</td><td>${esc(p.phone)}</td><td>${esc(p.allergy||'-')}</td></tr>`).join('');
 $('vPatient').innerHTML=d.items.map(p=>`<option value="${p.id}">${esc(p.name)} (${esc(p.medical_record_no)})</option>`).join('');}
async function act(fn){try{await fn();await loadAll()}catch(e){$('err').textContent=e.message}}
const addVisit=()=>act(()=>api('/api/visits',{method:'POST',body:JSON.stringify({patient_id:+$('vPatient').value,doctor_id:+$('vDoctor').value,complaint:$('vComplaint').value})}));
const addPatient=()=>act(()=>api('/api/patients',{method:'POST',body:JSON.stringify({nik:$('npNik').value,name:$('npName').value,birth_date:$('npBirth').value,gender:$('npGender').value,phone:$('npPhone').value,allergy:$('npAllergy').value})}));
const setStatus=(id,s)=>act(()=>api(`/api/visits/${id}/status`,{method:'POST',body:JSON.stringify({status:s})}));
const pay=id=>act(()=>api(`/api/visits/${id}/pay`,{method:'POST',body:JSON.stringify({method:'QRIS'})}));
const completeVisit=()=>act(()=>api(`/api/visits/${$('cVisit').value}/complete`,{method:'POST',body:JSON.stringify({
 diagnosis:$('cDiag').value,action_taken:$('cAction').value,systolic:$('cSys').value,diastolic:$('cDia').value,
 weight_kg:$('cW').value,height_cm:$('cH').value,
 prescriptions:$('cMed').value?[{medicine_id:+$('cMed').value,qty:+$('cQty').value,dosage:'3x1 sesudah makan'}]:[]})}));
</script></body></html>"""

class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def send_json(self, obj, code=200, headers=None):
        body = json.dumps(obj, ensure_ascii=False).encode()
        self.send_response(code); self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        for k, v in (headers or {}).items(): self.send_header(k, v)
        self.end_headers(); self.wfile.write(body)
    def body_json(self):
        n = int(self.headers.get("Content-Length") or 0)
        return json.loads(self.rfile.read(n) or b"{}") if n else {}
    def current_user(self):
        cookie = self.headers.get("Cookie", "")
        m = re.search(r"session=([A-Za-z0-9_-]+)", cookie)
        return SESSIONS.get(m.group(1)) if m else None
    def require(self, roles=None):
        u = self.current_user()
        if not u: self.send_json({"error": "Belum login"}, 401); return None
        if roles and u["role"] not in roles:
            self.send_json({"error": "Peran Anda tidak berhak melakukan aksi ini"}, 403); return None
        return u
    def do_GET(self):
        parsed = urlparse(self.path); path = parsed.path; qs = parse_qs(parsed.query)
        if path == "/":
            body = HTML.encode(); self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body))); self.end_headers(); self.wfile.write(body); return
        if path == "/health": return self.send_json({"status": "ok", "app": "SIPASIEN"})
        u = self.require()
        if not u: return
        conn = connect()
        try:
            limit = min(max(int(qs.get("limit", ["50"])[0]), 1), 200)
            offset = max(int(qs.get("offset", ["0"])[0]), 0)
            if path == "/api/me": return self.send_json(u)
            if path == "/api/dashboard": return self.send_json(dashboard(conn))
            if path == "/api/patients":
                q = f"%{qs.get('q',[''])[0]}%"
                rows = conn.execute("SELECT id,medical_record_no,nik,name,birth_date,gender,phone,address,allergy,blood_type"
                    " FROM patients WHERE name LIKE ? OR medical_record_no LIKE ? OR nik LIKE ? ORDER BY name LIMIT ? OFFSET ?",
                    (q, q, q, limit, offset)).fetchall()
                items = []
                for r in rows:
                    d = dict(r); d["age"] = calc_age(d["birth_date"]); items.append(d)
                return self.send_json({"items": items})
            if path == "/api/doctors":
                rows = conn.execute("SELECT d.id,d.name,d.specialty,d.sip_no,d.consultation_fee,p.name AS poli"
                    " FROM doctors d JOIN poli p ON p.id=d.poli_id WHERE d.is_active=1 ORDER BY p.name,d.name LIMIT ? OFFSET ?",
                    (limit, offset)).fetchall()
                return self.send_json({"items": [dict(r) for r in rows]})
            if path == "/api/medicines":
                rows = conn.execute("SELECT id,code,name,unit,stock,price,expiry_date FROM medicines WHERE is_active=1"
                    " ORDER BY name LIMIT ? OFFSET ?", (limit, offset)).fetchall()
                return self.send_json({"items": [dict(r) for r in rows]})
            if path == "/api/visits":
                status = qs.get("status", [""])[0]
                rows = conn.execute(
                    "SELECT v.id,v.visit_date,v.queue_no,v.complaint,v.status,v.diagnosis,v.total_amount,v.payment_status,"
                    "v.payment_method,pt.name AS patient_name,pt.medical_record_no,d.name AS doctor_name,p.name AS poli"
                    " FROM visits v JOIN patients pt ON pt.id=v.patient_id JOIN doctors d ON d.id=v.doctor_id"
                    " JOIN poli p ON p.id=v.poli_id WHERE (?='' OR v.status=?) ORDER BY v.visit_date DESC,v.id DESC LIMIT ? OFFSET ?",
                    (status, status, limit, offset)).fetchall()
                return self.send_json({"items": [dict(r) for r in rows]})
            if path == "/api/audit":
                if u["role"] != "admin": return self.send_json({"error": "Khusus admin"}, 403)
                rows = conn.execute("SELECT a.id,a.action,a.entity,a.entity_id,a.detail,a.created_at,u.username"
                    " FROM audit_log a LEFT JOIN users u ON u.id=a.user_id ORDER BY a.id DESC LIMIT ? OFFSET ?",
                    (limit, offset)).fetchall()
                return self.send_json({"items": [dict(r) for r in rows]})
            if path == "/api/export/visits.csv":
                rows = conn.execute(
                    "SELECT v.id,v.visit_date,v.queue_no,pt.medical_record_no,pt.name,p.name,d.name,v.complaint,v.status,"
                    "v.diagnosis,v.total_amount,v.payment_status FROM visits v JOIN patients pt ON pt.id=v.patient_id"
                    " JOIN poli p ON p.id=v.poli_id JOIN doctors d ON d.id=v.doctor_id ORDER BY v.visit_date,v.id LIMIT 5000").fetchall()
                out = io.StringIO(); w = csv.writer(out)
                w.writerow(["id","tanggal","antrean","no_rm","pasien","poli","dokter","keluhan","status","diagnosis","total","pembayaran"])
                w.writerows([tuple(r) for r in rows])
                body = out.getvalue().encode()
                self.send_response(200); self.send_header("Content-Type", "text/csv; charset=utf-8")
                self.send_header("Content-Disposition", "attachment; filename=kunjungan-sipasien.csv")
                self.send_header("Content-Length", str(len(body))); self.end_headers(); self.wfile.write(body); return
            return self.send_json({"error": "Endpoint tidak ditemukan"}, 404)
        finally: conn.close()
    def do_POST(self):
        path = urlparse(self.path).path
        try: data = self.body_json()
        except Exception: return self.send_json({"error": "JSON tidak valid"}, 400)
        conn = connect()
        try:
            if path == "/api/login":
                row = conn.execute("SELECT id,username,password_hash,full_name,role FROM users WHERE username=? AND is_active=1",
                                   (str(data.get("username","")),)).fetchone()
                if not row or not verify_password(str(data.get("password","")), row["password_hash"]):
                    return self.send_json({"error": "Username atau password salah"}, 401)
                token = secrets.token_urlsafe(32)
                user = {"id": row["id"], "username": row["username"], "full_name": row["full_name"], "role": row["role"]}
                SESSIONS[token] = user
                return self.send_json(user, headers={"Set-Cookie": f"session={token}; HttpOnly; Path=/; SameSite=Lax"})
            u = self.require(ROLES_WRITE)
            if not u: return
            if path == "/api/logout":
                m = re.search(r"session=([A-Za-z0-9_-]+)", self.headers.get("Cookie",""))
                if m: SESSIONS.pop(m.group(1), None)
                return self.send_json({"ok": True})
            if path == "/api/patients":
                return self.send_json({"id": create_patient(conn, data, u["id"])}, 201)
            if path == "/api/visits":
                return self.send_json({"id": create_visit(conn, data, u["id"])}, 201)
            m = re.fullmatch(r"/api/visits/(\d+)/(status|complete|pay)", path)
            if m:
                vid, action = int(m.group(1)), m.group(2)
                if action == "status": set_visit_status(conn, vid, str(data.get("status","")), u["id"]); return self.send_json({"ok": True})
                if action == "complete":
                    if u["role"] not in ("admin", "dokter"):
                        return self.send_json({"error": "Hanya dokter/admin yang menyelesaikan pemeriksaan"}, 403)
                    return self.send_json({"ok": True, "total_amount": complete_visit(conn, vid, data, u["id"])})
                pay_visit(conn, vid, str(data.get("method","")), u["id"]); return self.send_json({"ok": True})
            return self.send_json({"error": "Endpoint tidak ditemukan"}, 404)
        except (ValueError, KeyError, TypeError) as e:
            conn.rollback(); return self.send_json({"error": str(e)}, 400)
        except sqlite3.IntegrityError as e:
            conn.rollback(); return self.send_json({"error": f"Data melanggar aturan database: {e}"}, 400)
        finally: conn.close()

def main():
    from seed import seed
    conn = init_db(); seed(conn); conn.close()
    port = int(os.environ.get("PORT", "8005"))
    print(f"SIPASIEN berjalan di http://127.0.0.1:{port}")
    ThreadingHTTPServer(("127.0.0.1", port), Handler).serve_forever()

if __name__ == "__main__":
    main()
