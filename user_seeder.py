"""
User Seeder untuk data demo SMK Xaverius Palembang:
- 30 Guru (role: guru, username: guru01 .. guru30, NIY: GRU001 .. GRU030)
- 30 Siswa (role: siswa, username: siswa01 .. siswa30, NIS: 20260001 .. 20260030)
- 30 Orang Tua (username: ortu01 .. ortu30, otomatis terhubung ke siswa01 .. siswa30)
- 10 Pembimbing PKL / IDUKA (username: pkl01 .. pkl10, terhubung ke guru pembimbing)

Semua akun memakai password: admin123
Aman dijalankan berkali-kali (otomatis skip jika username/data sudah ada).

Cara menjalankan di VPS (Docker):
    docker exec -it presensi-app python user_seeder.py

Cara menjalankan lokal:
    python user_seeder.py
"""
import os
import sys
import uuid
from datetime import date

sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from config.database.db import SessionLocal, engine, Base
from domains.auth.auth_service import hash_password
from domains.auth.role_model import RoleModel
from domains.users.user_model import UserModel
from domains.employee.employee_model import EmployeeModel, EmployeeDetailModel
from domains.student.student_model import StudentModel
from domains.parent.parent_model import UserParentModel, ParentModel
from domains.internshipSupervisor.internship_supervisor_model import InternshipSupervisorModel

DEFAULT_PASSWORD = "admin123"
TOTAL_GURU = 30
TOTAL_SISWA = 30
TOTAL_ORANG_TUA = 30
TOTAL_PEMBIMBING_PKL = 10


def generate_uuid() -> str:
    return str(uuid.uuid4())


NAMA_GURU = [
    ("Budi", "Santoso", "L"),
    ("Siti", "Rahmawati", "P"),
    ("Agus", "Setiawan", "L"),
    ("Dewi", "Lestari", "P"),
    ("Hendra", "Wijaya", "L"),
    ("Rina", "Kusuma", "P"),
    ("Dedi", "Kurniawan", "L"),
    ("Yulia", "Puspita", "P"),
    ("Eko", "Prasetyo", "L"),
    ("Fitri", "Handayani", "P"),
    ("Andi", "Saputra", "L"),
    ("Maya", "Sari", "P"),
    ("Rudi", "Hartono", "L"),
    ("Lina", "Marlina", "P"),
    ("Fajar", "Nugroho", "L"),
    ("Novi", "Anggraini", "P"),
    ("Bambang", "Susilo", "L"),
    ("Indah", "Permata", "P"),
    ("Taufik", "Hidayat", "L"),
    ("Sri", "Wahyuni", "P"),
    ("Wahyu", "Hidayatullah", "L"),
    ("Ratna", "Dewi", "P"),
    ("Arief", "Rahman", "L"),
    ("Diana", "Purnama", "P"),
    ("Irwan", "Syahputra", "L"),
    ("Mega", "Utami", "P"),
    ("Yusuf", "Maulana", "L"),
    ("Eka", "Putri", "P"),
    ("Rizky", "Pratama", "L"),
    ("Nita", "Kurniawati", "P"),
]

NAMA_SISWA = [
    ("Aditya", "Pratama", "L"),
    ("Aulia", "Putri", "P"),
    ("Bagas", "Saputra", "L"),
    ("Clara", "Natalia", "P"),
    ("Dimas", "Ramadhan", "L"),
    ("Elsa", "Febriani", "P"),
    ("Farhan", "Akbar", "L"),
    ("Grace", "Evelyn", "P"),
    ("Hafiz", "Alfarizi", "L"),
    ("Intan", "Cahyani", "P"),
    ("Kevin", "Christian", "L"),
    ("Laras", "Wulandari", "P"),
    ("Muhammad", "Fikri", "L"),
    ("Nadia", "Safitri", "P"),
    ("Oscar", "Fernando", "L"),
    ("Putri", "Ayu", "P"),
    ("Rafa", "Maulana", "L"),
    ("Salsa", "Billa", "P"),
    ("Tegar", "Wicaksono", "L"),
    ("Vanesa", "Aurelia", "P"),
    ("Willy", "Sanjaya", "L"),
    ("Yohana", "Gabriela", "P"),
    ("Zaki", "Fadillah", "L"),
    ("Bella", "Anastasia", "P"),
    ("Candra", "Gunawan", "L"),
    ("Dinda", "Kartika", "P"),
    ("Evan", "Jonathan", "L"),
    ("Fanny", "Oktaviani", "P"),
    ("Gilang", "Permana", "L"),
    ("Hana", "Puspitasari", "P"),
]

