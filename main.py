from datetime import UTC, date, datetime, time, timedelta
from uuid import uuid4

from fastapi import Depends, FastAPI, HTTPException, Request, status, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from starlette.exceptions import HTTPException as StarletteHTTPException
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy import func, select
from database import get_db, init_db
from models import Admin, Dokter, JanjiTemu, Pasien
from schema import (
    AdminCreate,
    AdminLogin,
    AdminPasswordUpdate,
    JanjiTemuCreate,
    JanjiTemuStatusUpdate,
    PasienCreate,
    PasienUpdate,
    StaffJanjiTemuCreate,
)
from service import get_current_admin, get_optional_admin, login_admin, register_admin, require_admin, require_roles

from auth import (
    verify_access_token,
    create_access_token,
    verify_password,
    hash_password,
    oAuth2_scheme,
)
from sprint2 import router as sprint2_router

app = FastAPI()
templates = Jinja2Templates(directory="templates")
app.include_router(sprint2_router)


@app.on_event("startup")
def startup():
    init_db()
    db = next(get_db())
    try:
        if db.query(Dokter).count() == 0:
            db.add_all([
                Dokter(
                    nama_dokter="dr. Ratna Wulandari, Sp.PD",
                    departemen="Penyakit Dalam",
                    jadwal_praktek="Senin, Rabu, Jumat, 08:00-12:00",
                    hari_praktek="0,2,4",
                    jam_mulai=time(8, 0),
                    jam_selesai=time(12, 0),
                    durasi_menit=30,
                    status="aktif",
                ),
                Dokter(
                    nama_dokter="dr. Bima Pratama, Sp.A",
                    departemen="Anak",
                    jadwal_praktek="Senin-Sabtu, 09:00-14:00",
                    hari_praktek="0,1,2,3,4,5",
                    jam_mulai=time(9, 0),
                    jam_selesai=time(14, 0),
                    durasi_menit=30,
                    status="aktif",
                ),
                Dokter(
                    nama_dokter="dr. Nadia Putri, Sp.JP",
                    departemen="Jantung",
                    jadwal_praktek="Selasa, Kamis, Sabtu, 10:00-15:00",
                    hari_praktek="1,3,5",
                    jam_mulai=time(10, 0),
                    jam_selesai=time(15, 0),
                    durasi_menit=30,
                    status="aktif",
                ),
            ])
            db.commit()
    finally:
        db.close()


@app.exception_handler(StarletteHTTPException)
async def http_exception_handler(request: Request, exc: StarletteHTTPException):
    if request.url.path.startswith("/api/") or (
        request.url.path == "/login"
        and request.method == "POST"
    ) or (
        request.url.path == "/register"
        and request.method == "POST"
    ):
        return JSONResponse(
            status_code=exc.status_code,
            content={"detail": exc.detail},
        )
    if exc.status_code == status.HTTP_401_UNAUTHORIZED:
        return RedirectResponse(url="/login", status_code=303)
    if exc.status_code == status.HTTP_403_FORBIDDEN:
        return templates.TemplateResponse(
            request=request,
            name="error.html",
            context={
                "status_code": 403,
                "detail": exc.detail,
            },
            status_code=403,
        )
    return templates.TemplateResponse(
        request=request,
        name="error.html",
        context={"status_code": exc.status_code, "detail": exc.detail},
        status_code=exc.status_code
    )


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError):
    if request.url.path.startswith("/api/") or request.url.path in (
        "/login",
        "/register",
    ):
        detail = exc.errors()[0].get("msg", "Data tidak valid.") if exc.errors() else "Data tidak valid."
        return JSONResponse(status_code=422, content={"detail": detail})
    return templates.TemplateResponse(
        request=request,
        name="error.html",
        context={"status_code": 422, "detail": "Data tidak valid."},
        status_code=422,
    )

@app.get("/")
def read_root(request: Request):
    return templates.TemplateResponse(
        request=request,
        name="beranda.html",
        context={},
    )

@app.get("/pasien")
def read_pasien(
    request: Request,
    db: Session = Depends(get_db),
    admin: Admin = Depends(get_current_admin),
):
    pasien_list = db.query(Pasien).order_by(Pasien.id).all()

    return templates.TemplateResponse(
        request=request,
        name="pasien.html",
        context={"pasien_list": pasien_list},
    )


