import calendar as py_calendar
from datetime import datetime, date as date_type
from typing import Dict, Any, List, Optional
from sqlalchemy.orm import Session
from domains.dailyAttendance.daily_attendance_model import DailyStudentAttendanceModel
from domains.dailyAttendance.daily_attendance_repository import DailyAttendanceRepository
from domains.dailyAttendance.dto.daily_attendance_dto import BatchDailyAttendanceCreateDto
from domains.attendance.attendance_service import AttendanceService, DAY_NAMES_ID
from domains.classes.class_model import ClassModel, class_student_association
from domains.student.student_model import StudentModel
from domains.employee.employee_model import EmployeeModel
from domains.schoolInformation.school_information_model import SchoolInformationModel


PIKET_AND_STAFF_ROLES = {
    "guru_piket",
    "wali_kelas",
    "walikelas",
    "kurikulum",
    "kesiswaan",
    "kepala_sekolah",
    "admin",
    "superadmin",
    "tu",
}


class DailyAttendanceService:
    def __init__(self):
        self.repository = DailyAttendanceRepository()
        self.attendance_helper = AttendanceService()

    def _ensure_table(self, db: Session) -> None:
        try:
            DailyStudentAttendanceModel.__table__.create(bind=db.get_bind(), checkfirst=True)
        except Exception:
            pass

    def _get_user_roles(self, user_payload: Optional[Dict[str, Any]]) -> List[str]:
        if not user_payload:
            return []
        roles = [str(r).strip().lower() for r in (user_payload.get("roles") or []) if r]
        active = str(user_payload.get("active_role") or "").strip().lower()
        if active and active not in roles:
            roles.append(active)
        return roles

    def _is_piket_or_staff(self, user_payload: Optional[Dict[str, Any]]) -> bool:
        roles = set(self._get_user_roles(user_payload))
        return bool(roles & PIKET_AND_STAFF_ROLES)

    def _is_pengurus_kelas(self, user_payload: Optional[Dict[str, Any]]) -> bool:
        roles = set(self._get_user_roles(user_payload))
        return "pengurus_kelas" in roles

    def _get_actor_display_name(self, db: Session, user_payload: Optional[Dict[str, Any]]) -> str:
        if not user_payload:
            return "Pengguna"
        user_id = user_payload.get("user_id")
        if user_id:
            emp = db.query(EmployeeModel).filter(EmployeeModel.user_id == user_id).first()
            if emp:
                return emp.formatted_name or f"{emp.first_name} {emp.last_name or ''}".strip()
            stu = db.query(StudentModel).filter(StudentModel.user_id == user_id).first()
            if stu:
                return f"{stu.first_name} {stu.last_name or ''}".strip()
        return user_payload.get("email") or user_payload.get("identifier") or "Pengguna"

    def _get_accessible_classes(
        self,
        db: Session,
        id_school_information: str,
        user_payload: Optional[Dict[str, Any]],
    ) -> List[ClassModel]:
        is_staff = self._is_piket_or_staff(user_payload)
        if is_staff:
            classes = (
                db.query(ClassModel)
                .filter(ClassModel.deleted_at.is_(None))
                .order_by(ClassModel.name.asc())
                .all()
            )
            return classes

        if self._is_pengurus_kelas(user_payload):
            user_id = user_payload.get("user_id") if user_payload else None
            identifier = user_payload.get("identifier") if user_payload else None
            student = (
                db.query(StudentModel)
                .filter(
                    (StudentModel.user_id == user_id) | (StudentModel.nis == identifier),
                    StudentModel.deleted_at.is_(None),
                )
                .first()
            )
            if not student:
                return []
            classes = (
                db.query(ClassModel)
                .join(
                    class_student_association,
                    ClassModel.id == class_student_association.c.id_class,
                )
                .filter(
                    class_student_association.c.id_student == student.id,
                    ClassModel.deleted_at.is_(None),
                )
                .order_by(ClassModel.name.asc())
                .all()
            )
            # Prioritaskan kelas pada tahun ajaran terpilih
            classes.sort(
                key=lambda c: (0 if getattr(c, "id_school_information", None) == id_school_information else 1, c.name)
            )
            return classes

        return []

    def _verify_class_access(
        self,
        db: Session,
        id_school_information: str,
        id_class: str,
        user_payload: Optional[Dict[str, Any]],
    ) -> bool:
        if self._is_piket_or_staff(user_payload):
            return True
        if self._is_pengurus_kelas(user_payload):
            accessible = self._get_accessible_classes(db, id_school_information, user_payload)
            return any(c.id == id_class for c in accessible)
        return False

    def get_daily_meetings_and_classes(
        self,
        db: Session,
        id_school_information: str,
        id_class: Optional[str] = None,
        user_payload: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """Ambil daftar kelas & seluruh pertemuan harian berdasarkan Kalender Akademik beserta ringkasan S/I/A."""
        self._ensure_table(db)
        classes = self._get_accessible_classes(db, id_school_information, user_payload)
        accessible_classes = [{"id_class": c.id, "name": c.name} for c in classes]

        effective_class_id = id_class
        if effective_class_id and not any(c.id == effective_class_id for c in classes):
            effective_class_id = classes[0].id if classes else None
        elif not effective_class_id and classes:
            effective_class_id = classes[0].id

        effective_dates, has_calendar = self.attendance_helper._get_effective_dates_for_year(
            db, id_school_information
        )

        school_info = (
            db.query(SchoolInformationModel)
            .filter(SchoolInformationModel.id_school_information == id_school_information)
            .first()
        )

        # Ambil seluruh record presensi buku induk untuk kelas terpilih sekaligus
        records_by_date: Dict[str, List[DailyStudentAttendanceModel]] = {}
        student_name_map: Dict[str, str] = {}
        total_students = 0

        if effective_class_id:
            class_students = self.repository.get_students_by_class_id(db, effective_class_id)
            total_students = len(class_students)
            for st in class_students:
                student_name_map[st.id] = f"{st.first_name} {st.last_name or ''}".strip()

            all_records = self.repository.get_all_class_daily_attendances(
                db, id_school_information, effective_class_id
            )
            for r in all_records:
                d_str = r.date.strftime("%Y-%m-%d")
                records_by_date.setdefault(d_str, []).append(r)

        meetings: List[Dict[str, Any]] = []
        for idx, (cur_d, sem_label) in enumerate(effective_dates, start=1):
            d_str = cur_d.strftime("%Y-%m-%d")
            day_name = DAY_NAMES_ID[cur_d.weekday()]
            day_records = records_by_date.get(d_str, [])

            hadir_count = 0
            sakit_count = 0
            izin_count = 0
            alpa_count = 0
            absent_students: List[Dict[str, Any]] = []

            for r in day_records:
                st_code = (r.status or "HADIR").upper()
                if st_code == "HADIR":
                    hadir_count += 1
                elif st_code == "SAKIT":
                    sakit_count += 1
                    absent_students.append({
                        "id_student": r.id_student,
                        "name": student_name_map.get(r.id_student, "-"),
                        "status": "SAKIT",
                        "notes": r.notes or "",
                    })
                elif st_code == "IZIN":
                    izin_count += 1
                    absent_students.append({
                        "id_student": r.id_student,
                        "name": student_name_map.get(r.id_student, "-"),
                        "status": "IZIN",
                        "notes": r.notes or "",
                    })
                elif st_code == "ALPA":
                    alpa_count += 1
                    absent_students.append({
                        "id_student": r.id_student,
                        "name": student_name_map.get(r.id_student, "-"),
                        "status": "ALPA",
                        "notes": r.notes or "",
                    })

            absent_students.sort(key=lambda x: x["name"])
            last_actor = day_records[0].updated_by_name or day_records[0].recorded_by_name if day_records else None

            meetings.append({
                "pertemuan_ke": idx,
                "date": d_str,
                "day": day_name,
                "semester": sem_label,
                "is_recorded": len(day_records) > 0,
                "recorded_count": len(day_records),
                "total_students": total_students,
                "hadir_count": hadir_count,
                "sakit_count": sakit_count,
                "izin_count": izin_count,
                "alpa_count": alpa_count,
                "is_nihil": len(day_records) > 0 and len(absent_students) == 0,
                "absent_students": absent_students,
                "last_updated_by": last_actor,
            })

        return {
            "has_calendar": has_calendar,
            "periode": school_info.periode if school_info else "",
            "is_piket_or_staff": self._is_piket_or_staff(user_payload),
            "is_pengurus_kelas": self._is_pengurus_kelas(user_payload),
            "classes": accessible_classes,
            "selected_class_id": effective_class_id,
            "meetings": meetings,
        }

    def get_daily_sheet(
        self,
        db: Session,
        id_school_information: str,
        id_class: str,
        date_str: str,
        user_payload: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """Ambil daftar siswa kelas pada tanggal tertentu untuk penginputan/edit Buku Induk."""
        self._ensure_table(db)
        if not self._verify_class_access(db, id_school_information, id_class, user_payload):
            raise ValueError("Akses ditolak: Anda tidak memiliki hak akses buku induk untuk kelas ini.")

        holiday_info = self.attendance_helper.check_holiday(db, id_school_information, date_str)
        if holiday_info["is_holiday"]:
            return {
                "is_holiday": True,
                "holiday_reason": holiday_info["reason"],
                "date": date_str,
                "day": holiday_info["day_name"],
                "students": [],
                "recap": {"HADIR": 0, "SAKIT": 0, "IZIN": 0, "ALPA": 0, "TOTAL": 0},
            }

        date_obj = datetime.strptime(date_str, "%Y-%m-%d").date()
        student_models = self.repository.get_students_by_class_id(db, id_class)
        existing_records = self.repository.get_daily_attendances(
            db, id_school_information, id_class, date_obj
        )
        rec_map = {r.id_student: r for r in existing_records}

        recap = {"HADIR": 0, "SAKIT": 0, "IZIN": 0, "ALPA": 0, "TOTAL": len(student_models)}
        students_data = []

        for st in student_models:
            rec = rec_map.get(st.id)
            status_val = rec.status.upper() if rec and rec.status else "HADIR"
            if status_val in recap:
                recap[status_val] += 1
            students_data.append({
                "id_student": st.id,
                "nis": st.nis,
                "nisn": st.nisn,
                "name": f"{st.first_name} {st.last_name or ''}".strip(),
                "gender": st.gender,
                "profile_url": st.profile_url,
                "status": status_val,
                "notes": rec.notes if rec else "",
                "attendance_id": rec.id_daily_attendance if rec else None,
            })

        return {
            "is_holiday": False,
            "holiday_reason": None,
            "date": date_str,
            "day": holiday_info["day_name"],
            "is_recorded": len(existing_records) > 0,
            "recorded_by_name": existing_records[0].recorded_by_name if existing_records else None,
            "updated_by_name": existing_records[0].updated_by_name if existing_records else None,
            "students": students_data,
            "recap": recap,
        }

    def save_batch_daily_attendance(
        self,
        db: Session,
        payload: BatchDailyAttendanceCreateDto,
        user_payload: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """Simpan atau edit Buku Induk Kehadiran Harian oleh Pengurus Kelas atau Guru Piket."""
        self._ensure_table(db)
        if not self._verify_class_access(db, payload.id_school_information, payload.id_class, user_payload):
            raise ValueError(
                "Akses ditolak: Hanya pengurus kelas terkait atau guru piket yang dapat mengisi/mengedit buku induk kelas ini."
            )

        holiday_info = self.attendance_helper.check_holiday(
            db, payload.id_school_information, payload.date
        )
        if holiday_info["is_holiday"]:
            raise ValueError(
                f"Pengisian ditolak: Tanggal {payload.date} adalah hari libur ({holiday_info['reason']})."
            )

        actor_user_id = user_payload.get("user_id") if user_payload else None
        actor_name = self._get_actor_display_name(db, user_payload)
        saved = self.repository.save_batch_daily_attendance(
            db, payload, actor_user_id=actor_user_id, actor_name=actor_name
        )

        return {
            "saved_count": len(saved),
            "date": payload.date,
            "id_class": payload.id_class,
            "updated_by_name": actor_name,
        }

    def get_monthly_ledger(
        self,
        db: Session,
        id_school_information: str,
        id_class: str,
        year: int,
        month: int,
        user_payload: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """Ambil data Buku Induk Kehadiran Bulanan (tanggal 1..31) seperti buku absen fisik."""
        self._ensure_table(db)
        if not self._verify_class_access(db, id_school_information, id_class, user_payload):
            raise ValueError("Akses ditolak untuk kelas ini.")

        _, max_days = py_calendar.monthrange(year, month)
        start_date = date_type(year, month, 1)
        end_date = date_type(year, month, max_days)

        effective_dates, _ = self.attendance_helper._get_effective_dates_for_year(
            db, id_school_information
        )
        effective_day_nums = {
            d.day for (d, _) in effective_dates if d.year == year and d.month == month
        }

        students = self.repository.get_students_by_class_id(db, id_class)
        records = self.repository.get_daily_attendances_in_range(
            db, id_school_information, id_class, start_date, end_date
        )

        rec_map: Dict[tuple, DailyStudentAttendanceModel] = {}
        for r in records:
            rec_map[(r.id_student, r.date.day)] = r

        rows = []
        for idx, st in enumerate(students, start=1):
            day_statuses: Dict[str, Optional[str]] = {}
            s_cnt = 0
            i_cnt = 0
            a_cnt = 0
            notes_list: List[str] = []

            for d_num in range(1, max_days + 1):
                rec = rec_map.get((st.id, d_num))
                if rec:
                    code = (rec.status or "HADIR").upper()
                    day_statuses[str(d_num)] = code
                    if code == "SAKIT":
                        s_cnt += 1
                    elif code == "IZIN":
                        i_cnt += 1
                    elif code == "ALPA":
                        a_cnt += 1
                    if rec.notes and code != "HADIR":
                        notes_list.append(f"Tgl {d_num}: {rec.notes}")
                else:
                    day_statuses[str(d_num)] = None

            gender_raw = (st.gender or "").strip().upper()
            gender_short = "L" if gender_raw.startswith("L") or gender_raw == "MALE" else (
                "P" if gender_raw.startswith("P") or gender_raw == "FEMALE" else "-"
            )

            rows.append({
                "no": idx,
                "id_student": st.id,
                "nis": st.nis or "-",
                "name": f"{st.first_name} {st.last_name or ''}".strip(),
                "gender": gender_short,
                "days": day_statuses,
                "sakit": s_cnt,
                "izin": i_cnt,
                "alpa": a_cnt,
                "total_absent": s_cnt + i_cnt + a_cnt,
                "ket": "; ".join(notes_list),
            })

        return {
            "year": year,
            "month": month,
            "days_in_month": max_days,
            "effective_days": sorted(effective_day_nums),
            "rows": rows,
        }