PEKERJAAN_ORTU = [
    "Wiraswasta",
    "Pegawai Swasta",
    "PNS",
    "Pedagang",
    "Teknisi",
    "Karyawan BUMN",
    "Pengusaha",
    "Guru",
    "Dokter",
    "Akuntan",
]

DATA_IDUKA = [
    ("PT Telkom Indonesia Palembang", "Bapak Irfan Hakim", "Telekomunikasi & Jaringan", "Jl. Kapten A. Rivai No. 20, Palembang", "0711351001", "H. Bambang Sutrisno", -2.9761, 104.7754),
    ("PT Pusri Palembang", "Ibu Kartika Sari", "Industri Kimia & Manufaktur", "Jl. Mayor Zen, Kalidoni, Palembang", "0711712002", "Ir. Hendro Wibowo", -2.9688, 104.8012),
    ("PT Bank Sumsel Babel", "Bapak Reza Pahlevi", "Perbankan & Keuangan", "Jl. Gubernur H. Ahmad Bastari No. 7, Palembang", "0711522003", "Drs. Ahmad Fauzi", -3.0056, 104.7725),
    ("PT Bukit Asam (Persero) Tbk", "Ibu Nadia Larasati", "Pertambangan & Energi", "Jl. Demang Lebar Daun No. 15, Palembang", "0711413004", "Ir. Darmawan Putra", -2.9720, 104.7380),
    ("CV Digital Kreatif Sriwijaya", "Bapak Hendra Kusuma", "Pengembangan Software & IT", "Jl. Jenderal Sudirman No. 88, Palembang", "0711364005", "Hendra Kusuma, S.Kom", -2.9795, 104.7565),
    ("PT Astra Honda Motor Palembang", "Bapak Dedi Supriyadi", "Otomotif & Bengkel Resmi", "Jl. Soekarno Hatta No. 45, Palembang", "0711445006", "Antonius Wijaya", -2.9482, 104.7341),
    ("Hotel Aryaduta Palembang", "Ibu Melissa Tan", "Perhotelan & Pariwisata", "Jl. POM IX Kampus, Ilir Barat I, Palembang", "0711386007", "Christian Halim", -2.9779, 104.7420),
    ("PT PLN (Persero) UID S2JB", "Bapak Fajar Pratama", "Ketenagalistrikan & Teknik", "Jl. Kapten A. Rivai No. 37, Palembang", "0711357008", "Ir. Syaiful Bahri", -2.9784, 104.7510),
    ("PT Semen Baturaja (Persero)", "Ibu Ratih Puspita", "Industri & Logistik", "Jl. Abikusno Cokrosuyoso, Kertapati, Palembang", "0711518009", "Ir. Agus Salim", -3.0195, 104.7452),
    ("PT Media Informasi Sumsel", "Bapak Tommy Gunawan", "Desain Grafis & Multimedia", "Jl. Veteran No. 112, Ilir Timur II, Palembang", "0711379010", "Tommy Gunawan, M.M", -2.9742, 104.7640),
]


def ensure_role(db, role_name: str) -> RoleModel:
    role = db.query(RoleModel).filter(RoleModel.name == role_name).first()
    if not role:
        role = RoleModel(id=generate_uuid(), name=role_name)
        db.add(role)
        db.flush()
    return role