@app.get("/api/pasien")
def list_pasien(
    db: Session = Depends(get_db),
    admin: Admin = Depends(get_current_admin),
):
    return [
        {
            "id": pasien.id,
            "no_rm": pasien.no_rm,
            "nama": pasien.nama,
            "riwayat_alergi": pasien.riwayat_alergi,
        }
        for pasien in db.query(Pasien).order_by(Pasien.nama).all()
    ]

@app.get("/dokter")
def read_dokter(request: Request):
    return templates.TemplateResponse(
        request=request,
        name="cariDokter.html",
        context={},
    )


@app.get("/api/dokter")
def list_dokter(departemen: str | None = None, db: Session = Depends(get_db)):
    query = db.query(Dokter).filter(Dokter.status == "aktif")
    if departemen:
        query = query.filter(Dokter.departemen.ilike(f"%{departemen}%"))
    dokter_list = query.order_by(Dokter.nama_dokter).all()
    return [
        {
            "id": dokter.id,
            "nama_dokter": dokter.nama_dokter,
            "departemen": dokter.departemen,
            "jadwal_praktek": dokter.jadwal_praktek,
            "hari_praktek": dokter.hari_praktek,
        }
        for dokter in dokter_list
    ]


@app.get("/api/dokter/{dokter_id}/slot")
def list_slot_dokter(dokter_id: int, tanggal: date, db: Session = Depends(get_db)):
    dokter = db.query(Dokter).filter(Dokter.id == dokter_id, Dokter.status == "aktif").first()
    if not dokter:
        raise HTTPException(status_code=404, detail="Dokter tidak ditemukan atau tidak aktif.")

    hari_praktek = {int(hari.strip()) for hari in dokter.hari_praktek.split(",") if hari.strip()}
    if tanggal.weekday() not in hari_praktek:
        return {
            "dokter_id": dokter.id,
            "nama_dokter": dokter.nama_dokter,
            "tanggal": tanggal.isoformat(),
            "slots": [],
            "pesan": "Dokter tidak praktik pada tanggal tersebut.",
        }

    jam = datetime.combine(tanggal, dokter.jam_mulai)
    jam_selesai = datetime.combine(tanggal, dokter.jam_selesai)
    booked = {
        janji.jam_kunjungan
        for janji in db.query(JanjiTemu).filter(
            JanjiTemu.dokter_id == dokter_id,
            JanjiTemu.tanggal_kunjungan == tanggal,
            JanjiTemu.status != "batal",
        ).all()
    }

    slots = []
    while jam + timedelta(minutes=dokter.durasi_menit) <= jam_selesai:
        jam_kunjungan = jam.time().replace(second=0, microsecond=0)
        slots.append({
            "jam": jam_kunjungan.strftime("%H:%M"),
            "tersedia": jam_kunjungan not in booked,
        })
        jam += timedelta(minutes=dokter.durasi_menit)

    return {
        "dokter_id": dokter.id,
        "nama_dokter": dokter.nama_dokter,
        "tanggal": tanggal.isoformat(),
        "slots": slots,
        "pesan": None,
    }

@app.get("/staff")
def read_staff(
    request: Request,
    db: Session = Depends(get_db),
    admin: Admin = Depends(get_current_admin),
):
    pasien_list = db.query(Pasien).order_by(Pasien.id.desc()).all()
    hari_ini = date.today()
    awal_bulan = hari_ini.replace(day=1)
    kunjungan_hari_ini = db.query(JanjiTemu).filter(
        JanjiTemu.tanggal_kunjungan == hari_ini,
        JanjiTemu.status != "batal",
    ).count()
    antrian_poli = db.query(JanjiTemu).filter(
        JanjiTemu.status.in_(["menunggu", "dikonfirmasi"]),
    ).count()
    pasien_baru_bulan_ini = sum(
        1 for pasien in pasien_list
        if pasien.created_at and pasien.created_at.date() >= awal_bulan
    )

    return templates.TemplateResponse(
        request=request,
        name="staff.html",
        context={
            "pasien_list": pasien_list,
            "stat_total_pasien": len(pasien_list),
            "stat_kunjungan_hari_ini": kunjungan_hari_ini,
            "stat_antrian_poli": antrian_poli,
            "stat_pasien_baru": pasien_baru_bulan_ini,
            "admin": admin,
        },
    )


