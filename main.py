from fastapi import FastAPI

from schema import PasienCreate

app = FastAPI()


list_pasien = [
    {
        "id": 1,
        "nama": "Budi Santoso",
        "nik": "3204011205950001",
        "tanggal_lahir": "1995-05-12",
        "jenis_kelamin": "L",
        "no_hp": "081234567890",
        "keluhan": "Demam dan batuk 3 hari",
        "status": "menunggu",
    },
    {
        "id": 2,
        "nama": "Siti Aminah",
        "nik": "3204015508880002",
        "tanggal_lahir": "1988-08-15",
        "jenis_kelamin": "P",
        "no_hp": "081398765432",
        "keluhan": "Kontrol tekanan darah",
        "status": "diproses",
    },
    {
        "id": 3,
        "nama": "Andi Pratama",
        "nik": "3204012011010003",
        "tanggal_lahir": "2001-11-20",
        "jenis_kelamin": "L",
        "no_hp": "085712345678",
        "keluhan": "Sakit gigi geraham",
        "status": "selesai",
    },
]

@app.get("/")
def read_root():
    return {"Hello": "World"}

@app.get("/pasien")
def read_pasien():
    return list_pasien

@app.get("/dokter")
def read_dokter():
    return {"message": "This is the dokter endpoint"}

@app.get("/staff")
def read_staff():
    return {"message": "This is the staff endpoint"}

@app.post("/pasien")
def create_pasien(pasien: PasienCreate):
    new_id = max(p["id"] for p in list_pasien) + 1 if list_pasien else 1
    new_pasien = pasien.dict()
    new_pasien["id"] = new_id
    new_pasien["status"] = "menunggu"
    list_pasien.append(new_pasien)
    return new_pasien

