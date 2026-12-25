import json
from datetime import UTC, date, datetime, timedelta
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from database import get_db
from models import (
    Admin, JanjiTemu, Obat, ObatBatch, Pemeriksaan, PermintaanLab,
    Resep, ResepItem,
)
from schema import (
    LabCreate, LabUpdate, ObatBatchCreate, ObatCreate,
    PemeriksaanCreate, ResepCreate, ResepStatusUpdate,
)
from service import get_current_admin, require_roles

router = APIRouter()

ICD10_REFERENSI = [
    {"kode": "A09", "nama": "Diare"},
    {"kode": "A90", "nama": "Demam berdarah dengue"},
    {"kode": "A91", "nama": "Demam berdarah dengue, tanpa manifestasi tertentu"},
    {"kode": "A01", "nama": "Demam tifoid"},
    {"kode": "J00", "nama": "Nasofaringitis akut"},
    {"kode": "J06", "nama": "Infeksi saluran napas atas akut"},
    {"kode": "J18", "nama": "Pneumonia"},
    {"kode": "I10", "nama": "Hipertensi esensial"},
    {"kode": "E11", "nama": "Diabetes melitus tipe 2"},
    {"kode": "K29", "nama": "Gastritis"},
    {"kode": "R50", "nama": "Demam, penyebab tidak diketahui"},
    {"kode": "R51", "nama": "Sakit kepala"},
    {"kode": "H10", "nama": "Konjungtivitis"},
    {"kode": "K30", "nama": "Dispepsia fungsional"},
    {"kode": "J45", "nama": "Asma"},
    {"kode": "N39", "nama": "Gangguan saluran kemih"},
]


def _serial_pasien(janji: JanjiTemu):
    pasien = janji.pasien
    return {
        "id": pasien.id,
        "nama": pasien.nama,
        "no_rm": pasien.no_rm,
        "riwayat_alergi": pasien.riwayat_alergi,
    }


def _has_allergy(pasien, obat_list):
    alergi = (pasien.riwayat_alergi or "").strip()
    if not alergi or alergi.lower() in ("tidak ada", "tidak ada.", "-"):
        return False
    alergi_tokens = [x.strip().lower() for x in alergi.replace(",", ";").replace("/", ";").split(";") if x.strip()]
    for obat in obat_list:
        haystack = f"{obat.nama_obat} {obat.kandungan_aktif}".lower()
        if any(token and token in haystack for token in alergi_tokens):
            return True
    return True


@router.get("/api/icd10/referensi")
def icd10_referensi(admin: Admin = Depends(get_current_admin)):
    return ICD10_REFERENSI


@router.get("/api/janji-temu/{janji_id}/pemeriksaan")
def get_pemeriksaan(
    janji_id: int,
    db: Session = Depends(get_db),
    admin: Admin = Depends(require_roles("admin", "dokter")),
):
    janji = db.query(JanjiTemu).filter(JanjiTemu.id == janji_id).first()
    if not janji:
        raise HTTPException(status_code=404, detail="Kunjungan tidak ditemukan.")
    pemeriksaan = db.query(Pemeriksaan).filter(Pemeriksaan.janji_temu_id == janji_id).first()
    resep_list = db.query(Resep).filter(Resep.pemeriksaan_id == pemeriksaan.id).all() if pemeriksaan else []
    lab_list = db.query(PermintaanLab).filter(PermintaanLab.pemeriksaan_id == pemeriksaan.id).all() if pemeriksaan else []

    return {
        "janji": {"id": janji.id, "status": janji.status, "keluhan": janji.keluhan},
        "pasien": _serial_pasien(janji),
        "pemeriksaan": None if not pemeriksaan else {
            "id": pemeriksaan.id,
            "kode_icd10": pemeriksaan.kode_icd10,
            "nama_diagnosa": pemeriksaan.nama_diagnosa,
            "catatan_diagnosa": pemeriksaan.catatan_diagnosa,
            "is_kasus_baru": pemeriksaan.is_kasus_baru,
        },
        "resep": [
            {"id": resep.id, "nomor_resep": resep.nomor_resep, "status": resep.status}
            for resep in resep_list
        ],
        "lab": [
            {"id": lab.id, "nomor_lab": lab.nomor_lab, "jenis_tes": lab.jenis_tes, "status": lab.status}
            for lab in lab_list
        ],
        "riwayat_alergi": janji.pasien.riwayat_alergi,
    }