@app.get("/api/pasien/{pasien_id}")
def get_pasien(
    pasien_id: int,
    db: Session = Depends(get_db),
    admin: Admin = Depends(get_current_admin),
):
    pasien = db.query(Pasien).filter(Pasien.id == pasien_id).first()
    if not pasien:
        raise HTTPException(status_code=404, detail="Pasien tidak ditemukan.")
    return {
        "id": pasien.id,
        "no_rm": pasien.no_rm,
        "nama": pasien.nama,
        "nik": pasien.nik,
        "tanggal_lahir": pasien.tanggal_lahir.isoformat(),
        "jenis_kelamin": pasien.jenis_kelamin,
        "no_hp": pasien.no_hp,
        "email": pasien.email,
        "alamat": pasien.alamat,
        "kecamatan": pasien.kecamatan,
        "golongan_darah": pasien.golongan_darah,
        "riwayat_alergi": pasien.riwayat_alergi,
    }


@app.patch("/api/pasien/{pasien_id}")
def update_pasien(
    pasien_id: int,
    payload: PasienUpdate,
    db: Session = Depends(get_db),
    admin: Admin = Depends(require_admin),
):
    pasien = db.query(Pasien).filter(Pasien.id == pasien_id).first()
    if not pasien:
        raise HTTPException(status_code=404, detail="Pasien tidak ditemukan.")

    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(pasien, field, value)

    db.commit()
    db.refresh(pasien)
    return {"pesan": "Data pasien berhasil diperbarui.", "id": pasien.id}

@app.post("/buatPasien")
def create_pasien(
    pasien: PasienCreate,
    db: Session = Depends(get_db),
    admin: Admin = Depends(require_admin),
):
    existing_pasien = db.query(Pasien).filter(Pasien.nik == pasien.nik).first()
    if existing_pasien:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="NIK sudah terdaftar.",
        )

    nomor_rm = f"RM-{date.today().strftime('%Y%m%d')}-{uuid4().hex[:6].upper()}"
    data_pasien = Pasien(
        **pasien.model_dump(),
        no_rm=nomor_rm,
    )
    db.add(data_pasien)

    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="NIK sudah terdaftar.",
        ) from exc

    db.refresh(data_pasien)
    return data_pasien


@app.post("/api/janji-temu/staff", status_code=201)
def create_staff_appointment(
    payload: StaffJanjiTemuCreate,
    db: Session = Depends(get_db),
    admin: Admin = Depends(require_roles("admin", "dokter", "farmasi_lab")),
):
    if payload.tanggal_kunjungan < date.today():
        raise HTTPException(status_code=400, detail="Tanggal kunjungan tidak boleh sebelum hari ini.")

    pasien = db.query(Pasien).filter(Pasien.id == payload.pasien_id).first()
    if not pasien:
        raise HTTPException(status_code=404, detail="Pasien tidak ditemukan.")

    dokter = db.query(Dokter).filter(Dokter.id == payload.dokter_id, Dokter.status == "aktif").first()
    if not dokter:
        raise HTTPException(status_code=404, detail="Dokter tidak ditemukan atau tidak aktif.")

    hari_praktek = {int(hari.strip()) for hari in dokter.hari_praktek.split(",") if hari.strip()}
    if payload.tanggal_kunjungan.weekday() not in hari_praktek:
        raise HTTPException(status_code=400, detail="Dokter tidak praktik pada tanggal yang dipilih.")

    jam = payload.jam_kunjungan.replace(second=0, microsecond=0)
    jam_mulai = dokter.jam_mulai.replace(second=0, microsecond=0)
    jam_selesai = dokter.jam_selesai.replace(second=0, microsecond=0)
    if jam < jam_mulai or jam >= jam_selesai:
        raise HTTPException(status_code=400, detail="Jam kunjungan berada di luar jadwal dokter.")

    bentrok = db.query(JanjiTemu).filter(
        JanjiTemu.dokter_id == dokter.id,
        JanjiTemu.tanggal_kunjungan == payload.tanggal_kunjungan,
        JanjiTemu.jam_kunjungan == jam,
        JanjiTemu.status != "batal",
    ).first()
    if bentrok:
        raise HTTPException(status_code=409, detail="Slot jam baru saja terisi. Silakan pilih slot lain.")

    janji = JanjiTemu(
        kode_booking=f"MDC-{datetime.now(UTC).strftime('%Y%m%d')}-{uuid4().hex[:6].upper()}",
        pasien_id=pasien.id,
        dokter_id=dokter.id,
        tanggal_kunjungan=payload.tanggal_kunjungan,
        jam_kunjungan=jam,
        keluhan=payload.keluhan,
        status="menunggu",
    )
    db.add(janji)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="Slot jam baru saja terisi.") from exc
    db.refresh(janji)
    return {
        "id": janji.id,
        "kode_booking": janji.kode_booking,
        "nama_pasien": pasien.nama,
        "pesan": "Kunjungan berhasil dibuat.",
    }


