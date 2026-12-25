from datetime import date, datetime, time
from sqlalchemy import DateTime, ForeignKey, Integer, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column, relationship
from database import Base


class Admin(Base):
    __tablename__ = "admin"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    username: Mapped[str] = mapped_column(String(35), unique=True, index=True, nullable=False)
    nama_lengkap: Mapped[str] = mapped_column(String(100), nullable=False)
    role: Mapped[str] = mapped_column(String(20), nullable=False, default="admin")
    hashed_password: Mapped[str] = mapped_column(String(255), nullable=False)
    is_active: Mapped[bool] = mapped_column(nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Pasien(Base):
    __tablename__ = "pasien"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    no_rm: Mapped[str] = mapped_column(String(20), unique=True, index=True, nullable=False)
    nama: Mapped[str] = mapped_column(String(100), nullable=False)
    nik: Mapped[str] = mapped_column(String(16), unique=True, index=True, nullable=False)
    tanggal_lahir: Mapped[date] = mapped_column(nullable=False)
    jenis_kelamin: Mapped[str] = mapped_column(String(1), nullable=False)  # 'L' atau 'P'
    no_hp: Mapped[str] = mapped_column(String(15), nullable=False)
    email: Mapped[str | None] = mapped_column(String(255), nullable=True)
    alamat: Mapped[str | None] = mapped_column(Text, nullable=True)
    kecamatan: Mapped[str | None] = mapped_column(String(60), nullable=True)
    golongan_darah: Mapped[str | None] = mapped_column(String(3), nullable=True)
    riwayat_alergi: Mapped[str | None] = mapped_column(Text, nullable=True)
    keluhan: Mapped[str] = mapped_column(Text, nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    janji_temu: Mapped[list["JanjiTemu"]] = relationship(back_populates="pasien")


class Dokter(Base):
    __tablename__ = "dokter"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    nama_dokter: Mapped[str] = mapped_column(String(100), nullable=False)
    departemen: Mapped[str] = mapped_column(String(50), nullable=False)
    jadwal_praktek: Mapped[str] = mapped_column(String(100), nullable=False)
    # Angka weekday Python: Senin=0 .. Minggu=6 (contoh: "0,1,2,3,4")
    hari_praktek: Mapped[str] = mapped_column(String(20), nullable=False)
    jam_mulai: Mapped[time] = mapped_column(nullable=False)
    jam_selesai: Mapped[time] = mapped_column(nullable=False)
    durasi_menit: Mapped[int] = mapped_column(Integer, nullable=False, default=30)
    foto: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="aktif")

    janji_temu: Mapped[list["JanjiTemu"]] = relationship(back_populates="dokter")


class JanjiTemu(Base):
    __tablename__ = "janji_temu"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    kode_booking: Mapped[str] = mapped_column(String(24), unique=True, index=True, nullable=False)
    pasien_id: Mapped[int] = mapped_column(ForeignKey("pasien.id"), nullable=False, index=True)
    dokter_id: Mapped[int] = mapped_column(ForeignKey("dokter.id"), nullable=False, index=True)

    tanggal_kunjungan: Mapped[date] = mapped_column(nullable=False, index=True)
    jam_kunjungan: Mapped[time] = mapped_column(nullable=False)
    keluhan: Mapped[str] = mapped_column(Text, nullable=False)

    # menunggu -> dikonfirmasi -> diperiksa -> selesai (atau batal)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="menunggu", index=True)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    checked_in_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    examined_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    pasien: Mapped["Pasien"] = relationship(back_populates="janji_temu")
    dokter: Mapped["Dokter"] = relationship(back_populates="janji_temu")