def seed_guru(db, hashed_pw: str) -> list[EmployeeModel]:
    print(f"\n[1/4] Seeding {TOTAL_GURU} Guru...")
    role_guru = ensure_role(db, "guru")
    created = 0
    employees: list[EmployeeModel] = []

    for i in range(1, TOTAL_GURU + 1):
        username = f"guru{i:02d}"
        niy = f"GRU{i:03d}"
        email = f"guru{i:02d}@smkxaverius.sch.id"
        phone = f"08127000{i:04d}"
        first_name, last_name, gender = NAMA_GURU[(i - 1) % len(NAMA_GURU)]

        existing_emp = db.query(EmployeeModel).filter(EmployeeModel.niy == niy).first()
        if existing_emp:
            employees.append(existing_emp)
            continue

        existing_user = db.query(UserModel).filter(UserModel.username == username).first()
        if existing_user:
            if existing_user.employee_profile:
                employees.append(existing_user.employee_profile)
            continue

        user = UserModel(
            id=generate_uuid(),
            full_name=f"{first_name} {last_name}",
            username=username,
            password=hashed_pw,
            status=True,
        )
        user.roles = [role_guru]
        db.add(user)
        db.flush()

        emp = EmployeeModel(
            id=generate_uuid(),
            user_id=user.id,
            first_name=first_name,
            last_name=last_name,
            niy=niy,
            email=email,
            status=True,
        )
        db.add(emp)
        db.flush()

        detail = EmployeeDetailModel(
            id=generate_uuid(),
            employee_id=emp.id,
            gender=gender,
            birth_place="Palembang",
            birth_date=date(1980 + (i % 15), ((i - 1) % 12) + 1, ((i - 1) % 28) + 1),
            address=f"Jl. Merdeka No. {i}, Palembang",
            RT=f"{(i % 9) + 1:02d}",
            RW=f"{(i % 5) + 1:02d}",
            zip_code="30126",
            phone_number=phone,
            description=f"Guru SMK Xaverius Palembang #{i}",
        )
        db.add(detail)
        employees.append(emp)
        created += 1

    db.commit()
    print(f"  ✔ Guru selesai. Dibuat baru: {created}, Total: {len(employees)}")
    return employees


def seed_siswa(db, hashed_pw: str) -> list[StudentModel]:
    print(f"\n[2/4] Seeding {TOTAL_SISWA} Siswa...")
    role_siswa = ensure_role(db, "siswa")
    created = 0
    students: list[StudentModel] = []

    for i in range(1, TOTAL_SISWA + 1):
        username = f"siswa{i:02d}"
        nis = f"2026{i:04d}"
        nisn = f"009100{i:04d}"
        nik = f"167101010109{i:04d}"
        email = f"siswa{i:02d}@student.smkxaverius.sch.id"
        phone = f"08527100{i:04d}"
        first_name, last_name, gender = NAMA_SISWA[(i - 1) % len(NAMA_SISWA)]

        existing_student = db.query(StudentModel).filter(StudentModel.nis == nis).first()
        if existing_student:
            students.append(existing_student)
            continue

        existing_user = db.query(UserModel).filter(UserModel.username == username).first()
        if existing_user:
            if existing_user.student_profile:
                students.append(existing_user.student_profile)
            continue

        user = UserModel(
            id=generate_uuid(),
            full_name=f"{first_name} {last_name}",
            username=username,
            password=hashed_pw,
            status=True,
        )
        user.roles = [role_siswa]
        db.add(user)
        db.flush()

        student = StudentModel(
            id=generate_uuid(),
            user_id=user.id,
            nis=nis,
            nisn=nisn,
            nik=nik,
            first_name=first_name,
            last_name=last_name,
            email=email,
            gender=gender,
            rt=f"{(i % 9) + 1:02d}",
            rw=f"{(i % 5) + 1:02d}",
            birth_place="Palembang",
            birth_date=date(2008 + (i % 3), ((i - 1) % 12) + 1, ((i - 1) % 28) + 1),
            blood_type=["A", "B", "AB", "O"][i % 4],
            zip_code="30126",
            phone_number=phone,
            address=f"Jl. Veteran Lr. {i}, Palembang",
            status=True,
        )
        db.add(student)
        students.append(student)
        created += 1

    db.commit()
    print(f"  ✔ Siswa selesai. Dibuat baru: {created}, Total: {len(students)}")
    return students