@router.post("/api/janji-temu/{janji_id}/pemeriksaan")
def save_pemeriksaan(
    janji_id: int,
    payload: PemeriksaanCreate,
    db: Session = Depends(get_db),
    admin: Admin = Depends(require_roles("admin", "dokter")),
):
    janji = db.query(JanjiTemu).filter(JanjiTemu.id == janji_id).first()
    if not janji:
        raise HTTPException(status_code=404, detail="Kunjungan tidak ditemukan.")
    if janji.status != "diperiksa":
        raise HTTPException(status_code=400, detail="Pemeriksaan hanya dapat disimpan saat kunjungan berstatus diperiksa.")

    pemeriksaan = db.query(Pemeriksaan).filter(Pemeriksaan.janji_temu_id == janji_id).first()
    if pemeriksaan:
        pemeriksaan.kode_icd10 = payload.kode_icd10
        pemeriksaan.nama_diagnosa = payload.nama_diagnosa
        pemeriksaan.catatan_diagnosa = payload.catatan_diagnosa
        pemeriksaan.is_kasus_baru = payload.is_kasus_baru
        pemeriksaan.dokter_admin_id = admin.id
        pemeriksaan.updated_at = datetime.now(UTC)
    else:
        pemeriksaan = Pemeriksaan(
            janji_temu_id=janji_id,
            dokter_admin_id=admin.id,
            kode_icd10=payload.kode_icd10,
            nama_diagnosa=payload.nama_diagnosa,
            catatan_diagnosa=payload.catatan_diagnosa,
            is_kasus_baru=payload.is_kasus_baru,
        )
        db.add(pemeriksaan)
    db.commit()
    db.refresh(pemeriksaan)
    return {"id": pemeriksaan.id, "pesan": "Diagnosa berhasil disimpan."}


def _stock_summary(obat: Obat, db: Session):
    today = date.today()
    batches = db.query(ObatBatch).filter(
        ObatBatch.obat_id == obat.id
    ).order_by(ObatBatch.tanggal_kedaluwarsa.asc(), ObatBatch.id.asc()).all()
    layak = sum(b.jumlah_stok for b in batches if b.jumlah_stok > 0 and b.tanggal_kedaluwarsa >= today)
    kadaluwarsa = sum(b.jumlah_stok for b in batches if b.jumlah_stok > 0 and b.tanggal_kedaluwarsa < today)
    nearest = min((b.tanggal_kedaluwarsa for b in batches if b.jumlah_stok > 0), default=None)
    status_stok = "habis" if layak == 0 else "menipis" if layak <= obat.stok_minimum else "aman"
    return {
        "id": obat.id,
        "kode_obat": obat.kode_obat,
        "nama_obat": obat.nama_obat,
        "kandungan_aktif": obat.kandungan_aktif,
        "satuan": obat.satuan,
        "stok_minimum": obat.stok_minimum,
        "is_active": obat.is_active,
        "total_stok_layak": layak,
        "stok_kadaluwarsa": kadaluwarsa,
        "status_stok": status_stok,
        "nearest_expiry": nearest.isoformat() if nearest else None,
        "batch": [
            {
                "id": b.id,
                "no_batch": b.no_batch,
                "jumlah_stok": b.jumlah_stok,
                "tanggal_kedaluwarsa": b.tanggal_kedaluwarsa.isoformat(),
            }
            for b in batches
        ],
    }


@router.get("/api/obat")
def list_obat(db: Session = Depends(get_db), admin: Admin = Depends(get_current_admin)):
    return [_stock_summary(obat, db) for obat in db.query(Obat).filter(Obat.is_active == True).order_by(Obat.nama_obat).all()]


@router.post("/api/obat", status_code=201)
def create_obat(
    payload: ObatCreate,
    db: Session = Depends(get_db),
    admin: Admin = Depends(require_roles("admin", "farmasi_lab")),
):
    if db.query(Obat).filter(Obat.kode_obat == payload.kode_obat).first():
        raise HTTPException(status_code=409, detail="Kode obat sudah terdaftar.")
    obat = Obat(**payload.model_dump())
    db.add(obat)
    db.commit()
    db.refresh(obat)
    return _stock_summary(obat, db)


@router.post("/api/obat/{obat_id}/batch", status_code=201)
def create_obat_batch(
    obat_id: int,
    payload: ObatBatchCreate,
    db: Session = Depends(get_db),
    admin: Admin = Depends(require_roles("admin", "farmasi_lab")),
):
    obat = db.query(Obat).filter(Obat.id == obat_id).first()
    if not obat:
        raise HTTPException(status_code=404, detail="Obat tidak ditemukan.")
    if db.query(ObatBatch).filter(ObatBatch.obat_id == obat_id, ObatBatch.no_batch == payload.no_batch).first():
        raise HTTPException(status_code=409, detail="Nomor batch sudah digunakan untuk obat ini.")
    batch = ObatBatch(obat_id=obat_id, **payload.model_dump())
    db.add(batch)
    db.commit()
    db.refresh(batch)
    return {"id": batch.id, "pesan": "Batch obat berhasil ditambahkan."}


