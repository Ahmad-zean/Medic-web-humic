from sqlalchemy import create_engine, event, inspect, text
from sqlalchemy.orm import DeclarativeBase, sessionmaker

DATABASE_URL = "sqlite:///./medic.db"

engine = create_engine(
    DATABASE_URL,
    connect_args={"check_same_thread": False},
)


# Aktifkan foreign key constraint khusus SQLite
@event.listens_for(engine, "connect")
def set_sqlite_pragma(dbapi_connection, connection_record):
    cursor = dbapi_connection.cursor()
    cursor.execute("PRAGMA foreign_keys=ON")
    cursor.close()


SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


class Base(DeclarativeBase):
    pass


def init_db():
    import models  # Memuat semua model SQLAlchemy sebelum membuat tabel

    Base.metadata.create_all(bind=engine)

    inspector = inspect(engine)
    if "pasien" in inspector.get_table_names():
        existing_columns = {
            column["name"]
            for column in inspector.get_columns("pasien")
        }
        migrations = {
            "no_rm": "ALTER TABLE pasien ADD COLUMN no_rm VARCHAR(20)",
            "alamat": "ALTER TABLE pasien ADD COLUMN alamat TEXT",
            "kecamatan": "ALTER TABLE pasien ADD COLUMN kecamatan VARCHAR(60)",
            "golongan_darah": "ALTER TABLE pasien ADD COLUMN golongan_darah VARCHAR(3)",
            "riwayat_alergi": "ALTER TABLE pasien ADD COLUMN riwayat_alergi TEXT",
            "created_at": "ALTER TABLE pasien ADD COLUMN created_at DATETIME",
        }

        with engine.begin() as connection:
            for column_name, migration_sql in migrations.items():
                if column_name not in existing_columns:
                    connection.execute(text(migration_sql))

            if "no_rm" not in existing_columns:
                rows = connection.execute(
                    text("SELECT id FROM pasien")
                ).fetchall()
                for (pasien_id,) in rows:
                    connection.execute(
                        text(
                            "UPDATE pasien "
                            "SET no_rm = :no_rm "
                            "WHERE id = :pasien_id"
                        ),
                        {
                            "no_rm": f"RM-LAMA-{pasien_id:06d}",
                            "pasien_id": pasien_id,
                        },
                    )

            connection.execute(
                text(
                    "CREATE UNIQUE INDEX IF NOT EXISTS "
                    "ix_pasien_no_rm ON pasien(no_rm)"
                )
            )
            connection.execute(
                text(
                    "UPDATE pasien SET created_at = CURRENT_TIMESTAMP "
                    "WHERE created_at IS NULL"
                )
            )

    if "janji_temu" in inspector.get_table_names():
        with engine.begin() as connection:
            janji_columns = {
                column["name"]
                for column in inspect(engine).get_columns("janji_temu")
            }
            if "confirmed_at" not in janji_columns:
                connection.execute(
                    text("ALTER TABLE janji_temu ADD COLUMN confirmed_at DATETIME")
                )
            connection.execute(
                text(
                    "CREATE UNIQUE INDEX IF NOT EXISTS "
                    "ix_janji_temu_active_slot "
                    "ON janji_temu (dokter_id, tanggal_kunjungan, jam_kunjungan) "
                    "WHERE status != 'batal'"
                )
            )


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()