def seed_orang_tua(db, hashed_pw: str, students: list[StudentModel]) -> None:
    print(f"\n[3/4] Seeding {TOTAL_ORANG_TUA} Orang Tua...")
    ensure_role(db, "orang_tua")
    created = 0

    for i in range(1, TOTAL_ORANG_TUA + 1):
        username = f"ortu{i:02d}"
        email = f"ortu{i:02d}@mail.com"
        nik = f"167102020278{i:04d}"
        phone = f"08137200{i:04d}"
        student = students[i - 1] if i - 1 < len(students) else None
        parent_name = (
            f"Orang Tua {student.first_name} {student.last_name}"
            if student
            else f"Orang Tua Siswa {i:02d}"
        )

        existing_user = db.query(UserParentModel).filter(UserParentModel.username == username).first()
        if existing_user:
            continue

        parent_user = UserParentModel(
            id=generate_uuid(),
            username=username,
            password=hashed_pw,
        )
        db.add(parent_user)
        db.flush()

        parent = ParentModel(
            id=generate_uuid(),
            user_id=parent_user.id,
            name=parent_name,
            email=email,
            phone_number=phone,
            nik=nik,
            occupation=PEKERJAAN_ORTU[(i - 1) % len(PEKERJAAN_ORTU)],
            income="Rp 5.000.000 - Rp 10.000.000",
        )
        if student:
            parent.students.append(student)

        db.add(parent)
        created += 1

    db.commit()
    print(f"  ✔ Orang Tua selesai. Dibuat baru: {created}")


def seed_pembimbing_pkl(db, hashed_pw: str, employees: list[EmployeeModel]) -> None:
    print(f"\n[4/4] Seeding {TOTAL_PEMBIMBING_PKL} Pembimbing PKL / IDUKA...")
    ensure_role(db, "pembimbing_iduka")
    created = 0

    for i in range(1, TOTAL_PEMBIMBING_PKL + 1):
        username = f"pkl{i:02d}"
        email = f"pkl{i:02d}@iduka.co.id"

        existing = (
            db.query(InternshipSupervisorModel)
            .filter(InternshipSupervisorModel.username == username)
            .first()
        )
        if existing:
            continue

        nama_iduka, pembimbing, bidang, alamat, telp, pimpinan, lat, lng = DATA_IDUKA[
            (i - 1) % len(DATA_IDUKA)
        ]
        guru = employees[i - 1] if i - 1 < len(employees) else None

        supervisor = InternshipSupervisorModel(
            id=generate_uuid(),
            username=username,
            email=email,
            password=hashed_pw,
            nama_iduka=nama_iduka,
            pembimbing_iduka=pembimbing,
            bidang_usaha=bidang,
            alamat=alamat,
            nomor_telepon=telp,
            nama_pimpinan=pimpinan,
            id_guru=guru.id if guru else None,
            nama_pembimbing_1=pembimbing,
            nama_pembimbing_2=f"{guru.first_name} {guru.last_name}" if guru else None,
            latitude=lat,
            longitude=lng,
            radius_meters=100,
            status=True,
        )
        db.add(supervisor)
        created += 1

    db.commit()
    print(f"  ✔ Pembimbing PKL selesai. Dibuat baru: {created}")


def run_user_seeder():
    print("=" * 64)
    print("  SMK Xaverius Palembang - User Seeder (Password: admin123)")
    print("=" * 64)

    Base.metadata.create_all(bind=engine)
    hashed_pw = hash_password(DEFAULT_PASSWORD)

    db = SessionLocal()
    try:
        employees = seed_guru(db, hashed_pw)
        students = seed_siswa(db, hashed_pw)
        seed_orang_tua(db, hashed_pw, students)
        seed_pembimbing_pkl(db, hashed_pw, employees)

        print("\n" + "=" * 64)
        print("  User Seeder selesai! Semua akun memakai password: admin123")
        print("  - Guru           : guru01  .. guru30   (NIY: GRU001 .. GRU030)")
        print("  - Siswa          : siswa01 .. siswa30  (NIS: 20260001 .. 20260030)")
        print("  - Orang Tua      : ortu01  .. ortu30   (terhubung ke siswa01 .. siswa30)")
        print("  - Pembimbing PKL : pkl01   .. pkl10    (IDUKA Palembang)")
        print("=" * 64)
    except Exception as e:
        db.rollback()
        print(f"\n[UserSeeder] ERROR: {e}")
        raise
    finally:
        db.close()


if __name__ == "__main__":
    run_user_seeder()