@router.get("/api/stok/peringatan")
def warning_stock(db: Session = Depends(get_db), admin: Admin = Depends(get_current_admin)):
    today = date.today()
    obat_menipis = []
    for obat in db.query(Obat).filter(Obat.is_active == True).all():
        summary = _stock_summary(obat, db)
        if summary["total_stok_layak"] <= obat.stok_minimum:
            obat_menipis.append(summary)
    expired = []
    near_expiry = []
    for batch in db.query(ObatBatch).all():
        sisa = (batch.tanggal_kedaluwarsa - today).days
        item = {
            "obat_id": batch.obat_id,
            "no_batch": batch.no_batch,
            "jumlah_stok": batch.jumlah_stok,
            "tanggal_kedaluwarsa": batch.tanggal_kedaluwarsa.isoformat(),
            "sisa_hari": sisa,
        }
        if sisa < 0:
            expired.append(item)
        elif sisa <= 60:
            near_expiry.append(item)
    return {"obat_menipis": obat_menipis, "batch_hampir_kedaluwarsa": near_expiry, "batch_kedaluwarsa": expired}


@router.post("/api/pemeriksaan/{pemeriksaan_id}/resep", status_code=201)
def create_resep(
    pemeriksaan_id: int,
    payload: ResepCreate,
    db: Session = Depends(get_db),
    admin: Admin = Depends(require_roles("admin", "dokter")),
):
    pemeriksaan = db.query(Pemeriksaan).filter(Pemeriksaan.id == pemeriksaan_id).first()
    if not pemeriksaan:
        raise HTTPException(status_code=404, detail="Pemeriksaan tidak ditemukan.")
    janji = db.query(JanjiTemu).filter(JanjiTemu.id == pemeriksaan.janji_temu_id).first()
    if not janji or janji.status != "diperiksa":
        raise HTTPException(status_code=400, detail="Resep hanya dapat dibuat saat kunjungan berstatus diperiksa.")

    obat_ids = {item.obat_id for item in payload.item}
    obat_map = {obat.id: obat for obat in db.query(Obat).filter(Obat.id.in_(obat_ids)).all()}
    if len(obat_map) != len(obat_ids):
        raise HTTPException(status_code=404, detail="Satu atau lebih obat tidak ditemukan.")

    resep = Resep(
        nomor_resep=f"RX-{datetime.now(UTC).strftime('%Y%m%d')}-{uuid4().hex[:6].upper()}",
        pemeriksaan_id=pemeriksaan.id,
        status="menunggu",
        catatan_farmasi=payload.catatan_farmasi,
    )
    db.add(resep)
    db.flush()
    for item in payload.item:
        db.add(ResepItem(
            resep_id=resep.id,
            obat_id=item.obat_id,
            jumlah=item.jumlah,
            aturan_pakai=item.aturan_pakai,
        ))
    db.commit()
    db.refresh(resep)

    return {
        "id": resep.id,
        "nomor_resep": resep.nomor_resep,
        "peringatan_alergi": _has_allergy(janji.pasien, obat_map.values()),
    }


def _serial_resep(resep: Resep, db: Session):
    pemeriksaan = db.query(Pemeriksaan).filter(Pemeriksaan.id == resep.pemeriksaan_id).first()
    janji = db.query(JanjiTemu).filter(JanjiTemu.id == pemeriksaan.janji_temu_id).first() if pemeriksaan else None
    items = db.query(ResepItem).filter(ResepItem.resep_id == resep.id).all()
    item_list = []
    for item in items:
        obat = db.query(Obat).filter(Obat.id == item.obat_id).first()
        summary = _stock_summary(obat, db) if obat else None
        item_list.append({
            "id": item.id,
            "obat_id": item.obat_id,
            "nama_obat": obat.nama_obat if obat else None,
            "kandungan_aktif": obat.kandungan_aktif if obat else None,
            "jumlah": item.jumlah,
            "aturan_pakai": item.aturan_pakai,
            "stok_layak": summary["total_stok_layak"] if summary else 0,
            "batch_terpakai": json.loads(item.batch_terpakai) if item.batch_terpakai else [],
        })
    return {
        "id": resep.id,
        "nomor_resep": resep.nomor_resep,
        "status": resep.status,
        "catatan_farmasi": resep.catatan_farmasi,
        "created_at": resep.created_at.isoformat() if resep.created_at else None,
        "processed_at": resep.processed_at.isoformat() if resep.processed_at else None,
        "dispensed_at": resep.dispensed_at.isoformat() if resep.dispensed_at else None,
        "pasien": _serial_pasien(janji) if janji else None,
        "dokter": {"nama_dokter": janji.dokter.nama_dokter, "departemen": janji.dokter.departemen} if janji else None,
        "diagnosa": None if not pemeriksaan else {
            "kode_icd10": pemeriksaan.kode_icd10,
            "nama_diagnosa": pemeriksaan.nama_diagnosa,
        },
        "item": item_list,
    }