@app.post("/api/janji-temu", status_code=201)
def create_appointment_api(payload: JanjiTemuCreate, db: Session = Depends(get_db)):
    if payload.tanggal_kunjungan < date.today():
        raise HTTPException(status_code=400, detail="Tanggal kunjungan tidak boleh sebelum hari ini.")

    dokter = db.query(Dokter).filter(Dokter.id == payload.dokter_id, Dokter.status == "aktif").first()
    if not dokter:
        raise HTTPException(status_code=404, detail="Dokter tidak ditemukan atau tidak aktif.")

    hari_praktek = {int(hari.strip()) for hari in dokter.hari_praktek.split(",") if hari.strip()}
    if payload.tanggal_kunjungan.weekday() not in hari_praktek:
        raise HTTPException(status_code=400, detail="Dokter tidak praktik pada tanggal yang dipilih.")

    jam_payload = payload.jam_kunjungan.replace(second=0, microsecond=0)
    jam_mulai = dokter.jam_mulai.replace(second=0, microsecond=0)
    jam_selesai = dokter.jam_selesai.replace(second=0, microsecond=0)
    if jam_payload < jam_mulai or jam_payload >= jam_selesai:
        raise HTTPException(status_code=400, detail="Jam kunjungan berada di luar jadwal dokter.")

    selisih_menit = (
        jam_payload.hour * 60 + jam_payload.minute
        - jam_mulai.hour * 60
        - jam_mulai.minute
    )
    if selisih_menit < 0 or selisih_menit % dokter.durasi_menit != 0:
        raise HTTPException(status_code=400, detail="Jam kunjungan tidak tersedia pada jadwal dokter.")

    bentrok = db.query(JanjiTemu).filter(
        JanjiTemu.dokter_id == payload.dokter_id,
        JanjiTemu.tanggal_kunjungan == payload.tanggal_kunjungan,
        JanjiTemu.jam_kunjungan == jam_payload,
        JanjiTemu.status != "batal",
    ).first()
    if bentrok:
        raise HTTPException(status_code=409, detail="Slot jam baru saja terisi. Silakan pilih slot lain.")

    pasien = db.query(Pasien).filter(Pasien.nik == payload.nik).first()
    if pasien:
        if (
            pasien.tanggal_lahir != payload.tanggal_lahir
            or pasien.jenis_kelamin != payload.jenis_kelamin
        ):
            raise HTTPException(
                status_code=409,
                detail="NIK sudah terdaftar dengan identitas pasien yang berbeda.",
            )
    else:
        nomor_rm = f"RM-{date.today().strftime('%Y%m%d')}-{uuid4().hex[:6].upper()}"
        pasien = Pasien(
            no_rm=nomor_rm,
            nama=payload.nama,
            nik=payload.nik,
            tanggal_lahir=payload.tanggal_lahir,
            jenis_kelamin=payload.jenis_kelamin,
            no_hp=payload.no_hp,
            email=payload.email,
            keluhan=payload.keluhan,
        )
        db.add(pasien)
        db.flush()

    kode_booking = f"MDC-{datetime.now(UTC).strftime('%Y%m%d')}-{uuid4().hex[:6].upper()}"
    janji = JanjiTemu(
        kode_booking=kode_booking,
        pasien_id=pasien.id,
        dokter_id=dokter.id,
        tanggal_kunjungan=payload.tanggal_kunjungan,
        jam_kunjungan=jam_payload,
        keluhan=payload.keluhan,
        status="menunggu",
    )
    db.add(janji)

    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="Slot jam baru saja terisi. Silakan pilih slot lain.") from exc

    db.refresh(janji)
    return {
        "id": janji.id,
        "kode_booking": janji.kode_booking,
        "dokter_id": dokter.id,
        "nama_dokter": dokter.nama_dokter,
        "departemen": dokter.departemen,
        "tanggal_kunjungan": janji.tanggal_kunjungan,
        "jam_kunjungan": janji.jam_kunjungan.strftime("%H:%M"),
        "status": janji.status,
        "pesan": "Janji temu berhasil dibuat.",
    }

