from datetime import date, datetime, time
from typing import Literal, Optional
from pydantic import BaseModel, ConfigDict, Field, model_validator


# --- ADMIN ---
class AdminBase(BaseModel):
    username: str = Field(..., min_length=4, max_length=35, pattern=r"^[a-zA-Z0-9_]+$")
    nama_lengkap: str = Field(..., min_length=3, max_length=100)
    role: Literal["admin", "dokter", "farmasi_lab"] = "admin"


class AdminCreate(AdminBase):
    password: str = Field(..., min_length=6, max_length=64)


class AdminLogin(BaseModel):
    username: str = Field(..., min_length=4, max_length=35)
    password: str = Field(..., min_length=6, max_length=64)


class AdminPasswordUpdate(BaseModel):
    password: str = Field(..., min_length=6, max_length=64)
    password_confirmation: str = Field(..., min_length=6, max_length=64)


class AdminResponse(AdminBase):
    id: int
    is_active: bool
    created_at: datetime
    model_config = ConfigDict(from_attributes=True)


# --- DOKTER & SLOT ---
class DokterCreate(BaseModel):
    nama_dokter: str = Field(..., min_length=3, max_length=100, examples=["dr. Budi Santoso"])
    departemen: str = Field(..., min_length=2, max_length=50, examples=["Poli Umum"])
    jadwal_praktek: str = Field(..., max_length=100, examples=["Senin-Jumat, 08:00-12:00"])
    hari_praktek: str = Field(
        ...,
        pattern=r"^[0-6](,[0-6])*$",
        description="Senin=0 s.d. Minggu=6 dipisah koma",
        examples=["0,1,2,3,4"],
    )
    jam_mulai: time = Field(..., examples=["08:00"])
    jam_selesai: time = Field(..., examples=["12:00"])
    durasi_menit: int = Field(default=30, ge=10, le=120)
    foto: Optional[str] = None
    status: Literal["aktif", "nonaktif"] = "aktif"

    @model_validator(mode="after")
    def cek_rentang_jam(self):
        if self.jam_selesai <= self.jam_mulai:
            raise ValueError("jam_selesai harus lebih besar dari jam_mulai")
        return self


class DokterRingkas(BaseModel):
    id: int
    nama_dokter: str
    departemen: str
    model_config = ConfigDict(from_attributes=True)


class DokterResponse(DokterCreate):
    id: int
    model_config = ConfigDict(from_attributes=True)


class SlotItem(BaseModel):
    jam: str
    tersedia: bool


class JadwalSlotResponse(BaseModel):
    dokter_id: int
    nama_dokter: str
    tanggal: date
    slots: list[SlotItem]


# --- PASIEN ---
class PasienRingkas(BaseModel):
    id: int
    no_rm: str
    nama: str
    nik: str
    tanggal_lahir: date
    jenis_kelamin: str
    no_hp: str
    riwayat_alergi: Optional[str] = None
    model_config = ConfigDict(from_attributes=True)


class PasienUpdate(BaseModel):
    nama: Optional[str] = Field(None, min_length=2, max_length=100)
    no_hp: Optional[str] = Field(None, pattern=r"^\d{10,15}$")
    email: Optional[str] = Field(None, max_length=255)
    alamat: Optional[str] = None
    kecamatan: Optional[str] = Field(None, max_length=60)
    golongan_darah: Optional[Literal["A", "B", "AB", "O", "-"]] = None
    riwayat_alergi: Optional[str] = None


class PasienResponse(PasienRingkas):
    email: Optional[str] = None
    alamat: Optional[str] = None
    kecamatan: Optional[str] = None
    golongan_darah: Optional[str] = None
    created_at: datetime
    
class PasienCreate(BaseModel):
    nama: str = Field(..., min_length=2, max_length=100, examples=["Ahmad Fauzi"])
    nik: str = Field(..., pattern=r"^\d{16}$", examples=["3276011505950001"])
    tanggal_lahir: date = Field(..., examples=["1995-05-15"])
    jenis_kelamin: Literal["L", "P"] = Field(..., examples=["L"])
    no_hp: str = Field(..., pattern=r"^\d{10,15}$", examples=["081234567890"])
    email: Optional[str] = Field(None, max_length=255, examples=["ahmad.fauzi@email.com"])
    alamat: Optional[str] = Field(None, examples=["Jl. Margonda Raya No. 10"])
    kecamatan: Optional[str] = Field(None, max_length=60, examples=["Beji"])
    golongan_darah: Optional[Literal["A", "B", "AB", "O", "-"]] = None
    riwayat_alergi: Optional[str] = Field(None, examples=["Tidak ada"])

