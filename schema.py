from datetime import date
from typing import Literal
from pydantic import BaseModel, Field


class UserBase(BaseModel):
    id: int = Field(..., description="The unique identifier for the user")
    name: str = Field(..., description="The name of the user")
    email: str = Field(..., description="The email address of the user")


class PasienBase(BaseModel):
    nama: str = Field(..., min_length=2, max_length=100, description="Nama lengkap pasien")
    nik: str = Field(..., min_length=16, max_length=16, pattern=r"^\d{16}$", description="NIK 16 digit")
    tanggal_lahir: date = Field(..., description="Tanggal lahir (YYYY-MM-DD)")
    jenis_kelamin: Literal["L", "P"] = Field(..., description="Jenis kelamin: L atau P")
    no_hp: str = Field(..., min_length=10, max_length=15, description="Nomor HP aktif pasien")
    email: str | None = Field(default=None, description="Email pasien (opsional)")
    keluhan: str = Field(..., min_length=3, description="Keluhan utama pasien")


class PasienCreate(PasienBase):
    pass


class PasienUpdate(BaseModel):
    nama: str | None = None
    no_hp: str | None = None
    email: str | None = None
    keluhan: str | None = None
    status: Literal["menunggu", "diproses", "selesai", "batal"] | None = None


class Pasien(PasienBase):
    id: int = Field(..., description="ID unik pasien")
    status: Literal["menunggu", "diproses", "selesai", "batal"] = Field(
        default="menunggu",
        description="Status antrean pasien",
    )