@app.get("/stok-obat")
def stok_obat_page(
    request: Request,
    admin: Admin = Depends(require_roles("admin", "farmasi_lab")),
):
    return templates.TemplateResponse(
        request=request,
        name="stokObat.html",
        context={"admin": admin},
    )


@app.get("/e-resep")
def e_resep_page(
    request: Request,
    admin: Admin = Depends(require_roles("admin", "dokter", "farmasi_lab")),
):
    return templates.TemplateResponse(
        request=request,
        name="eResep.html",
        context={"admin": admin},
    )


@app.get("/laboratorium")
def laboratorium_page(
    request: Request,
    admin: Admin = Depends(require_roles("admin", "dokter", "farmasi_lab")),
):
    return templates.TemplateResponse(
        request=request,
        name="laboratorium.html",
        context={"admin": admin},
    )


@app.get("/infoKlinik")
def read_info_klinik(request: Request):
    return templates.TemplateResponse(
        request=request,
        name="infoKlinik.html",
        context={},
    )


@app.get("/buat-janji")
def create_appointment(request: Request):
    return templates.TemplateResponse(
        request=request,
        name="buatJanji.html",
        context={},
    )

@app.get("/register")
def register(
    request: Request,
    db: Session = Depends(get_db),
):
    total_admin = db.query(Admin).count()
    if total_admin > 0:
        admin = get_optional_admin(request, db)
        if not admin:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Silakan login sebagai admin.",
            )
        if admin.role != "admin":
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Hanya admin yang dapat membuat akun.",
            )
    return templates.TemplateResponse(
        request=request,
        name="register.html",
        context={"no_admin": total_admin == 0},
    )


@app.post("/register", status_code=201)
def register_account(
    payload: AdminCreate,
    request: Request,
    db: Session = Depends(get_db),
):
    total_admin = db.query(Admin).count()
    if total_admin == 0:
        role = "admin"
    else:
        logged_admin = get_optional_admin(request, db)
        if not logged_admin:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Silakan login sebagai admin.",
            )
        if logged_admin.role != "admin":
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Hanya admin yang dapat membuat akun.",
            )
        role = payload.role
    admin = register_admin(
        username=payload.username,
        nama_lengkap=payload.nama_lengkap,
        password=payload.password,
        role=role,
        db=db,
    )
    logged_admin = get_optional_admin(request, db)
    return {
        "pesan": "Registrasi berhasil.",
        "id": admin.id,
        "username": admin.username,
        "redirect": "/info-admin" if logged_admin else "/login",
    }


@app.get("/login")
def login(request: Request, db: Session = Depends(get_db)):
    return templates.TemplateResponse(
        request=request,
        name="login.html",
        context={"no_admin": db.query(Admin).count() == 0},
    )


@app.post("/login")
def login_account(
    payload: AdminLogin,
    response: Response,
    db: Session = Depends(get_db),
):
    admin, token = login_admin(payload.username, payload.password, db)
    response.set_cookie(
        key="access_token",
        value=token,
        httponly=True,
        samesite="lax",
        max_age=60 * 60 * 24 * 7,
    )
    return {
        "pesan": "Login berhasil.",
        "username": admin.username,
        "role": admin.role,
        "redirect": (
            "/e-resep" if admin.role == "farmasi_lab"
            else "/antrean" if admin.role == "dokter"
            else "/staff"
        ),
    }


@app.post("/logout")
def logout(response: Response):
    response.delete_cookie("access_token")
    return {"pesan": "Logout berhasil.", "redirect": "/login"}


@app.post("/api/admin/password")
def update_admin_password(
    payload: AdminPasswordUpdate,
    db: Session = Depends(get_db),
    admin: Admin = Depends(require_admin),
):
    if payload.password != payload.password_confirmation:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Konfirmasi password tidak sama.",
        )

    admin.hashed_password = hash_password(payload.password)
    db.commit()
    db.refresh(admin)
    return {"pesan": "Password admin berhasil diperbarui."}


@app.get("/info-admin")
def info_admin(
    request: Request,
    db: Session = Depends(get_db),
    admin: Admin = Depends(require_admin),
):
    return templates.TemplateResponse(
        request=request,
        name="infoAdmin.html",
        context={"admin": admin},
    )

