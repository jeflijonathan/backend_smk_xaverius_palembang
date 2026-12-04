import calendar as py_calendar
import os
import re
import shutil
from datetime import datetime, date as date_type, timedelta
from typing import Dict, Any, List, Optional
from sqlalchemy import or_, and_
from sqlalchemy.orm import Session
from domains.dailyAttendance.daily_attendance_model import (
    DailyStudentAttendanceModel,
    LetterTypeModel,
    LeaveLetterModel,
)
from domains.dailyAttendance.daily_attendance_repository import DailyAttendanceRepository
from domains.dailyAttendance.dto.daily_attendance_dto import (
    BatchDailyAttendanceCreateDto,
    LetterTypeCreateDto,
    LeaveLetterCreateDto,
    LeaveLetterVerifyDto,
    LeaveLetterUpdateDto,
)
from domains.attendance.attendance_model import StudentAttendanceModel
from domains.attendance.attendance_service import AttendanceService, DAY_NAMES_ID
from domains.classes.class_model import ClassModel, ClassDetailModel, class_student_association
from domains.student.student_model import StudentModel
from domains.employee.employee_model import EmployeeModel
from domains.uploadFile.upload_file_model import UploadFileModel
from domains.schoolInformation.school_information_model import SchoolInformationModel


ALL_CLASSES_STAFF_ROLES = {
    "guru_piket",
    "kurikulum",
    "kesiswaan",
    "kepala_sekolah",
    "admin",
    "superadmin",
    "tu",
}

WALI_KELAS_ROLES = {"wali_kelas", "walikelas"}

PIKET_AND_STAFF_ROLES = ALL_CLASSES_STAFF_ROLES | WALI_KELAS_ROLES