@router.get("/api/resep")
def list_resep(
    status: str | None = None,
    db: Session = Depends(get_db),
    admin: Admin = Depends(require_roles("admin", "dokter", "farmasi_lab")),
):
    query = db.query(Resep)
    if status:
        query = query.filter(Resep.status == status)
    return [_serial_resep(resep, db) for resep in query.order_by(Resep.created_at.desc()).all()]


@router.patch("/api/resep/{resep_id}/status")
def update_resep_status(
    resep_id: int,
    payload: ResepStatusUpdate,
    db: Session = Depends(get_db),
    admin: Admin = Depends(require_roles("admin", "farmasi_lab")),
):
    resep = db.query(Resep).filter(Resep.id == resep_id).first()
    if not resep:
        raise HTTPException(status_code=404, detail="Resep tidak ditemukan.")

    allowed = {
        "menunggu": {"diproses", "batal"},
        "diproses": {"diserahkan", "batal"},
    }
    if payload.status not in allowed.get(resep.status, set()):
        raise HTTPException(status_code=400, detail=f"Status {resep.status} tidak dapat diubah menjadi {payload.status}.")

    if payload.status == "diproses":
        resep.processed_at = datetime.now(UTC)
    elif payload.status == "batal":
        pass
    elif payload.status == "diserahkan":
        today = date.today()
        items = db.query(ResepItem).filter(ResepItem.resep_id == resep.id).all()
        for item in items:
            obat = db.query(Obat).filter(Obat.id == item.obat_id).first()
            layak = sum(
                batch.jumlah_stok
                for batch in db.query(ObatBatch).filter(
                    ObatBatch.obat_id == item.obat_id,
                    ObatBatch.jumlah_stok > 0,
                    ObatBatch.tanggal_kedaluwarsa >= today,
                ).all()
            )
            if layak < item.jumlah:
                kekurangan = item.jumlah - layak
                db.rollback()
                raise HTTPException(
                    status_code=409,
                    detail={
                        "pesan": "Stok obat tidak cukup.",
                        "nama_obat": obat.nama_obat if obat else "Obat tidak diketahui",
                        "jumlah_kekurangan": kekurangan,
                    },
                )

        potongan = {}
        for item in items:
            remaining = item.jumlah
            detail_batch = []
            batches = db.query(ObatBatch).filter(
                ObatBatch.obat_id == item.obat_id,
                ObatBatch.jumlah_stok > 0,
                ObatBatch.tanggal_kedaluwarsa >= today,
            ).order_by(ObatBatch.tanggal_kedaluwarsa.asc(), ObatBatch.id.asc()).all()
            for batch in batches:
                if remaining <= 0:
                    break
                diambil = min(batch.jumlah_stok, remaining)
                batch.jumlah_stok -= diambil
                remaining -= diambil
                detail_batch.append({
                    "no_batch": batch.no_batch,
                    "jumlah_diambil": diambil,
                    "tanggal_kedaluwarsa": batch.tanggal_kedaluwarsa.isoformat(),
                })
            item.batch_terpakai = json.dumps(detail_batch)
            potongan[item.obat_id] = remaining
        resep.dispensed_at = datetime.now(UTC)

    if payload.catatan_farmasi is not None:
        resep.catatan_farmasi = payload.catatan_farmasi
    resep.status = payload.status
    db.commit()
    db.refresh(resep)
    return _serial_resep(resep, db)


