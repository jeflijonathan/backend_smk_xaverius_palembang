"""
Full Master Seeder untuk SMK Xaverius Palembang.
Mengisi seluruh data utama aplikasi secara otomatis & aman dijalankan berkali-kali (idempotent):
  1.  Roles (13 role) + Admin ADM001 (role kurikulum)
  2.  Users: 30 Guru, 30 Siswa, 30 Orang Tua, 10 Pembimbing PKL/IDUKA (password semua: admin123)
  3.  Gelar Akademik (academic_titles)
  4.  Informasi Sekolah & Tahun Ajaran Aktif (school_informations)
  5.  Jurusan (majors)
  6.  Kelas + Detail Kelas + Penempatan 30 Siswa ke Kelas (classes, detail_kelas, class_student_association)
  7.  Kategori Mapel & Mata Pelajaran (category_subjects, school_subjects)
  8.  Guru Pengampu Mapel & Classroom (teacher_subjects, classrooms)
  9.  Pekan Efektif / Alokasi JP (effective_weeks)
  10. Kategori Jam & Slot Waktu Jadwal Senin-Jumat (category_schedule_times, schedule_times)
  11. Kategori Ekstra, Ekstrakurikuler, Pembina & Peserta (category_extras, extracurriculars, coaches, participants)
  12. Pengumuman Sekolah (announcement)
  13. Registrasi & Jadwal PKL Siswa Kelas XII (internship_registrations, internship_schedules)
  14. Tujuan Pembelajaran (tujuan_pembelajaran)

Cara menjalankan di VPS (Docker):
    docker exec -it presensi-app python full_seeder.py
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
from domains.employee.employee_model import (
    AcademicTitleModel,
    EmployeeModel,
    EmployeeDetailModel,
)
from domains.student.student_model import StudentModel
from domains.schoolInformation.school_information_model import SchoolInformationModel
from domains.major.major_model import MajorModel
from domains.classes.class_model import ClassModel, ClassDetailModel
from domains.categorySubject.category_subject_model import CategorySubjectModel
from domains.subject.subject_model import SchoolSubjectModel
from domains.teacherSubject.teacher_subject_model import TeacherSubjectModel
from domains.classroom.classroom_model import ClassRoomModel
from domains.effectiveWeek.effective_week_model import EffectiveWeekModel
from domains.schedule.schedule_model import (
    CategoryScheduleTimeModel,
    ScheduleTimeModel,
    CategoryExtraModel,
)
from domains.extracurricular.extracurricular_model import (
    ExtracurricularModel,
    ExtracurricularCoachModel,
    ExtracurricularParticipantModel,
)
from domains.announcement.announcement_model import (
    AnnouncementModel,
    AnnouncementUserLogModel,
)
from domains.internshipSupervisor.internship_supervisor_model import (
    InternshipSupervisorModel,
    InternshipRegistrationModel,
    InternshipScheduleModel,
)
from domains.learningObjective.learning_objective_model import LearningObjectiveModel

from seeder import seed_roles, seed_first_employee
from user_seeder import (
    DEFAULT_PASSWORD,
    ensure_role,
    seed_guru,
    seed_siswa,
    seed_orang_tua,
    seed_pembimbing_pkl,
)


def generate_uuid() -> str:
    return str(uuid.uuid4())


def assign_demo_extra_roles(db, employees: list[EmployeeModel], students: list[StudentModel]) -> None:
    print("\n[Extra Roles] Menambahkan role tambahan untuk demo semua menu...")
    # Pastikan ADM001 punya role kurikulum
    adm_emp = db.query(EmployeeModel).filter(EmployeeModel.niy == "ADM001").first()
    if adm_emp and adm_emp.user:
        r_kur = ensure_role(db, "kurikulum")
        if r_kur not in adm_emp.user.roles:
            adm_emp.user.roles.append(r_kur)

    role_map = [
        (0, "kepala_sekolah"),
        (1, "kurikulum"),
        (2, "kesiswaan"),
        (3, "kaprodi"),
        (4, "guru_piket"),
        (5, "pembimbing_konseling"),
        (6, "guru_pembimbing"),
        (7, "tu"),
    ]
    for idx, role_name in role_map:
        if idx < len(employees) and employees[idx].user:
            role = ensure_role(db, role_name)
            if role not in employees[idx].user.roles:
                employees[idx].user.roles.append(role)

    if students and students[0].user:
        r_pk = ensure_role(db, "pengurus_kelas")
        if r_pk not in students[0].user.roles:
            students[0].user.roles.append(r_pk)

    db.commit()
    print("  ✔ Role tambahan selesai (guru01=kepsek, guru02=kurikulum, guru03=kesiswaan, guru04=kaprodi, guru05=piket, guru06=bk, guru07=pembimbing, guru08=tu, siswa01=pengurus_kelas)")


def seed_academic_titles(db) -> None:
    print("\n[Master 1] Seeding Gelar Akademik...")
    titles = [
        ("Drs.", "depan", "Doktorandus", 1),
        ("Ir.", "depan", "Insinyur", 2),
        ("S.Pd", "belakang", "Sarjana Pendidikan", 1),
        ("S.Kom", "belakang", "Sarjana Komputer", 2),
        ("S.E", "belakang", "Sarjana Ekonomi", 3),
        ("M.Pd", "belakang", "Magister Pendidikan", 4),
        ("M.Kom", "belakang", "Magister Komputer", 5),
    ]
    created = 0
    for name, t_type, desc, order_idx in titles:
        if not db.query(AcademicTitleModel).filter(AcademicTitleModel.name == name).first():
            db.add(
                AcademicTitleModel(
                    id=generate_uuid(),
                    name=name,
                    type=t_type,
                    description=desc,
                    order_index=order_idx,
                )
            )
            created += 1
    db.commit()
    print(f"  ✔ Gelar Akademik selesai. Dibuat baru: {created}")


def seed_school_information(db, headmaster: EmployeeModel | None) -> SchoolInformationModel:
    print("\n[Master 2] Seeding Informasi Sekolah...")
    school = (
        db.query(SchoolInformationModel)
        .filter(SchoolInformationModel.name_school == "SMK Xaverius Palembang")
        .first()
    )
    if not school:
        school = SchoolInformationModel(
            id_school_information=generate_uuid(),
            name_school="SMK Xaverius Palembang",
            periode="2025/2026 Ganjil",
            NPSN="10603725",
            id_headmaster=headmaster.id if headmaster else None,
            alamat="Jl. Betawi Raya No. 1707, Lebung Gajah, Sematang Borang, Palembang",
            status=True,
            work_days=5,
            lesson_duration=45,
        )
        db.add(school)
        db.commit()
        print("  ✔ Dibuat: SMK Xaverius Palembang (2025/2026 Ganjil)")
    else:
        print("  - Skipped (sudah ada): SMK Xaverius Palembang")
    return school


def seed_majors(db) -> dict[str, MajorModel]:
    print("\n[Master 3] Seeding Jurusan...")
    major_names = [
        "Rekayasa Perangkat Lunak",
        "Teknik Komputer dan Jaringan",
        "Akuntansi dan Keuangan Lembaga",
        "Desain Komunikasi Visual",
    ]
    result: dict[str, MajorModel] = {}
    created = 0
    for name in major_names:
        m = db.query(MajorModel).filter(MajorModel.name == name).first()
        if not m:
            m = MajorModel(id_major=generate_uuid(), name=name, status=True)
            db.add(m)
            db.flush()
            created += 1
        result[name] = m
    db.commit()
    print(f"  ✔ Jurusan selesai. Dibuat baru: {created}, Total: {len(result)}")
    return result


def seed_classes(
    db,
    school: SchoolInformationModel,
    majors: dict[str, MajorModel],
    employees: list[EmployeeModel],
    students: list[StudentModel],
) -> list[ClassModel]:
    print("\n[Master 4] Seeding Kelas, Detail Kelas & Penempatan 30 Siswa...")
    class_specs = [
        ("X RPL 1", "X", "Rekayasa Perangkat Lunak", 1, 0),
        ("XI RPL 1", "XI", "Rekayasa Perangkat Lunak", 2, 1),
        ("XII RPL 1", "XII", "Rekayasa Perangkat Lunak", 2, 2),
        ("X TKJ 1", "X", "Teknik Komputer dan Jaringan", 1, 3),
        ("XI AKL 1", "XI", "Akuntansi dan Keuangan Lembaga", 3, 4),
        ("XII DKV 1", "XII", "Desain Komunikasi Visual", 3, 5),
    ]
    classes: list[ClassModel] = []
    created = 0

    for idx, (cname, tingkat, major_name, floor, guardian_idx) in enumerate(class_specs):
        cls = db.query(ClassModel).filter(ClassModel.name == cname).first()
        guardian = employees[guardian_idx] if guardian_idx < len(employees) else None
        if not cls:
            cls = ClassModel(
                id_class=generate_uuid(),
                id_major=majors[major_name].id_major,
                id_class_guardian=guardian.id if guardian else None,
                id_school_information=school.id_school_information,
                kelas=tingkat,
                name=cname,
                floor=floor,
                status=True,
            )
            db.add(cls)
            db.flush()
            created += 1

        # Pastikan detail_kelas ada
        detail = (
            db.query(ClassDetailModel)
            .filter(
                ClassDetailModel.id_class == cls.id_class,
                ClassDetailModel.id_school_information == school.id_school_information,
            )
            .first()
        )
        if not detail:
            db.add(
                ClassDetailModel(
                    id_detail_kelas=generate_uuid(),
                    id_class=cls.id_class,
                    id_class_guardian=guardian.id if guardian else None,
                    id_school_information=school.id_school_information,
                )
            )

        # Assign 5 siswa per kelas (total 30 siswa -> 6 kelas)
        chunk = students[idx * 5 : (idx + 1) * 5]
        for st in chunk:
            if st not in cls.students:
                cls.students.append(st)

        classes.append(cls)

    db.commit()
    print(f"  ✔ Kelas selesai. Dibuat baru: {created}, Total: {len(classes)} (masing-masing 5 siswa)")
    return classes


def seed_subjects_and_teachers(
    db,
    school: SchoolInformationModel,
    majors: dict[str, MajorModel],
    employees: list[EmployeeModel],
    classes: list[ClassModel],
) -> tuple[list[SchoolSubjectModel], list[TeacherSubjectModel]]:
    print("\n[Master 5] Seeding Kategori Mapel, Mata Pelajaran, Pengampu & Pekan Efektif...")
    cat_names = [
        "Muatan Umum",
        "Muatan Kejuruan",
        "Muatan Lokal",
    ]
    cats: dict[str, CategorySubjectModel] = {}
    for cname in cat_names:
        c = db.query(CategorySubjectModel).filter(CategorySubjectModel.name == cname).first()
        if not c:
            c = CategorySubjectModel(id_category_subject=generate_uuid(), name=cname, status=True)
            db.add(c)
            db.flush()
        cats[cname] = c

    subject_specs = [
        ("MTK", "Matematika", "Muatan Umum", None, "X", "E", 4, 0),
        ("BIN", "Bahasa Indonesia", "Muatan Umum", None, "X", "E", 4, 1),
        ("BIG", "Bahasa Inggris", "Muatan Umum", None, "X", "E", 4, 2),
        ("PAI", "Pendidikan Agama dan Budi Pekerti", "Muatan Umum", None, "X", "E", 3, 3),
        ("PKN", "Pendidikan Pancasila", "Muatan Umum", None, "X", "E", 2, 4),
        ("PJK", "PJOK", "Muatan Umum", None, "X", "E", 3, 5),
        ("PWB", "Pemrograman Web dan Perangkat Bergerak", "Muatan Kejuruan", "Rekayasa Perangkat Lunak", "XI", "F", 6, 6),
        ("BDT", "Basis Data", "Muatan Kejuruan", "Rekayasa Perangkat Lunak", "XI", "F", 4, 7),
        ("ASJ", "Administrasi Sistem Jaringan", "Muatan Kejuruan", "Teknik Komputer dan Jaringan", "X", "E", 6, 8),
        ("AKD", "Akuntansi Dasar", "Muatan Kejuruan", "Akuntansi dan Keuangan Lembaga", "XI", "F", 6, 9),
        ("DKV", "Desain Grafis Percetakan", "Muatan Kejuruan", "Desain Komunikasi Visual", "XII", "F", 6, 10),
        ("MLK", "Bahasa Daerah Sumatera Selatan", "Muatan Lokal", None, "X", "E", 2, 11),
    ]

    subjects: list[SchoolSubjectModel] = []
    teacher_subjects: list[TeacherSubjectModel] = []
    created_subj = 0

    for code, sname, cat_name, major_name, kelas_lvl, fase, jp, emp_idx in subject_specs:
        subj = db.query(SchoolSubjectModel).filter(SchoolSubjectModel.code_subject == code).first()
        if not subj:
            subj = SchoolSubjectModel(
                id_subject=generate_uuid(),
                id_category_subject=cats[cat_name].id_category_subject,
                id_major=majors[major_name].id_major if major_name else None,
                code_subject=code,
                name=sname,
                kelas=kelas_lvl,
                fase=fase,
                status=True,
            )
            db.add(subj)
            db.flush()
            created_subj += 1
        subjects.append(subj)

        # EffectiveWeek
        ew = (
            db.query(EffectiveWeekModel)
            .filter(
                EffectiveWeekModel.id_subject == subj.id_subject,
                EffectiveWeekModel.id_school_information == school.id_school_information,
            )
            .first()
        )
        if not ew:
            db.add(
                EffectiveWeekModel(
                    id_effective_week=generate_uuid(),
                    id_subject=subj.id_subject,
                    id_school_information=school.id_school_information,
                    id_major=subj.id_major,
                    Alokasi_Intrakurikuler=jp * 18,
                    Alokasi_Kokurikuler=18,
                )
            )

        # TeacherSubject
        teacher = employees[emp_idx] if emp_idx < len(employees) else employees[0]
        ts = (
            db.query(TeacherSubjectModel)
            .filter(
                TeacherSubjectModel.id_subject == subj.id_subject,
                TeacherSubjectModel.id_teacher == teacher.id,
            )
            .first()
        )
        if not ts:
            ts = TeacherSubjectModel(
                id_teacher_subject=generate_uuid(),
                id_category_subject=cats[cat_name].id_category_subject,
                id_subject=subj.id_subject,
                id_teacher=teacher.id,
                jp_amount=jp,
                status=True,
            )
            db.add(ts)
            db.flush()
        teacher_subjects.append(ts)

        # Hubungkan ke ClassRoomModel (kelas yang relevan)
        for cls in classes:
            if subj.id_major is None or cls.id_major == subj.id_major:
                exists_cr = (
                    db.query(ClassRoomModel)
                    .filter(
                        ClassRoomModel.id_teacher_subject == ts.id_teacher_subject,
                        ClassRoomModel.id_class == cls.id_class,
                        ClassRoomModel.id_school_information == school.id_school_information,
                    )
                    .first()
                )
                if not exists_cr:
                    db.add(
                        ClassRoomModel(
                            id_class_room=generate_uuid(),
                            id_teacher_subject=ts.id_teacher_subject,
                            id_class=cls.id_class,
                            id_school_information=school.id_school_information,
                            status=True,
                        )
                    )

    db.commit()
    print(f"  ✔ Mapel selesai. Dibuat baru: {created_subj}, Total: {len(subjects)} (+ Pengampu, Classroom, Pekan Efektif)")
    return subjects, teacher_subjects


def seed_schedule_times(db) -> None:
    print("\n[Master 6] Seeding Kategori Jam & Slot Waktu Jadwal (Senin-Jumat)...")
    cat_names = ["Pelajaran Reguler", "Istirahat", "Upacara / Pembiasaan"]
    cats: dict[str, CategoryScheduleTimeModel] = {}
    for cname in cat_names:
        c = db.query(CategoryScheduleTimeModel).filter(CategoryScheduleTimeModel.name == cname).first()
        if not c:
            c = CategoryScheduleTimeModel(
                id_category_schendule_time=generate_uuid(),
                name=cname,
                status=True,
            )
            db.add(c)
            db.flush()
        cats[cname] = c

    slots = [
        ("07:00", "07:45", "Pelajaran Reguler"),
        ("07:45", "08:30", "Pelajaran Reguler"),
        ("08:30", "09:15", "Pelajaran Reguler"),
        ("09:15", "09:30", "Istirahat"),
        ("09:30", "10:15", "Pelajaran Reguler"),
        ("10:15", "11:00", "Pelajaran Reguler"),
        ("11:00", "11:45", "Pelajaran Reguler"),
        ("11:45", "12:15", "Istirahat"),
        ("12:15", "13:00", "Pelajaran Reguler"),
        ("13:00", "13:45", "Pelajaran Reguler"),
    ]
    days = ["Senin", "Selasa", "Rabu", "Kamis", "Jumat"]
    created = 0
    for day in days:
        for start, end, cat_label in slots:
            cat_use = "Upacara / Pembiasaan" if (day == "Senin" and start == "07:00") else cat_label
            exists = (
                db.query(ScheduleTimeModel)
                .filter(
                    ScheduleTimeModel.hari == day,
                    ScheduleTimeModel.jam_awal == start,
                    ScheduleTimeModel.jam_akhir == end,
                )
                .first()
            )
            if not exists:
                db.add(
                    ScheduleTimeModel(
                        id_schendule_time=generate_uuid(),
                        hari=day,
                        jam_awal=start,
                        jam_akhir=end,
                        id_category_schendule_time=cats[cat_use].id_category_schendule_time,
                    )
                )
                created += 1
    db.commit()
    print(f"  ✔ Slot Waktu selesai. Dibuat baru: {created}")


def seed_extracurriculars(
    db,
    school: SchoolInformationModel,
    employees: list[EmployeeModel],
    students: list[StudentModel],
) -> None:
    print("\n[Master 7] Seeding Kategori Ekstra, Ekstrakurikuler, Pembina & Peserta...")
    cat_specs = [
        ("Olahraga", "Kegiatan olahraga dan kebugaran jasmani"),
        ("Seni & Budaya", "Pengembangan bakat seni, musik, dan tari"),
        ("Teknologi & Sains", "Pengembangan kompetensi IT, robotika, dan sains"),
        ("Kepemimpinan", "Pengembangan karakter, kedisiplinan, dan organisasi"),
    ]
    cats: dict[str, CategoryExtraModel] = {}
    for cname, desc in cat_specs:
        c = db.query(CategoryExtraModel).filter(CategoryExtraModel.name == cname).first()
        if not c:
            c = CategoryExtraModel(
                id_category_extra=generate_uuid(),
                name=cname,
                description=desc,
                status=True,
            )
            db.add(c)
            db.flush()
        cats[cname] = c

    ekstra_specs = [
        ("Basket", "Olahraga", 12, "Latihan rutin basket putra & putri"),
        ("Futsal", "Olahraga", 13, "Latihan teknik dan pertandingan futsal"),
        ("Paduan Suara", "Seni & Budaya", 14, "Ekstrakurikuler vokal dan paduan suara sekolah"),
        ("Coding Club", "Teknologi & Sains", 15, "Belajar web, mobile, dan persiapan LKS"),
        ("Pramuka", "Kepemimpinan", 16, "Kegiatan kepramukaan wajib & penggalang"),
        ("Paskibra", "Kepemimpinan", 17, "Pasukan pengibar bendera SMK Xaverius"),
    ]
    created = 0
    for idx, (ename, cat_name, coach_idx, desc) in enumerate(ekstra_specs):
        eks = (
            db.query(ExtracurricularModel)
            .filter(
                ExtracurricularModel.nama_ekstra == ename,
                ExtracurricularModel.id_school_information == school.id_school_information,
            )
            .first()
        )
        if not eks:
            eks = ExtracurricularModel(
                id_extracurricular=generate_uuid(),
                nama_ekstra=ename,
                id_category_extra=cats[cat_name].id_category_extra,
                id_school_information=school.id_school_information,
                semester="ganjil",
                kuota=40,
                deskripsi=desc,
                status="aktif",
            )
            db.add(eks)
            db.flush()
            created += 1

        coach = employees[coach_idx] if coach_idx < len(employees) else employees[0]
        if not (
            db.query(ExtracurricularCoachModel)
            .filter(
                ExtracurricularCoachModel.id_extracurricular == eks.id_extracurricular,
                ExtracurricularCoachModel.id_employee == coach.id,
            )
            .first()
        ):
            db.add(
                ExtracurricularCoachModel(
                    id=generate_uuid(),
                    id_extracurricular=eks.id_extracurricular,
                    id_employee=coach.id,
                )
            )

        # Daftarkan 5 siswa per ekstra
        for st in students[idx * 5 : (idx + 1) * 5]:
            if not (
                db.query(ExtracurricularParticipantModel)
                .filter(
                    ExtracurricularParticipantModel.id_extracurricular == eks.id_extracurricular,
                    ExtracurricularParticipantModel.id_student == st.id,
                )
                .first()
            ):
                db.add(
                    ExtracurricularParticipantModel(
                        id=generate_uuid(),
                        id_extracurricular=eks.id_extracurricular,
                        id_student=st.id,
                    )
                )

    db.commit()
    print(f"  ✔ Ekstrakurikuler selesai. Dibuat baru: {created} (lengkap dengan pembina & peserta)")


def seed_announcements(db) -> None:
    print("\n[Master 8] Seeding Pengumuman Sekolah...")
    admin_user = db.query(UserModel).filter(UserModel.username == "admin").first()
    items = [
        (
            "Selamat Datang di Sistem Smart School SMK Xaverius Palembang",
            "Seluruh guru, siswa, dan orang tua diharapkan melengkapi foto profil untuk mendukung presensi berbasis verifikasi wajah.",
        ),
        (
            "Jadwal Pelaksanaan PKL Semester Ganjil 2025/2026",
            "Siswa kelas XII wajib melakukan presensi harian dan mengisi logbook PKL melalui portal siswa setiap hari kerja.",
        ),
        (
            "Pendaftaran Ekstrakurikuler Tahun Ajaran 2025/2026",
            "Kegiatan ekstrakurikuler dilaksanakan setiap hari Jumat pukul 14.00 - 16.00 WIB sesuai bidang pilihan masing-masing.",
        ),
    ]
    created = 0
    for title, desc in items:
        if not db.query(AnnouncementModel).filter(AnnouncementModel.title == title).first():
            ann = AnnouncementModel(
                id_announcement=generate_uuid(),
                title=title,
                description=desc,
                status=1,  # Published
            )
            db.add(ann)
            db.flush()
            if admin_user:
                db.add(
                    AnnouncementUserLogModel(
                        id_log=generate_uuid(),
                        id_announcement=ann.id_announcement,
                        id_user=admin_user.id,
                        action="created",
                    )
                )
            created += 1
    db.commit()
    print(f"  ✔ Pengumuman selesai. Dibuat baru: {created}")


def seed_internship_registrations_and_schedules(
    db,
    school: SchoolInformationModel,
    students: list[StudentModel],
) -> None:
    print("\n[Master 9] Seeding Jadwal & Registrasi PKL Siswa Kelas XII...")
    supervisors = db.query(InternshipSupervisorModel).order_by(InternshipSupervisorModel.username.asc()).all()
    if not supervisors:
        print("  - Tidak ada data pembimbing PKL, dilewati.")
        return

    days_spec = [
        ("Senin", 1, False, "08:00", "12:00 - 13:00", "16:30"),
        ("Selasa", 2, False, "08:00", "12:00 - 13:00", "16:30"),
        ("Rabu", 3, False, "08:00", "12:00 - 13:00", "16:30"),
        ("Kamis", 4, False, "08:00", "12:00 - 13:00", "16:30"),
        ("Jumat", 5, False, "08:00", "11:30 - 13:30", "16:30"),
        ("Sabtu", 6, True, None, None, None),
        ("Minggu", 7, True, None, None, None),
    ]
    created_sched = 0
    for sup in supervisors:
        for d_name, d_order, is_hol, j_in, j_brk, j_out in days_spec:
            exists = (
                db.query(InternshipScheduleModel)
                .filter(
                    InternshipScheduleModel.id_internship_supervisor == sup.id,
                    InternshipScheduleModel.day_of_week == d_name,
                )
                .first()
            )
            if not exists:
                db.add(
                    InternshipScheduleModel(
                        id=generate_uuid(),
                        id_internship_supervisor=sup.id,
                        day_of_week=d_name,
                        day_order=d_order,
                        is_holiday=is_hol,
                        jam_masuk=j_in,
                        jam_istirahat=j_brk,
                        jam_pulang=j_out,
                    )
                )
                created_sched += 1

    # Daftarkan 10 siswa kelas XII (siswa11..15 & siswa26..30) ke 10 IDUKA
    xii_students = students[10:15] + students[25:30]
    created_reg = 0
    for idx, st in enumerate(xii_students):
        sup = supervisors[idx % len(supervisors)]
        exists = (
            db.query(InternshipRegistrationModel)
            .filter(
                InternshipRegistrationModel.id_student == st.id,
                InternshipRegistrationModel.id_school_information == school.id_school_information,
            )
            .first()
        )
        if not exists:
            db.add(
                InternshipRegistrationModel(
                    id=generate_uuid(),
                    id_student=st.id,
                    id_internship_supervisor=sup.id,
                    id_school_information=school.id_school_information,
                    start_date=date(2025, 7, 14),
                    end_date=date(2026, 12, 31),
                    pembimbing_iduka=sup.pembimbing_iduka,
                    id_guru=sup.id_guru,
                    status="Aktif",
                    notes="Peserta PKL Semester Ganjil 2025/2026",
                )
            )
            created_reg += 1

    db.commit()
    print(f"  ✔ PKL selesai. Jadwal dibuat: {created_sched}, Registrasi siswa XII dibuat: {created_reg}")


def seed_learning_objectives(
    db,
    school: SchoolInformationModel,
    subjects: list[SchoolSubjectModel],
    classes: list[ClassModel],
    employees: list[EmployeeModel],
) -> None:
    print("\n[Master 10] Seeding Contoh Tujuan Pembelajaran (TP)...")
    if not subjects or not classes or not employees:
        return

    tp_specs = [
        ("Memahami konsep aljabar dan persamaan linear dua variabel", "FORMATIF", "Aljabar", 0, 0, 0),
        ("Menyelesaikan soal matriks dan determinan ordo 2x2", "SUMATIF_LM", "Matriks", 0, 0, 0),
        ("Membangun halaman web responsif dengan HTML5 dan CSS3", "FORMATIF", "Frontend Dasar", 6, 1, 6),
        ("Mengintegrasikan REST API pada aplikasi web modern", "SUMATIF_LM", "Integrasi API", 6, 1, 6),
    ]
    created = 0
    for idx, (tp_name, cat, lm, subj_idx, cls_idx, emp_idx) in enumerate(tp_specs, start=1):
        if subj_idx >= len(subjects) or cls_idx >= len(classes) or emp_idx >= len(employees):
            continue
        exists = (
            db.query(LearningObjectiveModel)
            .filter(
                LearningObjectiveModel.name == tp_name,
                LearningObjectiveModel.id_school_information == school.id_school_information,
            )
            .first()
        )
        if not exists:
            db.add(
                LearningObjectiveModel(
                    id=generate_uuid(),
                    name=tp_name,
                    category=cat,
                    lingkup_materi=lm,
                    id_mapel=subjects[subj_idx].id_subject,
                    id_class=classes[cls_idx].id_class,
                    id_guru=employees[emp_idx].id,
                    id_school_information=school.id_school_information,
                    has_sub_assessment=False,
                    is_optional=False,
                    sort_order=idx,
                    status=True,
                )
            )
            created += 1
    db.commit()
    print(f"  ✔ Tujuan Pembelajaran selesai. Dibuat baru: {created}")


def run_full_seeder():
    print("=" * 68)
    print("  SMK Xaverius Palembang - FULL MASTER SEEDER")
    print("=" * 68)

    Base.metadata.create_all(bind=engine)
    hashed_pw = hash_password(DEFAULT_PASSWORD)

    db = SessionLocal()
    try:
        seed_roles(db)
        seed_first_employee(db)
        employees = seed_guru(db, hashed_pw)
        students = seed_siswa(db, hashed_pw)
        seed_orang_tua(db, hashed_pw, students)
        seed_pembimbing_pkl(db, hashed_pw, employees)
        assign_demo_extra_roles(db, employees, students)

        seed_academic_titles(db)
        school = seed_school_information(db, employees[0] if employees else None)
        majors = seed_majors(db)
        classes = seed_classes(db, school, majors, employees, students)
        subjects, _ = seed_subjects_and_teachers(db, school, majors, employees, classes)
        seed_schedule_times(db)
        seed_extracurriculars(db, school, employees, students)
        seed_announcements(db)
        seed_internship_registrations_and_schedules(db, school, students)
        seed_learning_objectives(db, school, subjects, classes, employees)

        print("\n" + "=" * 68)
        print("  FULL SEEDER SELESAI! ✔")
        print("  Semua akun menggunakan password: admin123")
        print("  - Admin          : admin    (NIY: ADM001, role: kurikulum)")
        print("  - Guru (30)      : guru01..guru30 (guru01=kepsek, guru02=kurikulum,")
        print("                     guru03=kesiswaan, guru04=kaprodi, guru05=piket,")
        print("                     guru06=bk, guru07=pembimbing, guru08=tu)")
        print("  - Siswa (30)     : siswa01..siswa30 (terbagi di 6 kelas)")
        print("  - Orang Tua (30) : ortu01..ortu30 (terhubung ke siswa01..siswa30)")
        print("  - Pembimbing PKL : pkl01..pkl10 (lengkap jadwal & 10 siswa XII)")
        print("=" * 68)
    except Exception as e:
        db.rollback()
        print(f"\n[FullSeeder] ERROR: {e}")
        raise
    finally:
        db.close()


if __name__ == "__main__":
    run_full_seeder()