class DailyAttendanceService:
    def __init__(self):
        self.repository = DailyAttendanceRepository()
        self.attendance_helper = AttendanceService()

    def _ensure_table(self, db: Session) -> None:
        try:
            DailyStudentAttendanceModel.__table__.create(bind=db.get_bind(), checkfirst=True)
            LetterTypeModel.__table__.create(bind=db.get_bind(), checkfirst=True)
            LeaveLetterModel.__table__.create(bind=db.get_bind(), checkfirst=True)
            # Seed jenis surat default jika masih kosong
            if db.query(LetterTypeModel).count() == 0:
                defaults = [
                    LetterTypeModel(name="Sakit", attendance_status="SAKIT", is_active=True),
                    LetterTypeModel(name="Izin", attendance_status="IZIN", is_active=True),
                    LetterTypeModel(name="Lomba", attendance_status="IZIN", is_active=True),
                ]
                db.add_all(defaults)
                db.commit()
        except Exception:
            pass

    def _get_user_roles(self, user_payload: Optional[Dict[str, Any]]) -> List[str]:
        if not user_payload:
            return []
        active = str(user_payload.get("active_role") or "").strip().lower()
        if active:
            return [active]
        return [str(r).strip().lower() for r in (user_payload.get("roles") or []) if r]

    def _has_all_classes_access(self, user_payload: Optional[Dict[str, Any]]) -> bool:
        roles = set(self._get_user_roles(user_payload))
        return bool(roles & ALL_CLASSES_STAFF_ROLES)

    def _is_wali_kelas_only(self, user_payload: Optional[Dict[str, Any]]) -> bool:
        roles = set(self._get_user_roles(user_payload))
        return bool(roles & WALI_KELAS_ROLES) and not bool(roles & ALL_CLASSES_STAFF_ROLES)

    def _is_piket_or_staff(self, user_payload: Optional[Dict[str, Any]]) -> bool:
        roles = set(self._get_user_roles(user_payload))
        return bool(roles & PIKET_AND_STAFF_ROLES)

    def _is_pengurus_kelas(self, user_payload: Optional[Dict[str, Any]]) -> bool:
        roles = set(self._get_user_roles(user_payload))
        return "pengurus_kelas" in roles

    def _is_student_viewer(self, user_payload: Optional[Dict[str, Any]]) -> bool:
        roles = set(self._get_user_roles(user_payload))
        return bool(roles & {"siswa", "student", "pengurus_kelas"})

    def _is_pure_siswa(self, user_payload: Optional[Dict[str, Any]]) -> bool:
        roles = set(self._get_user_roles(user_payload))
        return bool(roles & {"siswa", "student"}) and not bool(roles & (PIKET_AND_STAFF_ROLES | {"pengurus_kelas"}))

    def _can_verify_leave(self, user_payload: Optional[Dict[str, Any]]) -> bool:
        """Hanya Guru Piket dan staff/admin sekolah yang dapat mengonfirmasi/menolak surat izin (bukan pengurus kelas/wali kelas/guru mapel)."""
        roles = set(self._get_user_roles(user_payload))
        return bool(roles & ALL_CLASSES_STAFF_ROLES)

    def _is_guru_mapel_only(self, user_payload: Optional[Dict[str, Any]]) -> bool:
        roles = set(self._get_user_roles(user_payload))
        return bool(roles & {"guru", "teacher"}) and not bool(roles & PIKET_AND_STAFF_ROLES)

    def _get_logged_in_student(self, db: Session, user_payload: Optional[Dict[str, Any]]) -> Optional[StudentModel]:
        if not user_payload:
            return None
        user_id = user_payload.get("sub") or user_payload.get("user_id")
        identifier = user_payload.get("identifier")
        return (
            db.query(StudentModel)
            .filter(
                (StudentModel.user_id == user_id) | (StudentModel.nis == identifier),
                StudentModel.deleted_at.is_(None),
            )
            .first()
        )

    @staticmethod
    def _strip_html(text: str) -> str:
        clean = re.sub(r"<[^>]+>", " ", text or "")
        return re.sub(r"\s+", " ", clean).strip()

    @staticmethod
    def _persist_proof_file(
        db: Session,
        proof_file_id: Optional[str],
        proof_file_url: Optional[str],
    ) -> tuple:
        """Pindahkan file bukti dari uploads/temp ke uploads/leave_letters agar tidak terhapus cleanup_temp_files."""
        if proof_file_id:
            up = db.query(UploadFileModel).filter(UploadFileModel.id == proof_file_id).first()
            if up:
                src_path = up.file_url
                if src_path and not os.path.isabs(src_path) and not os.path.exists(src_path):
                    alt = os.path.normpath(os.path.join(os.getcwd(), src_path))
                    if os.path.exists(alt):
                        src_path = alt
                if src_path and os.path.exists(src_path) and ("temp" in src_path.replace("\\", "/").split("/")):
                    dest_dir = os.path.join("uploads", "leave_letters")
                    os.makedirs(dest_dir, exist_ok=True)
                    dest_path = os.path.join(dest_dir, os.path.basename(src_path))
                    shutil.move(src_path, dest_path)
                    up.file_url = dest_path.replace("\\", "/")
                    db.flush()
                return up.id, f"/api/upload/{up.id}"
        return proof_file_id, proof_file_url

    def _get_actor_display_name(self, db: Session, user_payload: Optional[Dict[str, Any]]) -> str:
        if not user_payload:
            return "Pengguna"
        user_id = user_payload.get("sub") or user_payload.get("user_id")
        if user_id:
            emp = db.query(EmployeeModel).filter(EmployeeModel.user_id == user_id).first()
            if emp:
                return emp.formatted_name or f"{emp.first_name} {emp.last_name or ''}".strip()
            stu = db.query(StudentModel).filter(StudentModel.user_id == user_id).first()
            if stu:
                return f"{stu.first_name} {stu.last_name or ''}".strip()
        return user_payload.get("full_name") or user_payload.get("email") or user_payload.get("identifier") or "Pengguna"

    def _get_accessible_classes(
        self,
        db: Session,
        id_school_information: str,
        user_payload: Optional[Dict[str, Any]],
    ) -> List[ClassModel]:
        # 1. Kesiswaan, Guru Piket, Kurikulum, Kepala Sekolah, TU, Admin -> Seluruh kelas pada tahun ajaran terpilih
        if self._has_all_classes_access(user_payload):
            q = db.query(ClassModel).filter(ClassModel.deleted_at.is_(None))
            if id_school_information:
                q = q.filter(
                    or_(
                        ClassModel.id_school_information == id_school_information,
                        ClassModel.details.any(ClassDetailModel.id_school_information == id_school_information),
                    )
                )
            return q.order_by(ClassModel.name.asc()).all()

        # 2. Wali Kelas -> Hanya kelas yang diampu pada tahun ajaran terpilih
        if self._is_wali_kelas_only(user_payload):
            user_id = (user_payload.get("sub") or user_payload.get("user_id")) if user_payload else None
            identifier = user_payload.get("identifier") if user_payload else None
            emp = (
                db.query(EmployeeModel)
                .filter(
                    (EmployeeModel.user_id == user_id) | (EmployeeModel.niy == identifier),
                    EmployeeModel.deleted_at.is_(None),
                )
                .first()
            )
            if not emp:
                return []
            if id_school_information:
                q = db.query(ClassModel).filter(
                    ClassModel.deleted_at.is_(None),
                    or_(
                        and_(
                            ClassModel.id_class_guardian == emp.id,
                            ClassModel.id_school_information == id_school_information,
                        ),
                        ClassModel.details.any(
                            and_(
                                ClassDetailModel.id_class_guardian == emp.id,
                                ClassDetailModel.id_school_information == id_school_information,
                            )
                        ),
                    ),
                )
            else:
                q = db.query(ClassModel).filter(
                    ClassModel.deleted_at.is_(None),
                    or_(
                        ClassModel.id_class_guardian == emp.id,
                        ClassModel.details.any(ClassDetailModel.id_class_guardian == emp.id),
                    ),
                )
            return q.order_by(ClassModel.name.asc()).all()

        # 3. Siswa / Pengurus Kelas -> Hanya kelas yang diikuti siswa
        if self._is_student_viewer(user_payload):
            user_id = (user_payload.get("sub") or user_payload.get("user_id")) if user_payload else None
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
            q = (
                db.query(ClassModel)
                .join(
                    class_student_association,
                    ClassModel.id == class_student_association.c.id_class,
                )
                .filter(
                    class_student_association.c.id_student == student.id,
                    ClassModel.deleted_at.is_(None),
                )
            )
            if id_school_information:
                q = q.filter(
                    or_(
                        ClassModel.id_school_information == id_school_information,
                        ClassModel.details.any(ClassDetailModel.id_school_information == id_school_information),
                    )
                )
            return q.order_by(ClassModel.name.asc()).all()

        return []

    def _verify_class_access(
        self,
        db: Session,
        id_school_information: str,
        id_class: str,
        user_payload: Optional[Dict[str, Any]],
    ) -> bool:
        if self._has_all_classes_access(user_payload):
            return True
        accessible = self._get_accessible_classes(db, id_school_information, user_payload)
        return any(c.id == id_class for c in accessible)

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

        # Ambil surat izin yang sudah Dikonfirmasi pada tanggal ini
        confirmed_leaves = (
            db.query(LeaveLetterModel, LetterTypeModel)
            .join(LetterTypeModel, LeaveLetterModel.id_letter_type == LetterTypeModel.id_letter_type)
            .filter(
                LeaveLetterModel.id_school_information == id_school_information,
                LeaveLetterModel.id_class == id_class,
                LeaveLetterModel.status == "Dikonfirmasi",
                LeaveLetterModel.start_date <= date_obj,
                LeaveLetterModel.end_date >= date_obj,
            )
            .all()
        )
        leave_map = {lv.id_student: (lv, lt) for lv, lt in confirmed_leaves}

        recap = {"HADIR": 0, "SAKIT": 0, "IZIN": 0, "ALPA": 0, "TOTAL": len(student_models)}
        students_data = []

        for st in student_models:
            rec = rec_map.get(st.id)
            lv_pair = leave_map.get(st.id)
            if rec:
                status_val = rec.status.upper() if rec.status else "HADIR"
                notes_val = rec.notes or ""
            elif lv_pair:
                lv, lt = lv_pair
                status_val = (lt.attendance_status or "IZIN").upper()
                notes_val = f"[{lt.name}] {self._strip_html(lv.reason)}"
            else:
                status_val = "HADIR"
                notes_val = ""
            if status_val in recap:
                recap[status_val] += 1
            leave_info = None
            if lv_pair:
                lv, lt = lv_pair
                leave_info = {
                    "id_leave_letter": lv.id_leave_letter,
                    "letter_type_name": lt.name,
                    "attendance_status": lt.attendance_status,
                    "start_date": lv.start_date.strftime("%Y-%m-%d"),
                    "end_date": lv.end_date.strftime("%Y-%m-%d"),
                    "proof_file_url": f"/api/upload/{lv.proof_file_id}" if lv.proof_file_id else lv.proof_file_url,
                    "verified_by_name": lv.verified_by_name,
                }
            students_data.append({
                "id_student": st.id,
                "nis": st.nis,
                "nisn": st.nisn,
                "name": f"{st.first_name} {st.last_name or ''}".strip(),
                "gender": st.gender,
                "profile_url": st.profile_url,
                "status": status_val,
                "notes": notes_val,
                "attendance_id": rec.id_daily_attendance if rec else None,
                "leave_letter": leave_info,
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
        if not (self._is_piket_or_staff(user_payload) or self._is_pengurus_kelas(user_payload)):
            raise ValueError(
                "Akses ditolak: Hanya pengurus kelas, wali kelas, guru piket, atau staff yang dapat mengisi/mengedit buku induk."
            )
        if not self._verify_class_access(db, payload.id_school_information, payload.id_class, user_payload):
            raise ValueError(
                "Akses ditolak: Hanya pengurus kelas terkait, wali kelas pengampu, atau guru piket yang dapat mengisi/mengedit buku induk kelas ini."
            )

        holiday_info = self.attendance_helper.check_holiday(
            db, payload.id_school_information, payload.date
        )
        if holiday_info["is_holiday"]:
            raise ValueError(
                f"Pengisian ditolak: Tanggal {payload.date} adalah hari libur ({holiday_info['reason']})."
            )

        actor_user_id = (user_payload.get("sub") or user_payload.get("user_id")) if user_payload else None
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

    # =========================================================================
    # MODUL SURAT IZIN SISWA & JENIS SURAT
    # =========================================================================

    def _serialize_letter_type(self, lt: LetterTypeModel) -> Dict[str, Any]:
        return {
            "id_letter_type": lt.id_letter_type,
            "name": lt.name,
            "attendance_status": lt.attendance_status,
            "is_active": bool(lt.is_active),
            "created_by_name": lt.created_by_name,
        }

    def get_letter_types(self, db: Session, include_inactive: bool = False) -> List[Dict[str, Any]]:
        self._ensure_table(db)
        q = db.query(LetterTypeModel)
        if not include_inactive:
            q = q.filter(LetterTypeModel.is_active.is_(True))
        items = q.order_by(LetterTypeModel.name.asc()).all()
        return [self._serialize_letter_type(it) for it in items]

    def create_letter_type(
        self,
        db: Session,
        payload: LetterTypeCreateDto,
        user_payload: Optional[Dict[str, Any]],
    ) -> Dict[str, Any]:
        self._ensure_table(db)
        if not self._can_verify_leave(user_payload):
            raise ValueError("Akses ditolak: Hanya Guru Piket atau staff berwenang yang dapat menambah jenis surat.")
        clean_name = payload.name.strip()
        existing = db.query(LetterTypeModel).filter(LetterTypeModel.name.ilike(clean_name)).first()
        if existing:
            raise ValueError(f"Jenis surat '{clean_name}' sudah terdaftar.")
        att_status = (payload.attendance_status or "IZIN").strip().upper()
        if att_status not in ("IZIN", "SAKIT"):
            att_status = "IZIN"
        actor_id = (user_payload.get("sub") or user_payload.get("user_id")) if user_payload else None
        actor_name = self._get_actor_display_name(db, user_payload)
        item = LetterTypeModel(
            name=clean_name,
            attendance_status=att_status,
            is_active=True,
            created_by=actor_id,
            created_by_name=actor_name,
        )
        db.add(item)
        db.commit()
        db.refresh(item)
        return self._serialize_letter_type(item)

    def toggle_letter_type(
        self,
        db: Session,
        id_letter_type: str,
        is_active: bool,
        user_payload: Optional[Dict[str, Any]],
    ) -> Dict[str, Any]:
        self._ensure_table(db)
        if not self._can_verify_leave(user_payload):
            raise ValueError("Akses ditolak: Hanya Guru Piket atau staff berwenang yang dapat mengubah status jenis surat.")
        item = db.query(LetterTypeModel).filter(LetterTypeModel.id_letter_type == id_letter_type).first()
        if not item:
            raise ValueError("Jenis surat tidak ditemukan.")
        item.is_active = bool(is_active)
        db.commit()
        db.refresh(item)
        return self._serialize_letter_type(item)

    def get_leave_form_context(
        self,
        db: Session,
        id_school_information: str,
        user_payload: Optional[Dict[str, Any]],
    ) -> Dict[str, Any]:
        self._ensure_table(db)
        roles = set(self._get_user_roles(user_payload))
        is_pure_siswa = self._is_pure_siswa(user_payload)
        is_pengurus = self._is_pengurus_kelas(user_payload)
        is_guru_piket = "guru_piket" in roles or self._can_verify_leave(user_payload)
        is_wali_kelas = self._is_wali_kelas_only(user_payload)
        is_guru_mapel = self._is_guru_mapel_only(user_payload)

        detected_student = None
        detected_class = None
        if is_pure_siswa or is_pengurus:
            stu = self._get_logged_in_student(db, user_payload)
            if stu:
                detected_student = {
                    "id_student": stu.id,
                    "nis": stu.nis,
                    "name": f"{stu.first_name} {stu.last_name or ''}".strip(),
                }

        accessible_classes: List[ClassModel] = []
        if is_guru_mapel:
            accessible_classes = (
                db.query(ClassModel)
                .filter(
                    ClassModel.id_school_information == id_school_information,
                    ClassModel.deleted_at.is_(None),
                )
                .order_by(ClassModel.name.asc())
                .all()
            )
        else:
            accessible_classes = self._get_accessible_classes(db, id_school_information, user_payload)

        if (is_pure_siswa or is_pengurus) and accessible_classes:
            detected_class = {
                "id_class": accessible_classes[0].id,
                "name": accessible_classes[0].name,
            }

        class_options = []
        for cls_obj in accessible_classes:
            if is_pure_siswa and detected_student:
                students_list = [detected_student]
            else:
                students_in_cls = self.repository.get_students_by_class_id(db, cls_obj.id)
                students_list = [
                    {
                        "id_student": st.id,
                        "nis": st.nis,
                        "name": f"{st.first_name} {st.last_name or ''}".strip(),
                    }
                    for st in students_in_cls
                ]
            class_options.append({
                "id_class": cls_obj.id,
                "name": cls_obj.name,
                "students": students_list,
            })

        return {
            "today": date_type.today().strftime("%Y-%m-%d"),
            "is_siswa": is_pure_siswa,
            "is_pengurus_kelas": is_pengurus,
            "is_guru_piket": is_guru_piket,
            "is_wali_kelas": is_wali_kelas,
            "is_guru_mapel": is_guru_mapel,
            "can_submit": not is_guru_mapel,
            "can_verify": self._can_verify_leave(user_payload),
            "can_manage_types": self._can_verify_leave(user_payload),
            "detected_student": detected_student,
            "detected_class": detected_class,
            "classes": class_options,
        }

    def _serialize_leave_letter(
        self,
        lv: LeaveLetterModel,
        lt: Optional[LetterTypeModel],
        stu: Optional[StudentModel],
        cls_obj: Optional[ClassModel],
    ) -> Dict[str, Any]:
        today = date_type.today()
        is_active_today = (
            lv.start_date <= today <= lv.end_date
            and lv.status in ("Menunggu", "Dikonfirmasi")
        )
        return {
            "id_leave_letter": lv.id_leave_letter,
            "id_school_information": lv.id_school_information,
            "id_class": lv.id_class,
            "class_name": cls_obj.name if cls_obj else "-",
            "id_student": lv.id_student,
            "student_nis": stu.nis if stu else "-",
            "student_name": f"{stu.first_name} {stu.last_name or ''}".strip() if stu else "-",
            "id_letter_type": lv.id_letter_type,
            "letter_type_name": lt.name if lt else "-",
            "attendance_status": lt.attendance_status if lt else "IZIN",
            "submission_date": lv.submission_date.strftime("%Y-%m-%d"),
            "start_date": lv.start_date.strftime("%Y-%m-%d"),
            "end_date": lv.end_date.strftime("%Y-%m-%d"),
            "reason": lv.reason,
            "proof_file_id": lv.proof_file_id,
            "proof_file_url": f"/api/upload/{lv.proof_file_id}" if lv.proof_file_id else lv.proof_file_url,
            "status": lv.status,
            "rejection_reason": lv.rejection_reason,
            "submitted_by": lv.submitted_by,
            "submitted_by_name": lv.submitted_by_name,
            "submitted_by_role": lv.submitted_by_role,
            "verified_by": lv.verified_by,
            "verified_by_name": lv.verified_by_name,
            "verified_at": lv.verified_at.isoformat() if lv.verified_at else None,
            "is_active_today": is_active_today,
        }

    def get_leave_letters(
        self,
        db: Session,
        id_school_information: str,
        user_payload: Optional[Dict[str, Any]],
        id_class: Optional[str] = None,
        status_filter: Optional[str] = None,
        date_filter: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        self._ensure_table(db)
        q = (
            db.query(LeaveLetterModel, LetterTypeModel, StudentModel, ClassModel)
            .join(LetterTypeModel, LeaveLetterModel.id_letter_type == LetterTypeModel.id_letter_type)
            .join(StudentModel, LeaveLetterModel.id_student == StudentModel.id)
            .join(ClassModel, LeaveLetterModel.id_class == ClassModel.id)
            .filter(LeaveLetterModel.id_school_information == id_school_information)
        )

        if self._is_pure_siswa(user_payload):
            stu = self._get_logged_in_student(db, user_payload)
            if not stu:
                return []
            q = q.filter(LeaveLetterModel.id_student == stu.id)
        elif self._is_pengurus_kelas(user_payload) or self._is_wali_kelas_only(user_payload):
            accessible = self._get_accessible_classes(db, id_school_information, user_payload)
            cls_ids = [c.id for c in accessible]
            if not cls_ids:
                return []
            q = q.filter(LeaveLetterModel.id_class.in_(cls_ids))
        # Guru Piket, Admin, Staff, Guru Mapel -> dapat melihat semua kelas (opsional filter id_class)

        if id_class:
            q = q.filter(LeaveLetterModel.id_class == id_class)
        if status_filter and status_filter != "ALL":
            q = q.filter(LeaveLetterModel.status == status_filter)
        if date_filter:
            d_obj = datetime.strptime(date_filter, "%Y-%m-%d").date()
            q = q.filter(LeaveLetterModel.start_date <= d_obj, LeaveLetterModel.end_date >= d_obj)

        rows = q.order_by(LeaveLetterModel.submission_date.desc(), LeaveLetterModel.created_at.desc()).all()
        return [self._serialize_leave_letter(lv, lt, stu, cls_obj) for lv, lt, stu, cls_obj in rows]

    def create_leave_letter(
        self,
        db: Session,
        payload: LeaveLetterCreateDto,
        user_payload: Optional[Dict[str, Any]],
    ) -> Dict[str, Any]:
        self._ensure_table(db)
        if self._is_guru_mapel_only(user_payload):
            raise ValueError("Akses ditolak: Guru mata pelajaran hanya dapat melihat riwayat surat izin.")

        is_pure_siswa = self._is_pure_siswa(user_payload)
        is_pengurus = self._is_pengurus_kelas(user_payload) and not self._can_verify_leave(user_payload)

        target_student_id = payload.id_student
        target_class_id = payload.id_class

        if is_pure_siswa:
            stu = self._get_logged_in_student(db, user_payload)
            if not stu:
                raise ValueError("Data siswa untuk akun Anda tidak ditemukan.")
            target_student_id = stu.id
            accessible = self._get_accessible_classes(db, payload.id_school_information, user_payload)
            if not accessible:
                raise ValueError("Kelas aktif Anda pada tahun ajaran ini tidak ditemukan.")
            target_class_id = accessible[0].id
        else:
            if not target_class_id or not target_student_id:
                raise ValueError("Siswa dan Kelas wajib dipilih.")
            if is_pengurus:
                accessible = self._get_accessible_classes(db, payload.id_school_information, user_payload)
                if not any(c.id == target_class_id for c in accessible):
                    raise ValueError("Akses ditolak: Pengurus kelas hanya dapat menginput surat izin untuk kelasnya sendiri.")
                enrolled = (
                    db.query(class_student_association)
                    .filter(
                        class_student_association.c.id_class == target_class_id,
                        class_student_association.c.id_student == target_student_id,
                    )
                    .first()
                )
                if not enrolled:
                    raise ValueError("Akses ditolak: Siswa yang dipilih bukan anggota kelas Anda.")

        start_d = datetime.strptime(payload.start_date, "%Y-%m-%d").date()
        end_d = datetime.strptime(payload.end_date, "%Y-%m-%d").date()
        if end_d < start_d:
            raise ValueError("Tanggal selesai izin tidak boleh lebih awal dari tanggal mulai izin.")

        lt = (
            db.query(LetterTypeModel)
            .filter(
                LetterTypeModel.id_letter_type == payload.id_letter_type,
                LetterTypeModel.is_active.is_(True),
            )
            .first()
        )
        if not lt:
            raise ValueError("Jenis surat tidak ditemukan atau sudah dinonaktifkan.")

        proof_id, proof_url = self._persist_proof_file(db, payload.proof_file_id, payload.proof_file_url)

        actor_id = (user_payload.get("sub") or user_payload.get("user_id")) if user_payload else None
        actor_name = self._get_actor_display_name(db, user_payload)
        roles = self._get_user_roles(user_payload)
        actor_role = str(user_payload.get("active_role") or (roles[0] if roles else "")) if user_payload else ""

        letter = LeaveLetterModel(
            id_school_information=payload.id_school_information,
            id_class=target_class_id,
            id_student=target_student_id,
            id_letter_type=lt.id_letter_type,
            submission_date=date_type.today(),
            start_date=start_d,
            end_date=end_d,
            reason=payload.reason,
            proof_file_id=proof_id,
            proof_file_url=proof_url,
            status="Menunggu",
            submitted_by=actor_id,
            submitted_by_name=actor_name,
            submitted_by_role=actor_role,
        )
        db.add(letter)
        db.commit()
        db.refresh(letter)

        stu_obj = db.query(StudentModel).filter(StudentModel.id == target_student_id).first()
        cls_obj = db.query(ClassModel).filter(ClassModel.id == target_class_id).first()
        return self._serialize_leave_letter(letter, lt, stu_obj, cls_obj)

    def cancel_leave_letter(
        self,
        db: Session,
        id_leave_letter: str,
        user_payload: Optional[Dict[str, Any]],
    ) -> Dict[str, Any]:
        self._ensure_table(db)
        letter = db.query(LeaveLetterModel).filter(LeaveLetterModel.id_leave_letter == id_leave_letter).first()
        if not letter:
            raise ValueError("Surat izin tidak ditemukan.")
        if letter.status != "Menunggu":
            raise ValueError("Hanya surat izin dengan status 'Menunggu' yang dapat dibatalkan.")

        if self._is_pure_siswa(user_payload):
            stu = self._get_logged_in_student(db, user_payload)
            if not stu or letter.id_student != stu.id:
                raise ValueError("Akses ditolak: Anda hanya dapat membatalkan surat izin Anda sendiri.")
        elif self._is_pengurus_kelas(user_payload) and not self._can_verify_leave(user_payload):
            accessible = self._get_accessible_classes(db, letter.id_school_information, user_payload)
            if not any(c.id == letter.id_class for c in accessible):
                raise ValueError("Akses ditolak: Anda hanya dapat membatalkan surat izin di kelas Anda.")
        elif not self._can_verify_leave(user_payload):
            raise ValueError("Akses ditolak untuk membatalkan surat izin ini.")

        letter.status = "Dibatalkan"
        db.commit()
        db.refresh(letter)

        lt = db.query(LetterTypeModel).filter(LetterTypeModel.id_letter_type == letter.id_letter_type).first()
        stu_obj = db.query(StudentModel).filter(StudentModel.id == letter.id_student).first()
        cls_obj = db.query(ClassModel).filter(ClassModel.id == letter.id_class).first()
        return self._serialize_leave_letter(letter, lt, stu_obj, cls_obj)

    def update_leave_letter(
        self,
        db: Session,
        id_leave_letter: str,
        payload: LeaveLetterUpdateDto,
        user_payload: Optional[Dict[str, Any]],
    ) -> Dict[str, Any]:
        """Hanya Guru Piket / staff berwenang yang dapat mengedit surat izin dan/atau mengonfirmasinya."""
        self._ensure_table(db)
        if not self._can_verify_leave(user_payload):
            raise ValueError(
                "Akses ditolak: Hanya Guru Piket yang dapat mengedit atau mengelola surat izin siswa."
            )

        letter = db.query(LeaveLetterModel).filter(LeaveLetterModel.id_leave_letter == id_leave_letter).first()
        if not letter:
            raise ValueError("Surat izin tidak ditemukan.")

        if payload.id_letter_type:
            lt_chk = db.query(LetterTypeModel).filter(LetterTypeModel.id_letter_type == payload.id_letter_type).first()
            if not lt_chk:
                raise ValueError("Jenis surat tidak ditemukan.")
            letter.id_letter_type = lt_chk.id_letter_type

        if payload.start_date:
            letter.start_date = datetime.strptime(payload.start_date, "%Y-%m-%d").date()
        if payload.end_date:
            letter.end_date = datetime.strptime(payload.end_date, "%Y-%m-%d").date()
        if letter.end_date < letter.start_date:
            raise ValueError("Tanggal selesai izin tidak boleh lebih awal dari tanggal mulai izin.")

        if payload.reason is not None and payload.reason.strip():
            letter.reason = payload.reason

        if payload.proof_file_id or payload.proof_file_url:
            p_id, p_url = self._persist_proof_file(db, payload.proof_file_id, payload.proof_file_url)
            letter.proof_file_id = p_id
            letter.proof_file_url = p_url

        actor_id = (user_payload.get("sub") or user_payload.get("user_id")) if user_payload else None
        actor_name = self._get_actor_display_name(db, user_payload)

        if payload.status:
            new_status = payload.status.strip()
            if new_status not in ("Menunggu", "Dikonfirmasi", "Ditolak", "Dibatalkan"):
                raise ValueError("Status surat tidak valid.")
            letter.status = new_status
            if new_status in ("Dikonfirmasi", "Ditolak"):
                letter.verified_by = actor_id
                letter.verified_by_name = actor_name
                letter.verified_at = datetime.utcnow()
            if new_status == "Ditolak":
                letter.rejection_reason = payload.rejection_reason
            elif new_status == "Dikonfirmasi":
                letter.rejection_reason = None

        lt = db.query(LetterTypeModel).filter(LetterTypeModel.id_letter_type == letter.id_letter_type).first()
        if letter.status == "Dikonfirmasi" and lt:
            self._sync_confirmed_leave_to_attendance(db, letter, lt, actor_id, actor_name)

        db.commit()
        db.refresh(letter)

        stu_obj = db.query(StudentModel).filter(StudentModel.id == letter.id_student).first()
        cls_obj = db.query(ClassModel).filter(ClassModel.id == letter.id_class).first()
        return self._serialize_leave_letter(letter, lt, stu_obj, cls_obj)

    def _sync_confirmed_leave_to_attendance(
        self,
        db: Session,
        letter: LeaveLetterModel,
        lt: LetterTypeModel,
        verifier_id: Optional[str],
        verifier_name: str,
    ) -> None:
        """Integrasikan surat izin yang Dikonfirmasi ke Buku Induk (daily_student_attendances) & Absensi Guru (student_attendances)."""
        att_status = (lt.attendance_status or "IZIN").upper()
        plain_reason = self._strip_html(letter.reason)
        note_text = f"[Surat {lt.name}] {plain_reason}" if plain_reason else f"[Surat {lt.name} Dikonfirmasi]"

        cur_date = letter.start_date
        while cur_date <= letter.end_date:
            day_name = DAY_NAMES_ID[cur_date.weekday()]

            # 1. Upsert ke Buku Induk Kehadiran Harian
            daily_rec = (
                db.query(DailyStudentAttendanceModel)
                .filter(
                    DailyStudentAttendanceModel.id_school_information == letter.id_school_information,
                    DailyStudentAttendanceModel.id_class == letter.id_class,
                    DailyStudentAttendanceModel.id_student == letter.id_student,
                    DailyStudentAttendanceModel.date == cur_date,
                )
                .first()
            )
            if daily_rec:
                daily_rec.status = att_status
                daily_rec.notes = note_text
                daily_rec.updated_by = verifier_id
                daily_rec.updated_by_name = verifier_name
            else:
                db.add(
                    DailyStudentAttendanceModel(
                        id_school_information=letter.id_school_information,
                        id_class=letter.id_class,
                        id_student=letter.id_student,
                        date=cur_date,
                        day=day_name,
                        status=att_status,
                        notes=note_text,
                        recorded_by=verifier_id,
                        recorded_by_name=verifier_name,
                        updated_by=verifier_id,
                        updated_by_name=verifier_name,
                    )
                )

            # 2. Update record Kehadiran Guru Mapel yang sudah ada pada tanggal tersebut
            session_recs = (
                db.query(StudentAttendanceModel)
                .filter(
                    StudentAttendanceModel.id_school_information == letter.id_school_information,
                    StudentAttendanceModel.id_class == letter.id_class,
                    StudentAttendanceModel.id_student == letter.id_student,
                    StudentAttendanceModel.date == cur_date,
                )
                .all()
            )
            for srec in session_recs:
                srec.status = att_status
                srec.notes = note_text

            cur_date += timedelta(days=1)

    def verify_leave_letter(
        self,
        db: Session,
        id_leave_letter: str,
        payload: LeaveLetterVerifyDto,
        user_payload: Optional[Dict[str, Any]],
    ) -> Dict[str, Any]:
        self._ensure_table(db)
        if not self._can_verify_leave(user_payload):
            raise ValueError(
                "Akses ditolak: Hanya Guru Piket yang memiliki wewenang untuk mengonfirmasi atau menolak surat izin."
            )

        letter = db.query(LeaveLetterModel).filter(LeaveLetterModel.id_leave_letter == id_leave_letter).first()
        if not letter:
            raise ValueError("Surat izin tidak ditemukan.")
        if letter.status != "Menunggu":
            raise ValueError(f"Surat izin sudah berstatus '{letter.status}' dan tidak dapat diverifikasi ulang.")

        action = (payload.action or "").strip()
        if action not in ("Dikonfirmasi", "Ditolak"):
            raise ValueError("Aksi verifikasi harus 'Dikonfirmasi' atau 'Ditolak'.")

        actor_id = (user_payload.get("sub") or user_payload.get("user_id")) if user_payload else None
        actor_name = self._get_actor_display_name(db, user_payload)

        letter.status = action
        letter.verified_by = actor_id
        letter.verified_by_name = actor_name
        letter.verified_at = datetime.utcnow()
        if action == "Ditolak":
            letter.rejection_reason = payload.rejection_reason

        lt = db.query(LetterTypeModel).filter(LetterTypeModel.id_letter_type == letter.id_letter_type).first()
        if action == "Dikonfirmasi" and lt:
            self._sync_confirmed_leave_to_attendance(db, letter, lt, actor_id, actor_name)

        db.commit()
        db.refresh(letter)

        stu_obj = db.query(StudentModel).filter(StudentModel.id == letter.id_student).first()
        cls_obj = db.query(ClassModel).filter(ClassModel.id == letter.id_class).first()
        return self._serialize_leave_letter(letter, lt, stu_obj, cls_obj)

    def update_leave_letter(
        self,
        db: Session,
        id_leave_letter: str,
        payload: LeaveLetterUpdateDto,
        user_payload: Optional[Dict[str, Any]],
    ) -> Dict[str, Any]:
        """Hanya Guru Piket / staff berwenang yang dapat mengedit surat izin dan/atau mengonfirmasinya."""
        self._ensure_table(db)
        if not self._can_verify_leave(user_payload):
            raise ValueError(
                "Akses ditolak: Hanya Guru Piket yang dapat mengedit atau mengelola surat izin siswa."
            )

        letter = db.query(LeaveLetterModel).filter(LeaveLetterModel.id_leave_letter == id_leave_letter).first()
        if not letter:
            raise ValueError("Surat izin tidak ditemukan.")

        if payload.id_letter_type:
            lt_chk = db.query(LetterTypeModel).filter(LetterTypeModel.id_letter_type == payload.id_letter_type).first()
            if not lt_chk:
                raise ValueError("Jenis surat tidak ditemukan.")
            letter.id_letter_type = lt_chk.id_letter_type

        if payload.start_date:
            letter.start_date = datetime.strptime(payload.start_date, "%Y-%m-%d").date()
        if payload.end_date:
            letter.end_date = datetime.strptime(payload.end_date, "%Y-%m-%d").date()
        if letter.end_date < letter.start_date:
            raise ValueError("Tanggal selesai izin tidak boleh lebih awal dari tanggal mulai izin.")

        if payload.reason is not None and payload.reason.strip():
            letter.reason = payload.reason

        if payload.proof_file_id or payload.proof_file_url:
            p_id, p_url = self._persist_proof_file(db, payload.proof_file_id, payload.proof_file_url)
            letter.proof_file_id = p_id
            letter.proof_file_url = p_url

        actor_id = (user_payload.get("sub") or user_payload.get("user_id")) if user_payload else None
        actor_name = self._get_actor_display_name(db, user_payload)

        if payload.status:
            new_status = payload.status.strip()
            if new_status not in ("Menunggu", "Dikonfirmasi", "Ditolak", "Dibatalkan"):
                raise ValueError("Status surat tidak valid.")
            letter.status = new_status
            if new_status in ("Dikonfirmasi", "Ditolak"):
                letter.verified_by = actor_id
                letter.verified_by_name = actor_name
                letter.verified_at = datetime.utcnow()
            if new_status == "Ditolak":
                letter.rejection_reason = payload.rejection_reason
            elif new_status == "Dikonfirmasi":
                letter.rejection_reason = None

        lt = db.query(LetterTypeModel).filter(LetterTypeModel.id_letter_type == letter.id_letter_type).first()
        if letter.status == "Dikonfirmasi" and lt:
            self._sync_confirmed_leave_to_attendance(db, letter, lt, actor_id, actor_name)

        db.commit()
        db.refresh(letter)

        stu_obj = db.query(StudentModel).filter(StudentModel.id == letter.id_student).first()
        cls_obj = db.query(ClassModel).filter(ClassModel.id == letter.id_class).first()
        return self._serialize_leave_letter(letter, lt, stu_obj, cls_obj)