@router.post("/api/pemeriksaan/{pemeriksaan_id}/lab", status_code=201)
def create_lab(
    pemeriksaan_id: int,
    payload: LabCreate,
    db: Session = Depends(get_db),
    admin: Admin = Depends(require_roles("admin", "dokter")),
):
    pemeriksaan = db.query(Pemeriksaan).filter(Pemeriksaan.id == pemeriksaan_id).first()
    if not pemeriksaan:
        raise HTTPException(status_code=404, detail="Pemeriksaan tidak ditemukan.")
    janji = db.query(JanjiTemu).filter(JanjiTemu.id == pemeriksaan.janji_temu_id).first()
    if not janji or janji.status != "diperiksa":
        raise HTTPException(status_code=400, detail="Order lab hanya dapat dibuat saat kunjungan berstatus diperiksa.")
    lab = PermintaanLab(
        nomor_lab=f"LAB-{datetime.now(UTC).strftime('%Y%m%d')}-{uuid4().hex[:6].upper()}",
        pemeriksaan_id=pemeriksaan.id,
        jenis_tes=payload.jenis_tes,
        catatan_dokter=payload.catatan_dokter,
        status="menunggu",
    )
    db.add(lab)
    db.commit()
    db.refresh(lab)
    return {"id": lab.id, "nomor_lab": lab.nomor_lab, "pesan": "Permintaan laboratorium berhasil dibuat."}


def _serial_lab(lab: PermintaanLab, db: Session):
    pemeriksaan = db.query(Pemeriksaan).filter(Pemeriksaan.id == lab.pemeriksaan_id).first()
    janji = db.query(JanjiTemu).filter(JanjiTemu.id == pemeriksaan.janji_temu_id).first() if pemeriksaan else None
    now = datetime.now(UTC)
    start = lab.processed_at or lab.created_at
    end = lab.completed_at
    menunggu_menit = None
    durasi_menit = None
    if lab.created_at:
        menunggu_menit = max(0, int(((lab.processed_at or now) - lab.created_at).total_seconds() // 60))
    if lab.processed_at:
        durasi_menit = max(0, int(((end or now) - lab.processed_at).total_seconds() // 60))
    return {
        "id": lab.id,
        "nomor_lab": lab.nomor_lab,
        "jenis_tes": lab.jenis_tes,
        "catatan_dokter": lab.catatan_dokter,
        "hasil": lab.hasil,
        "nilai_rujukan": lab.nilai_rujukan,
        "kesimpulan": lab.kesimpulan,
        "status": lab.status,
        "created_at": lab.created_at.isoformat() if lab.created_at else None,
        "processed_at": lab.processed_at.isoformat() if lab.processed_at else None,
        "completed_at": lab.completed_at.isoformat() if lab.completed_at else None,
        "menunggu_menit": menunggu_menit,
        "durasi_menit": durasi_menit,
        "pasien": _serial_pasien(janji) if janji else None,
        "dokter": {"nama_dokter": janji.dokter.nama_dokter, "departemen": janji.dokter.departemen} if janji else None,
        "diagnosa": None if not pemeriksaan else {
            "kode_icd10": pemeriksaan.kode_icd10,
            "nama_diagnosa": pemeriksaan.nama_diagnosa,
        },
    }


@router.get("/api/lab")
def list_lab(
    status: str | None = None,
    db: Session = Depends(get_db),
    admin: Admin = Depends(require_roles("admin", "dokter", "farmasi_lab")),
):
    query = db.query(PermintaanLab)
    if status:
        query = query.filter(PermintaanLab.status == status)
    return [_serial_lab(lab, db) for lab in query.order_by(PermintaanLab.created_at.desc()).all()]


@router.patch("/api/lab/{lab_id}")
def update_lab(
    lab_id: int,
    payload: LabUpdate,
    db: Session = Depends(get_db),
    admin: Admin = Depends(require_roles("admin", "farmasi_lab")),
):
    lab = db.query(PermintaanLab).filter(PermintaanLab.id == lab_id).first()
    if not lab:
        raise HTTPException(status_code=404, detail="Permintaan lab tidak ditemukan.")
    allowed = {
        "menunggu": {"diproses", "batal"},
        "diproses": {"selesai", "batal"},
    }
    if payload.status not in allowed.get(lab.status, set()):
        raise HTTPException(status_code=400, detail=f"Status {lab.status} tidak dapat diubah menjadi {payload.status}.")
    if payload.status == "selesai" and not (payload.hasil or "").strip():
        raise HTTPException(status_code=400, detail="Hasil laboratorium wajib diisi untuk menyelesaikan order.")

    now = datetime.now(UTC)
    if payload.status == "diproses":
        lab.processed_at = now
        lab.petugas_admin_id = admin.id
    elif payload.status == "selesai":
        lab.completed_at = now
        lab.hasil = payload.hasil
        lab.nilai_rujukan = payload.nilai_rujukan
        lab.kesimpulan = payload.kesimpulan
        lab.petugas_admin_id = lab.petugas_admin_id or admin.id
    lab.status = payload.status
    db.commit()
    db.refresh(lab)
    return _serial_lab(lab, db)