# --- JANJI TEMU / KUNJUNGAN ---
class JanjiTemuCreate(BaseModel):
    # Data identitas pasien
    nama: str = Field(..., min_length=2, max_length=100, examples=["Ahmad Fauzi"])
    nik: str = Field(..., pattern=r"^\d{16}$", examples=["3276011505950001"])
    tanggal_lahir: date = Field(..., examples=["1995-05-15"])
    jenis_kelamin: Literal["L", "P"] = Field(..., examples=["L"])
    no_hp: str = Field(..., pattern=r"^\d{10,15}$", examples=["081234567890"])
    email: Optional[str] = Field(None, max_length=255, examples=["ahmad.fauzi@email.com"])

    # Pilihan jadwal langsung (WAJIB)
    dokter_id: int = Field(..., gt=0, examples=[1])
    tanggal_kunjungan: date = Field(..., examples=["2026-12-18"])
    jam_kunjungan: time = Field(..., examples=["08:00"])
    keluhan: str = Field(..., min_length=3, examples=["Demam sejak 2 hari disertai batuk"])


class JanjiTemuStatusUpdate(BaseModel):
    status: Literal["dikonfirmasi", "diperiksa", "selesai", "batal"]


class JanjiTemuPublicResponse(BaseModel):
    id: int
    kode_booking: str
    dokter_id: int
    nama_dokter: str
    departemen: str
    tanggal_kunjungan: date
    jam_kunjungan: time
    status: str
    pesan: str


class JanjiTemuRiwayatItem(BaseModel):
    id: int
    kode_booking: str
    tanggal_kunjungan: date
    jam_kunjungan: time
    keluhan: str
    status: str
    dokter: DokterRingkas
    model_config = ConfigDict(from_attributes=True)


class PasienDetailResponse(PasienResponse):
    janji_temu: list[JanjiTemuRiwayatItem] = []


class JanjiTemuResponse(BaseModel):
    id: int
    kode_booking: str
    tanggal_kunjungan: date
    jam_kunjungan: time
    keluhan: str
    status: str
    created_at: datetime
    checked_in_at: Optional[datetime] = None
    examined_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    pasien: PasienRingkas
    dokter: DokterRingkas
    model_config = ConfigDict(from_attributes=True)


class StaffJanjiTemuCreate(BaseModel):
    pasien_id: int = Field(..., gt=0)
    dokter_id: int = Field(..., gt=0)
    tanggal_kunjungan: date
    jam_kunjungan: time
    keluhan: str = Field(..., min_length=3)


class PemeriksaanCreate(BaseModel):
    kode_icd10: str = Field(..., min_length=3, max_length=10)
    nama_diagnosa: Optional[str] = Field(None, max_length=150)
    catatan_diagnosa: Optional[str] = None
    is_kasus_baru: bool = True


class ObatCreate(BaseModel):
    kode_obat: str = Field(..., min_length=1, max_length=20)
    nama_obat: str = Field(..., min_length=1, max_length=120)
    kandungan_aktif: str = Field(..., min_length=1, max_length=120)
    satuan: str = Field(..., min_length=1, max_length=30)
    stok_minimum: int = Field(default=10, ge=0)


class ObatBatchCreate(BaseModel):
    no_batch: str = Field(..., min_length=1, max_length=40)
    jumlah_stok: int = Field(..., gt=0)
    tanggal_kedaluwarsa: date


class ResepItemCreate(BaseModel):
    obat_id: int = Field(..., gt=0)
    jumlah: int = Field(..., gt=0)
    aturan_pakai: str = Field(..., min_length=1, max_length=150)


class ResepCreate(BaseModel):
    item: list[ResepItemCreate] = Field(..., min_length=1)
    catatan_farmasi: Optional[str] = None


class ResepStatusUpdate(BaseModel):
    status: Literal["diproses", "diserahkan", "batal"]
    catatan_farmasi: Optional[str] = None


class LabCreate(BaseModel):
    jenis_tes: str = Field(..., min_length=2, max_length=100)
    catatan_dokter: Optional[str] = None


class LabUpdate(BaseModel):
    status: Literal["diproses", "selesai", "batal"]
    hasil: Optional[str] = None
    nilai_rujukan: Optional[str] = None
    kesimpulan: Optional[Literal["normal", "abnormal", "kritis"]] = None