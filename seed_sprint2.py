from datetime import date, timedelta

from auth import hash_password
from database import init_db, SessionLocal
from models import Admin, Obat, ObatBatch, Pasien


PASSWORD_FARMASI = "farmasi123"

OBAT_DEMO = [
    ("MED-AMX", "Amoxicillin 500mg", "Penisilin / Amoxicillin", "tablet", 20),
    ("MED-PCT", "Paracetamol 500mg", "Paracetamol", "tablet", 30),
    ("MED-IBU", "Ibuprofen 400mg", "Ibuprofen", "tablet", 20),
    ("MED-CFX", "Cefixime 200mg", "Cefixime", "kapsul", 15),
    ("MED-ORL", "Oralit", "Glukosa / Elektrolit", "sachet", 25),
    ("MED-CTZ", "Cetirizine 10mg", "Cetirizine", "tablet", 15),
    ("MED-OMP", "Omeprazole 20mg", "Omeprazole", "kapsul", 15),
    ("MED-VIT", "Vitamin C 500mg", "Asam askorbat", "tablet", 30),
    ("MED-ANT", "Antasida Sirup", "Aluminium hidroksida / Magnesium hidroksida", "botol", 10),
    ("MED-ORS", "Dextromethorphan 15mg", "Dextromethorphan", "sirup", 10),
]


def seed():
    init_db()
    db = SessionLocal()
    try:
        admin = db.query(Admin).filter(Admin.username == "apt_sari").first()
        if not admin:
            admin = Admin(
                username="apt_sari",
                nama_lengkap="Sari Farmasi",
                role="farmasi_lab",
                hashed_password=hash_password(PASSWORD_FARMASI),
                is_active=True,
            )
            db.add(admin)
            db.flush()

        today = date.today()
        for index, (kode, nama, kandungan, satuan, minimum) in enumerate(OBAT_DEMO, start=1):
            obat = db.query(Obat).filter(Obat.kode_obat == kode).first()
            if not obat:
                obat = Obat(
                    kode_obat=kode,
                    nama_obat=nama,
                    kandungan_aktif=kandungan,
                    satuan=satuan,
                    stok_minimum=minimum,
                    is_active=True,
                )
                db.add(obat)
                db.flush()

            batch_specs = [
                (f"{kode}-EXPIRED", 12, today - timedelta(days=30)),
                (f"{kode}-NEAR", 25, today + timedelta(days=30 + (index % 16))),
                (f"{kode}-SAFE", 60, today + timedelta(days=180 + index)),
            ]
            for no_batch, jumlah, kedaluwarsa in batch_specs:
                if not db.query(ObatBatch).filter(
                    ObatBatch.obat_id == obat.id,
                    ObatBatch.no_batch == no_batch,
                ).first():
                    db.add(ObatBatch(
                        obat_id=obat.id,
                        no_batch=no_batch,
                        jumlah_stok=jumlah,
                        tanggal_kedaluwarsa=kedaluwarsa,
                    ))

        pasien = db.query(Pasien).filter(Pasien.nik == "3276011505950001").first()
        if not pasien:
            pasien = Pasien(
                no_rm="RM-DEMO-000001",
                nama="Ahmad Fauzi",
                nik="3276011505950001",
                tanggal_lahir=date(1995, 5, 15),
                jenis_kelamin="L",
                no_hp="081234567890",
                alamat="Jl. Dipatiukur",
                kecamatan="Coblong",
                golongan_darah="O",
                riwayat_alergi="Penisilin",
            )
            db.add(pasien)

        db.commit()
        print("Seed Sprint 2-3 selesai.")
        print("Akun demo: apt_sari")
        print(f"Password: {PASSWORD_FARMASI}")
        print("Pasien demo: Ahmad Fauzi (NIK 3276011505950001)")
    finally:
        db.close()


if __name__ == "__main__":
    seed()