@app.get("/antrean")
def read_antrean(
    request: Request,
    db: Session = Depends(get_db),
    admin: Admin = Depends(require_roles("admin", "dokter")),
):
    hari_ini = date.today()
    antrean_list = db.query(JanjiTemu).order_by(
        JanjiTemu.tanggal_kunjungan.desc(),
        JanjiTemu.jam_kunjungan,
    ).all()
    menunggu = db.query(JanjiTemu).filter(JanjiTemu.status == "menunggu").count()
    sedang_diperiksa = db.query(JanjiTemu).filter(
        JanjiTemu.status == "diperiksa"
    ).count()
    kunjungan_hari_ini = db.query(JanjiTemu).filter(
        JanjiTemu.tanggal_kunjungan == hari_ini,
        JanjiTemu.status != "batal",
    ).count()
    selesai_hari_ini = db.query(JanjiTemu).filter(
        JanjiTemu.tanggal_kunjungan == hari_ini,
        JanjiTemu.status == "selesai",
    ).count()
    poli_list = db.query(Dokter.departemen).filter(Dokter.status == "aktif").distinct().order_by(Dokter.departemen).all()

    return templates.TemplateResponse(
        request=request,
        name="antrean.html",
        context={
            "antrean_list": antrean_list,
            "admin": admin,
            "stat_menunggu": menunggu,
            "stat_sedang_diperiksa": sedang_diperiksa,
            "stat_kunjungan_hari_ini": kunjungan_hari_ini,
            "stat_selesai_hari_ini": selesai_hari_ini,
            "poli_list": [row[0] for row in poli_list],
        },
    )


@app.get("/api/janji-temu/{janji_id}")
def get_appointment(
    janji_id: int,
    db: Session = Depends(get_db),
    admin: Admin = Depends(get_current_admin),
):
    janji = db.query(JanjiTemu).filter(JanjiTemu.id == janji_id).first()
    if not janji:
        raise HTTPException(status_code=404, detail="Kunjungan tidak ditemukan.")
    return {
        "id": janji.id,
        "kode_booking": janji.kode_booking,
        "nama_pasien": janji.pasien.nama,
        "no_rm": janji.pasien.no_rm,
        "nik": janji.pasien.nik,
        "jenis_kelamin": janji.pasien.jenis_kelamin,
        "tanggal_lahir": janji.pasien.tanggal_lahir.isoformat(),
        "no_hp": janji.pasien.no_hp,
        "riwayat_alergi": janji.pasien.riwayat_alergi,
        "tanggal_kunjungan": janji.tanggal_kunjungan.isoformat(),
        "jam_kunjungan": janji.jam_kunjungan.strftime("%H:%M"),
        "nama_dokter": janji.dokter.nama_dokter,
        "departemen": janji.dokter.departemen,
        "keluhan": janji.keluhan,
        "status": janji.status,
    }


@app.patch("/api/janji-temu/{janji_id}/status")
def update_appointment_status(
    janji_id: int,
    payload: JanjiTemuStatusUpdate,
    db: Session = Depends(get_db),
    admin: Admin = Depends(require_roles("admin", "dokter")),
):
    janji = db.query(JanjiTemu).filter(JanjiTemu.id == janji_id).first()
    if not janji:
        raise HTTPException(status_code=404, detail="Kunjungan tidak ditemukan.")

    status_lama = janji.status
    status_baru = payload.status
    transitions = {
        "menunggu": {"dikonfirmasi", "batal"},
        "dikonfirmasi": {"diperiksa", "batal"},
        "diperiksa": {"selesai", "batal"},
        "selesai": set(),
        "batal": set(),
    }
    if status_baru not in transitions.get(status_lama, set()):
        raise HTTPException(
            status_code=400,
            detail=f"Status {status_lama} tidak dapat diubah menjadi {status_baru}.",
        )

    now = datetime.now(UTC)
    if status_baru == "dikonfirmasi":
        janji.confirmed_at = janji.confirmed_at or now
    elif status_baru == "diperiksa":
        janji.checked_in_at = janji.checked_in_at or now
        janji.examined_at = janji.examined_at or now
    elif status_baru == "selesai":
        janji.completed_at = janji.completed_at or now

    janji.status = status_baru
    db.commit()
    db.refresh(janji)
    return {
        "pesan": "Status kunjungan berhasil diperbarui.",
        "status": janji.status,
        "id": janji.id,
    }