import calendar as py_calendar
import io
import os
import re
import shutil
from datetime import datetime, date as date_type, timedelta
from typing import Dict, Any, List, Optional, Tuple
from sqlalchemy import or_, and_
from sqlalchemy.orm import Session
from domains.auth.role_model import RoleModel
from domains.users.user_model import UserModel
from domains.dailyAttendance.daily_attendance_model import (
    CounselingFollowUpModel,
    DailyStudentAttendanceModel,
    LetterTypeModel,
    LeaveLetterModel,
)
from domains.dailyAttendance.daily_attendance_repository import DailyAttendanceRepository
from domains.dailyAttendance.dto.daily_attendance_dto import (
    BatchDailyAttendanceCreateDto,
    CounselingFollowUpCreateDto,
    CounselingFollowUpUpdateDto,
    LetterTypeCreateDto,
    LeaveLetterCreateDto,
    LeaveLetterVerifyDto,
    LeaveLetterUpdateDto,
)
from domains.attendance.attendance_model import StudentAttendanceModel
from domains.attendance.attendance_service import AttendanceService, DAY_NAMES_ID
from domains.classes.class_model import ClassModel, ClassDetailModel, class_student_association
from domains.student.student_model import StudentModel
from domains.parent.parent_model import ParentModel
from domains.employee.employee_model import EmployeeModel
from domains.uploadFile.upload_file_model import UploadFileModel
from domains.schoolInformation.school_information_model import SchoolInformationModel


ALL_CLASSES_STAFF_ROLES = {
    "guru_piket",
    "kurikulum",
    "kesiswaan",
    "kepala_sekolah",
    "pembimbing_konseling",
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
            CounselingFollowUpModel.__table__.create(bind=db.get_bind(), checkfirst=True)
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

    def _is_parent(self, user_payload: Optional[Dict[str, Any]]) -> bool:
        if not user_payload:
            return False
        roles = set(self._get_user_roles(user_payload))
        return bool(roles & {"orang_tua", "parent"}) or user_payload.get("user_type") == "parent"

    def _get_parent_student_ids(self, db: Session, user_payload: Optional[Dict[str, Any]]) -> List[str]:
        if not user_payload:
            return []
        user_id = user_payload.get("sub") or user_payload.get("user_id")
        parent_id = user_payload.get("parent_id")
        q = db.query(ParentModel)
        if parent_id:
            parent = q.filter(ParentModel.id == parent_id).first()
        elif user_id:
            parent = q.filter(ParentModel.user_id == user_id).first()
        else:
            parent = None
        if not parent:
            return []
        return [s.id for s in (parent.students or []) if s.deleted_at is None]

    def _filter_students_for_parent(
        self,
        db: Session,
        students: List[StudentModel],
        user_payload: Optional[Dict[str, Any]],
    ) -> List[StudentModel]:
        if not self._is_parent(user_payload):
            return students
        allowed = set(self._get_parent_student_ids(db, user_payload))
        return [st for st in students if st.id in allowed]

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

        # 4. Orang Tua -> Kelas yang diikuti oleh anak-anaknya yang tertaut
        if self._is_parent(user_payload):
            student_ids = self._get_parent_student_ids(db, user_payload)
            if not student_ids:
                return []
            q = (
                db.query(ClassModel)
                .join(
                    class_student_association,
                    ClassModel.id == class_student_association.c.id_class,
                )
                .filter(
                    class_student_association.c.id_student.in_(student_ids),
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
            return q.distinct().order_by(ClassModel.name.asc()).all()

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

            recorded_student_ids = set()
            for r in day_records:
                recorded_student_ids.add(r.id_student)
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

            if day_records and effective_class_id:
                for st in class_students:
                    if st.id not in recorded_student_ids:
                        alpa_count += 1
                        absent_students.append({
                            "id_student": st.id,
                            "name": student_name_map.get(st.id, "-"),
                            "status": "ALPA",
                            "notes": "Belum tercatat / siswa baru",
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
        student_models = self._filter_students_for_parent(
            db, self.repository.get_students_by_class_id(db, id_class), user_payload
        )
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
                status_val = "ALPA"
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

        students = self._filter_students_for_parent(
            db, self.repository.get_students_by_class_id(db, id_class), user_payload
        )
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
                    if code != "HADIR":
                        import html as _html
                        status_label = {"SAKIT": "Sakit", "IZIN": "Izin", "ALPA": "Alpa"}.get(code, code.title())
                        raw_note = _html.unescape(str(rec.notes or ""))
                        raw_note = re.sub(r"<[^>]+>", " ", raw_note)
                        raw_note = re.sub(r"\[\s*surat\s+izin\s*\]", "", raw_note, flags=re.IGNORECASE)
                        clean_note = re.sub(r"\s+", " ", raw_note.replace("\xa0", " ")).strip(" -:")
                        if clean_note:
                            notes_list.append(f"Tgl {d_num} ({status_label}): {clean_note}")
                        else:
                            notes_list.append(f"Tgl {d_num} ({status_label})")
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

    def get_overall_recap(
        self,
        db: Session,
        id_school_information: str,
        id_class: str,
        semester: str = "ALL",
        user_payload: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """Rekap keseluruhan absensi buku induk lintas semua bulan pada periode/semester terpilih."""
        self._ensure_table(db)
        if not self._verify_class_access(db, id_school_information, id_class, user_payload):
            raise ValueError("Akses ditolak untuk kelas ini.")

        sem_norm = (semester or "ALL").strip().upper()
        effective_dates, _ = self.attendance_helper._get_effective_dates_for_year(
            db, id_school_information
        )

        # Kelompokkan tanggal efektif berdasarkan (year, month) sesuai filter semester
        short_months = ["Jan", "Feb", "Mar", "Apr", "Mei", "Jun", "Jul", "Agu", "Sep", "Okt", "Nov", "Des"]
        month_effective_counts: Dict[str, int] = {}
        filtered_dates: List[date_type] = []
        for d, sem_label in effective_dates:
            if sem_norm == "GANJIL" and "ganjil" not in str(sem_label or "").lower():
                if d.month < 7:
                    continue
            elif sem_norm == "GENAP" and "genap" not in str(sem_label or "").lower():
                if d.month >= 7:
                    continue
            m_key = f"{d.year}-{d.month:02d}"
            month_effective_counts[m_key] = month_effective_counts.get(m_key, 0) + 1
            filtered_dates.append(d)

        filtered_dates = sorted(set(filtered_dates))
        sorted_month_keys = sorted(month_effective_counts.keys())
        months_meta = []
        for m_key in sorted_month_keys:
            y_str, m_str = m_key.split("-")
            y_int, m_int = int(y_str), int(m_str)
            months_meta.append({
                "key": m_key,
                "year": y_int,
                "month": m_int,
                "label": f"{short_months[m_int - 1]} {y_int}",
                "effective_days": month_effective_counts[m_key],
            })

        meetings_meta = []
        for p_idx, d in enumerate(filtered_dates, start=1):
            m_key = f"{d.year}-{d.month:02d}"
            meetings_meta.append({
                "pertemuan_ke": p_idx,
                "date": d.isoformat(),
                "month_key": m_key,
                "date_label": f"{d.day:02d} {short_months[d.month - 1]} {d.year}",
            })

        students = self._filter_students_for_parent(
            db, self.repository.get_students_by_class_id(db, id_class), user_payload
        )
        if not filtered_dates:
            return {
                "semester": sem_norm,
                "months": [],
                "meetings": [],
                "total_effective_days": 0,
                "rows": [],
            }

        start_date = min(filtered_dates)
        end_date = max(filtered_dates)
        records = self.repository.get_daily_attendances_in_range(
            db, id_school_information, id_class, start_date, end_date
        )

        allowed_dates = {d.isoformat() for d in filtered_dates}
        # (id_student, date_iso) -> {status, notes}
        student_day_map: Dict[tuple, Dict[str, Any]] = {}
        recorded_dates = set()
        for r in records:
            d_iso = r.date.isoformat()
            if d_iso not in allowed_dates:
                continue
            code = (r.status or "HADIR").upper()
            recorded_dates.add(d_iso)
            student_day_map[(r.id_student, d_iso)] = {
                "status": code,
                "notes": r.notes or "",
            }

        rows = []
        for idx, st in enumerate(students, start=1):
            days_map: Dict[str, Dict[str, Any]] = {}
            tot_h = 0
            tot_s = 0
            tot_i = 0
            tot_a = 0

            for m_meta in meetings_meta:
                d_iso = m_meta["date"]
                entry = student_day_map.get((st.id, d_iso))
                if not entry:
                    if d_iso in recorded_dates:
                        entry = {"status": "ALPA", "notes": "Belum tercatat / siswa baru"}
                    else:
                        continue
                code = entry["status"]
                days_map[d_iso] = entry
                if code == "HADIR":
                    tot_h += 1
                elif code == "SAKIT":
                    tot_s += 1
                elif code == "IZIN":
                    tot_i += 1
                elif code == "ALPA":
                    tot_a += 1

            tot_absent = tot_s + tot_i + tot_a
            tot_recorded = tot_h + tot_absent
            tot_poin = tot_h * 1.0 + tot_s * 1.0 + tot_i * 0.5
            pct = round((tot_poin / tot_recorded) * 100, 1) if tot_recorded > 0 else None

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
                "days": days_map,
                "hadir": tot_h,
                "sakit": tot_s,
                "izin": tot_i,
                "alpa": tot_a,
                "total_absent": tot_absent,
                "total_recorded": tot_recorded,
                "attendance_pct": pct,
            })

        return {
            "semester": sem_norm,
            "months": months_meta,
            "meetings": meetings_meta,
            "total_effective_days": len(filtered_dates),
            "rows": rows,
        }

    def get_kesiswaan_dashboard(
        self,
        db: Session,
        id_school_information: str,
        id_class: Optional[str] = None,
        semester: str = "ALL",
        user_payload: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """Dashboard Kesiswaan & Wali Kelas: rekap bulanan (grafik + tabel) dan rekap per siswa."""
        self._ensure_table(db)
        sem_norm = (semester or "ALL").strip().upper()
        accessible_classes = self._get_accessible_classes(db, id_school_information, user_payload)
        is_wali_only = self._is_wali_kelas_only(user_payload)
        has_all_access = self._has_all_classes_access(user_payload)

        classes_payload = [{"id_class": c.id, "name": c.name} for c in accessible_classes]
        school_info = (
            db.query(SchoolInformationModel)
            .filter(SchoolInformationModel.id_school_information == id_school_information)
            .first()
        )
        periode_label = school_info.periode if school_info else ""

        if not accessible_classes:
            return {
                "periode": periode_label,
                "semester": sem_norm,
                "is_wali_kelas_only": is_wali_only,
                "can_view_all_classes": has_all_access,
                "classes": [],
                "selected_class_id": "",
                "summary": {
                    "total_students": 0,
                    "total_hadir": 0,
                    "total_izin": 0,
                    "total_sakit": 0,
                    "total_alpa": 0,
                    "total_absent": 0,
                    "attendance_pct": None,
                },
                "monthly_recap": [],
                "student_recap": [],
            }

        accessible_map = {c.id: c for c in accessible_classes}
        if id_class == "ALL" and has_all_access:
            selected_class_id = "ALL"
            target_classes = accessible_classes
        elif id_class and id_class in accessible_map:
            selected_class_id = id_class
            target_classes = [accessible_map[id_class]]
        else:
            selected_class_id = "ALL" if has_all_access else accessible_classes[0].id
            target_classes = accessible_classes if has_all_access else [accessible_classes[0]]

        effective_dates, _ = self.attendance_helper._get_effective_dates_for_year(
            db, id_school_information
        )
        full_months = [
            "Januari", "Februari", "Maret", "April", "Mei", "Juni",
            "Juli", "Agustus", "September", "Oktober", "November", "Desember",
        ]
        short_months = ["Jan", "Feb", "Mar", "Apr", "Mei", "Jun", "Jul", "Agu", "Sep", "Okt", "Nov", "Des"]

        month_keys_ordered: List[str] = []
        month_key_set = set()
        filtered_dates: List[date_type] = []
        for d, sem_label in effective_dates:
            if sem_norm == "GANJIL" and "ganjil" not in str(sem_label or "").lower():
                if d.month < 7:
                    continue
            elif sem_norm == "GENAP" and "genap" not in str(sem_label or "").lower():
                if d.month >= 7:
                    continue
            filtered_dates.append(d)
            m_key = f"{d.year}-{d.month:02d}"
            if m_key not in month_key_set:
                month_key_set.add(m_key)
                month_keys_ordered.append(m_key)
        month_keys_ordered.sort()

        monthly_buckets: Dict[str, Dict[str, int]] = {
            m_key: {"hadir": 0, "izin": 0, "sakit": 0, "alpa": 0}
            for m_key in month_keys_ordered
        }

        target_class_ids = [c.id for c in target_classes]
        students_with_class: List[tuple] = []
        seen_student_ids = set()
        for cls_obj in target_classes:
            cls_students = self.repository.get_students_by_class_id(db, cls_obj.id)
            for st in cls_students:
                if st.id in seen_student_ids:
                    continue
                seen_student_ids.add(st.id)
                students_with_class.append((st, cls_obj.name))

        records: List[DailyStudentAttendanceModel] = []
        if filtered_dates and target_class_ids:
            start_date = min(filtered_dates)
            end_date = max(filtered_dates)
            records = (
                db.query(DailyStudentAttendanceModel)
                .filter(
                    DailyStudentAttendanceModel.id_school_information == id_school_information,
                    DailyStudentAttendanceModel.id_class.in_(target_class_ids),
                    DailyStudentAttendanceModel.date >= start_date,
                    DailyStudentAttendanceModel.date <= end_date,
                    DailyStudentAttendanceModel.deleted_at.is_(None),
                )
                .all()
            )

        student_totals: Dict[str, Dict[str, int]] = {}
        for r in records:
            m_key = f"{r.date.year}-{r.date.month:02d}"
            if m_key not in month_key_set:
                continue
            code = (r.status or "HADIR").upper()
            st_bucket = student_totals.setdefault(
                r.id_student, {"hadir": 0, "izin": 0, "sakit": 0, "alpa": 0}
            )
            m_bucket = monthly_buckets[m_key]
            if code == "HADIR":
                st_bucket["hadir"] += 1
                m_bucket["hadir"] += 1
            elif code == "IZIN":
                st_bucket["izin"] += 1
                m_bucket["izin"] += 1
            elif code == "SAKIT":
                st_bucket["sakit"] += 1
                m_bucket["sakit"] += 1
            elif code == "ALPA":
                st_bucket["alpa"] += 1
                m_bucket["alpa"] += 1

        monthly_recap = []
        tot_h = tot_i = tot_s = tot_a = 0
        for m_key in month_keys_ordered:
            y_str, m_str = m_key.split("-")
            y_int, m_int = int(y_str), int(m_str)
            mb = monthly_buckets[m_key]
            jml_absen = mb["izin"] + mb["sakit"] + mb["alpa"]
            tot_h += mb["hadir"]
            tot_i += mb["izin"]
            tot_s += mb["sakit"]
            tot_a += mb["alpa"]
            monthly_recap.append({
                "key": m_key,
                "label": full_months[m_int - 1],
                "short_label": f"{short_months[m_int - 1]} {y_int}",
                "hadir": mb["hadir"],
                "izin": mb["izin"],
                "sakit": mb["sakit"],
                "alpa": mb["alpa"],
                "jumlah_absen": jml_absen,
            })

        student_recap = []
        for idx, (st, cls_name) in enumerate(students_with_class, start=1):
            sb = student_totals.get(st.id, {"hadir": 0, "izin": 0, "sakit": 0, "alpa": 0})
            abs_cnt = sb["izin"] + sb["sakit"] + sb["alpa"]
            rec_cnt = sb["hadir"] + abs_cnt
            pct = round((sb["hadir"] / rec_cnt) * 100, 1) if rec_cnt > 0 else None
            gender_raw = (st.gender or "").strip().upper()
            gender_short = "L" if gender_raw.startswith("L") or gender_raw == "MALE" else (
                "P" if gender_raw.startswith("P") or gender_raw == "FEMALE" else "-"
            )
            student_recap.append({
                "no": idx,
                "id_student": st.id,
                "nis": st.nis or "-",
                "nisn": st.nisn or "-",
                "name": f"{st.first_name} {st.last_name or ''}".strip(),
                "class_name": cls_name,
                "gender": gender_short,
                "hadir": sb["hadir"],
                "izin": sb["izin"],
                "sakit": sb["sakit"],
                "alpa": sb["alpa"],
                "total_absent": abs_cnt,
                "attendance_pct": pct,
            })

        tot_absent = tot_i + tot_s + tot_a
        tot_recorded = tot_h + tot_absent
        overall_pct = round((tot_h / tot_recorded) * 100, 1) if tot_recorded > 0 else None

        return {
            "periode": periode_label,
            "semester": sem_norm,
            "is_wali_kelas_only": is_wali_only,
            "can_view_all_classes": has_all_access,
            "classes": classes_payload,
            "selected_class_id": selected_class_id,
            "summary": {
                "total_students": len(students_with_class),
                "total_hadir": tot_h,
                "total_izin": tot_i,
                "total_sakit": tot_s,
                "total_alpa": tot_a,
                "total_absent": tot_absent,
                "attendance_pct": overall_pct,
            },
            "monthly_recap": monthly_recap,
            "student_recap": student_recap,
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
        if att_status not in ("IZIN", "SAKIT", "HADIR"):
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

    def update_letter_type(
        self,
        db: Session,
        id_letter_type: str,
        payload: Any,
        user_payload: Optional[Dict[str, Any]],
    ) -> Dict[str, Any]:
        self._ensure_table(db)
        if not self._can_verify_leave(user_payload):
            raise ValueError("Akses ditolak: Hanya Guru Piket atau staff berwenang yang dapat mengubah jenis surat.")
        item = db.query(LetterTypeModel).filter(LetterTypeModel.id_letter_type == id_letter_type).first()
        if not item:
            raise ValueError("Jenis surat tidak ditemukan.")
        if getattr(payload, "name", None) is not None:
            clean_name = payload.name.strip()
            if len(clean_name) < 2:
                raise ValueError("Nama jenis surat minimal 2 karakter.")
            dup = (
                db.query(LetterTypeModel)
                .filter(
                    LetterTypeModel.name.ilike(clean_name),
                    LetterTypeModel.id_letter_type != id_letter_type,
                )
                .first()
            )
            if dup:
                raise ValueError(f"Jenis surat '{clean_name}' sudah terdaftar.")
            item.name = clean_name
        if getattr(payload, "attendance_status", None) is not None:
            att_status = payload.attendance_status.strip().upper()
            if att_status not in ("IZIN", "SAKIT", "HADIR"):
                raise ValueError("Status kehadiran harus IZIN, SAKIT, atau HADIR.")
            item.attendance_status = att_status
        if getattr(payload, "is_active", None) is not None:
            item.is_active = bool(payload.is_active)
        db.commit()
        db.refresh(item)
        return self._serialize_letter_type(item)

    def delete_letter_type(
        self,
        db: Session,
        id_letter_type: str,
        user_payload: Optional[Dict[str, Any]],
    ) -> Dict[str, Any]:
        self._ensure_table(db)
        if not self._can_verify_leave(user_payload):
            raise ValueError("Akses ditolak: Hanya Guru Piket atau staff berwenang yang dapat menghapus jenis surat.")
        item = db.query(LetterTypeModel).filter(LetterTypeModel.id_letter_type == id_letter_type).first()
        if not item:
            raise ValueError("Jenis surat tidak ditemukan.")
        used = (
            db.query(LeaveLetterModel)
            .filter(LeaveLetterModel.id_letter_type == id_letter_type)
            .first()
        )
        if used:
            raise ValueError(
                "Jenis surat ini sudah digunakan pada data pengajuan surat izin. Nonaktifkan saja jika tidak ingin dipakai lagi."
            )
        db.delete(item)
        db.commit()
        return {"deleted": True, "id_letter_type": id_letter_type}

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
        is_parent = self._is_parent(user_payload)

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
                students_in_cls = self._filter_students_for_parent(
                    db, self.repository.get_students_by_class_id(db, cls_obj.id), user_payload
                )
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
            "is_orang_tua": is_parent,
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
        elif self._is_parent(user_payload):
            parent_student_ids = self._get_parent_student_ids(db, user_payload)
            if not parent_student_ids:
                return []
            q = q.filter(LeaveLetterModel.id_student.in_(parent_student_ids))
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
        is_parent = self._is_parent(user_payload)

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
            elif is_parent:
                parent_student_ids = self._get_parent_student_ids(db, user_payload)
                if target_student_id not in parent_student_ids:
                    raise ValueError("Akses ditolak: Anda hanya dapat mengirim surat izin untuk siswa yang tertaut dengan akun Anda.")
                enrolled = (
                    db.query(class_student_association)
                    .filter(
                        class_student_association.c.id_class == target_class_id,
                        class_student_association.c.id_student == target_student_id,
                    )
                    .first()
                )
                if not enrolled:
                    raise ValueError("Siswa tidak terdaftar pada kelas yang dipilih.")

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
        elif self._is_parent(user_payload):
            parent_student_ids = self._get_parent_student_ids(db, user_payload)
            if letter.id_student not in parent_student_ids:
                raise ValueError("Akses ditolak: Anda hanya dapat membatalkan surat izin siswa yang tertaut.")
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


    def export_kesiswaan_excel(
        self,
        db: Session,
        id_school_information: str,
        id_class: Optional[str] = None,
        semester: str = "ALL",
        user_payload: Optional[Dict[str, Any]] = None,
    ) -> bytes:
        """Export Rekapitulasi Kehadiran Siswa (.xlsx) dengan Sheet Rekap Siswa & Grafik Absensi Bulanan."""
        from io import BytesIO
        from openpyxl import Workbook
        from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
        from openpyxl.chart import BarChart, Reference

        dashboard = self.get_kesiswaan_dashboard(
            db,
            id_school_information=id_school_information,
            id_class=id_class,
            semester=semester,
            user_payload=user_payload,
        )

        wb = Workbook()
        thin_side = Side(style="thin", color="000000")
        cell_border = Border(left=thin_side, right=thin_side, top=thin_side, bottom=thin_side)

        # ── SHEET 1: REKAP SISWA ─────────────────────────────────────────────
        ws1 = wb.active
        ws1.title = "Rekap Kehadiran Siswa"

        kelas_label = "Semua Kelas"
        sel_cls_id = dashboard.get("selected_class_id")
        if sel_cls_id and sel_cls_id != "ALL":
            found_cls = next((c for c in dashboard.get("classes", []) if c["id_class"] == sel_cls_id), None)
            if found_cls:
                kelas_label = found_cls["name"]

        periode_label = dashboard.get("periode") or "-"
        sem_label = dashboard.get("semester") or "ALL"
        sem_suffix = f" ({sem_label})" if sem_label in ("GANJIL", "GENAP") else ""

        ws1["A2"] = "REKAPITULASI KEHADIRAN SISWA"
        ws1["A2"].font = Font(name="Calibri", size=13, bold=True)
        ws1["A4"] = f"KELAS          : {kelas_label}"
        ws1["A4"].font = Font(name="Calibri", size=11, bold=True)
        ws1["F4"] = f"TAHUN PELAJARAN {periode_label}{sem_suffix}"
        ws1["F4"].font = Font(name="Calibri", size=11, bold=True)

        header_fill = PatternFill(start_color="00B0F0", end_color="00B0F0", fill_type="solid")
        header_font = Font(name="Calibri", size=11, bold=True, color="000000")
        center_align = Alignment(horizontal="center", vertical="center")
        left_align = Alignment(horizontal="left", vertical="center")

        ws1["A5"] = "NO"
        ws1["B5"] = "NIS"
        ws1["C5"] = "NISN"
        ws1["D5"] = "NAMA"
        ws1["E5"] = "L/P"
        ws1["F5"] = "JUMLAH"
        ws1["F6"] = "I"
        ws1["G6"] = "S"
        ws1["H6"] = "A"

        for col_letter in ("A", "B", "C", "D", "E"):
            ws1.merge_cells(f"{col_letter}5:{col_letter}6")
        ws1.merge_cells("F5:H5")

        for r in (5, 6):
            for c in range(1, 9):
                cell = ws1.cell(row=r, column=c)
                cell.fill = header_fill
                cell.font = header_font
                cell.alignment = center_align
                cell.border = cell_border

        students = dashboard.get("student_recap", [])
        row_idx = 7
        for st in students:
            vals = [
                st.get("no"),
                st.get("nis") or "-",
                st.get("nisn") or "0",
                st.get("name") or "-",
                st.get("gender") or "-",
                st.get("izin") if st.get("izin", 0) > 0 else "-",
                st.get("sakit") if st.get("sakit", 0) > 0 else "-",
                st.get("alpa") if st.get("alpa", 0) > 0 else "-",
            ]
            for col_i, v in enumerate(vals, start=1):
                c = ws1.cell(row=row_idx, column=col_i, value=v)
                c.border = cell_border
                c.font = Font(name="Calibri", size=10)
                c.alignment = left_align if col_i == 4 else center_align
            row_idx += 1

        col_widths_1 = {"A": 6, "B": 13, "C": 14, "D": 32, "E": 7, "F": 8, "G": 8, "H": 8}
        for col_l, w in col_widths_1.items():
            ws1.column_dimensions[col_l].width = w

        # ── SHEET 2: GRAFIK ABSENSI SISWA ────────────────────────────────────
        ws2 = wb.create_sheet(title="Grafik Absensi")
        ws2.merge_cells("F1:M1")
        ws2["F1"] = "GRAFIK ABSENSI SISWA"
        ws2["F1"].font = Font(name="Calibri", size=16, bold=True, color="C00000")
        ws2["F1"].alignment = center_align

        green_fill = PatternFill(start_color="92D050", end_color="92D050", fill_type="solid")
        orange_fill = PatternFill(start_color="ED7D31", end_color="ED7D31", fill_type="solid")
        blue_fill = PatternFill(start_color="5B9BD5", end_color="5B9BD5", fill_type="solid")
        lime_fill = PatternFill(start_color="A9D08E", end_color="A9D08E", fill_type="solid")
        cyan_fill = PatternFill(start_color="00B0F0", end_color="00B0F0", fill_type="solid")

        ws2["B3"] = "BULAN"
        ws2.merge_cells("B3:B4")
        ws2["C3"] = "JUMLAH ABSEN"
        ws2.merge_cells("C3:F3")
        ws2["C4"] = "I"
        ws2["D4"] = "S"
        ws2["E4"] = "A"
        ws2["F4"] = "JUMLAH"

        for r in (3, 4):
            for c in range(2, 7):
                cell = ws2.cell(row=r, column=c)
                cell.fill = green_fill
                cell.font = Font(name="Calibri", size=10, bold=True)
                cell.alignment = center_align
                cell.border = cell_border

        monthly = dashboard.get("monthly_recap", [])
        m_start = 5
        m_row = m_start
        for item in monthly:
            c_month = ws2.cell(row=m_row, column=2, value=item.get("label") or item.get("short_label"))
            c_month.font = Font(name="Calibri", size=10)
            c_month.alignment = left_align
            c_month.border = cell_border

            c_i = ws2.cell(row=m_row, column=3, value=int(item.get("izin", 0)))
            c_i.fill = orange_fill
            c_i.alignment = center_align
            c_i.border = cell_border
            c_i.number_format = '0;-0;"-";@'

            c_s = ws2.cell(row=m_row, column=4, value=int(item.get("sakit", 0)))
            c_s.fill = blue_fill
            c_s.alignment = center_align
            c_s.border = cell_border
            c_s.number_format = '0;-0;"-";@'

            c_a = ws2.cell(row=m_row, column=5, value=int(item.get("alpa", 0)))
            c_a.fill = lime_fill
            c_a.alignment = center_align
            c_a.border = cell_border
            c_a.number_format = '0;-0;"-";@'

            c_jml = ws2.cell(row=m_row, column=6, value=f"=SUM(C{m_row}:E{m_row})")
            c_jml.fill = cyan_fill
            c_jml.font = Font(name="Calibri", size=10, bold=True)
            c_jml.alignment = center_align
            c_jml.border = cell_border

            m_row += 1

        if monthly:
            from openpyxl.chart import Series
            from openpyxl.chart.axis import ChartLines
            from openpyxl.chart.shapes import GraphicalProperties

            chart = BarChart()
            chart.type = "col"
            chart.style = 10
            chart.grouping = "stacked"
            chart.overlap = 100
            chart.gapWidth = 100
            chart.title = "GRAFIK ABSENSI SISWA"
            chart.title.overlay = False

            chart.legend.position = "b"
            chart.legend.overlay = False

            chart.x_axis.delete = False
            chart.y_axis.delete = False
            chart.x_axis.tickLblPos = "low"
            chart.y_axis.tickLblPos = "nextTo"
            chart.y_axis.scaling.min = 0
            gl = ChartLines()
            gl.spPr = GraphicalProperties()
            gl.spPr.ln.solidFill = "D9D9D9"
            chart.y_axis.majorGridlines = gl

            chart.width = 22
            chart.height = 12

            cats_ref = Reference(ws2, min_col=2, min_row=5, max_row=m_row - 1)
            series_specs = [
                (3, "JUMLAH ABSEN I", "4BACC6"),
                (4, "JUMLAH ABSEN S", "C0504D"),
                (5, "JUMLAH ABSEN A", "9BBB59"),
                (6, "JUMLAH ABSEN JUMLAH", "8064A2"),
            ]
            for col_idx, s_title, hex_color in series_specs:
                vals_ref = Reference(ws2, min_col=col_idx, min_row=5, max_row=m_row - 1)
                s = Series(vals_ref, title=s_title)
                s.graphicalProperties.solidFill = hex_color
                s.graphicalProperties.line.noFill = True
                chart.series.append(s)

            chart.set_categories(cats_ref)
            ws2.add_chart(chart, "H3")

        col_widths_2 = {"B": 16, "C": 8, "D": 8, "E": 8, "F": 10}
        for col_l, w in col_widths_2.items():
            ws2.column_dimensions[col_l].width = w

        buf = BytesIO()
        wb.save(buf)
        return buf.getvalue()

    def public_check_attendance(
        self,
        db: Session,
        query: str,
    ) -> Dict[str, Any]:
        """Pencarian publik rekap kehadiran siswa berdasarkan NIK atau NISN (untuk Landing Page)."""
        self._ensure_table(db)
        q_clean = (query or "").strip()
        if not q_clean:
            raise ValueError("NIK atau NISN wajib diisi.")

        student = (
            db.query(StudentModel)
            .filter(
                StudentModel.deleted_at.is_(None),
                or_(
                    StudentModel.nisn == q_clean,
                    StudentModel.nik == q_clean,
                ),
            )
            .first()
        )
        if not student:
            raise ValueError(
                f"Siswa dengan NIK/NISN '{q_clean}' tidak ditemukan dalam sistem."
            )

        active_school = (
            db.query(SchoolInformationModel)
            .filter(
                SchoolInformationModel.deleted_at.is_(None),
                SchoolInformationModel.status.is_(True),
            )
            .order_by(SchoolInformationModel.created_at.desc())
            .first()
        )
        if not active_school:
            active_school = (
                db.query(SchoolInformationModel)
                .filter(SchoolInformationModel.deleted_at.is_(None))
                .order_by(SchoolInformationModel.created_at.desc())
                .first()
            )

        periode_label = active_school.periode if active_school and active_school.periode else "-"
        school_name = active_school.name_school if active_school and active_school.name_school else "SMK Xaverius Palembang"

        student_classes = (
            db.query(ClassModel)
            .join(
                class_student_association,
                ClassModel.id_class == class_student_association.c.id_class,
            )
            .filter(
                class_student_association.c.id_student == student.id,
                ClassModel.deleted_at.is_(None),
            )
            .order_by(ClassModel.created_at.desc())
            .all()
        )

        class_name = "-"
        if active_school and student_classes:
            matched = next(
                (c for c in student_classes if c.id_school_information == active_school.id_school_information),
                None,
            )
            class_name = matched.name if matched and matched.name else (student_classes[0].name or "-")
        elif student_classes:
            class_name = student_classes[0].name or "-"

        base_query = db.query(DailyStudentAttendanceModel).filter(
            DailyStudentAttendanceModel.id_student == student.id,
            DailyStudentAttendanceModel.deleted_at.is_(None),
        )
        records = []
        if active_school:
            records = (
                base_query.filter(
                    DailyStudentAttendanceModel.id_school_information == active_school.id_school_information
                )
                .order_by(DailyStudentAttendanceModel.date.desc())
                .all()
            )
        if not records:
            records = base_query.order_by(DailyStudentAttendanceModel.date.desc()).all()

        hadir = izin = sakit = alpa = 0
        for r in records:
            code = (r.status or "HADIR").upper()
            if code == "HADIR":
                hadir += 1
            elif code == "IZIN":
                izin += 1
            elif code == "SAKIT":
                sakit += 1
            elif code == "ALPA":
                alpa += 1

        total_absent = izin + sakit + alpa
        total_recorded = hadir + total_absent
        attendance_pct = round((hadir / total_recorded) * 100, 1) if total_recorded > 0 else None

        if total_recorded == 0 or attendance_pct is None:
            evaluation = {
                "status_category": "NO_DATA",
                "status_label": "Belum Ada Catatan Presensi",
                "threshold_pct": 95,
                "is_below_threshold": False,
                "recommendation_title": "Belum Ada Data Kehadiran Harian",
                "recommendation_message": (
                    "Belum terdapat catatan presensi harian untuk siswa ini pada periode aktif. "
                    "Orang tua dapat memantau jadwal dan pengumuman melalui Portal Orang Tua."
                ),
                "action_items": [
                    "Pastikan siswa aktif mengikuti jadwal kelas pada periode berjalan.",
                    "Masuk ke Portal Orang Tua untuk memantau perkembangan presensi harian.",
                ],
            }
        elif attendance_pct < 75:
            evaluation = {
                "status_category": "CRITICAL",
                "status_label": "Perhatian Khusus (< 75%)",
                "threshold_pct": 95,
                "is_below_threshold": True,
                "recommendation_title": "Keputusan Orang Tua Diperlukan — Kehadiran Kritis",
                "recommendation_message": (
                    f"Tingkat kehadiran siswa saat ini {attendance_pct}%, jauh di bawah standar minimal sekolah (95%). "
                    "Kondisi ini memerlukan tindak lanjut segera dari orang tua/wali agar tidak menghambat evaluasi belajar."
                ),
                "action_items": [
                    "Segera hubungi Wali Kelas atau Bagian Kesiswaan untuk konsultasi dan konfirmasi kehadiran siswa.",
                    "Kirimkan surat keterangan resmi (sakit/izin) melalui Portal Orang Tua apabila ada ketidakhadiran yang sah.",
                    "Lakukan pendampingan dan pengawasan kedisiplinan harian bersama pihak sekolah.",
                ],
            }
        elif attendance_pct < 95:
            actions = [
                f"Evaluasi penyebab ketidakhadiran siswa (Sakit: {sakit}, Izin: {izin}, Alpa: {alpa}).",
            ]
            if alpa > 0:
                actions.append(
                    f"Terdapat {alpa} hari Tanpa Keterangan (Alpa). Segera konfirmasi ke Wali Kelas atau ajukan surat izin di Portal Orang Tua."
                )
            else:
                actions.append(
                    "Koordinasikan dengan Wali Kelas untuk menjaga siswa mengejar materi yang tertinggal."
                )
            actions.append(
                "Masuk ke Portal Orang Tua untuk melihat riwayat harian dan mengirimkan surat izin digital."
            )
            evaluation = {
                "status_category": "WARNING",
                "status_label": "Di Bawah Target (< 95%)",
                "threshold_pct": 95,
                "is_below_threshold": True,
                "recommendation_title": "Perhatian Orang Tua — Kehadiran Di Bawah 95%",
                "recommendation_message": (
                    f"Persentase kehadiran siswa saat ini {attendance_pct}% (di bawah target minimal kedisiplinan sekolah 95%). "
                    "Orang tua diharapkan segera mengambil langkah tindak lanjut agar kehadiran siswa kembali optimal."
                ),
                "action_items": actions,
            }
        else:
            evaluation = {
                "status_category": "GOOD",
                "status_label": "Sangat Baik (≥ 95%)",
                "threshold_pct": 95,
                "is_below_threshold": False,
                "recommendation_title": "Kehadiran Memenuhi Standar Sekolah",
                "recommendation_message": (
                    f"Persentase kehadiran siswa ({attendance_pct}%) telah memenuhi standar kedisiplinan minimal sekolah (95%). "
                    "Pertahankan konsistensi kehadiran siswa."
                ),
                "action_items": [
                    "Tetap pantau riwayat presensi harian siswa secara berkala melalui Portal Orang Tua.",
                ],
            }

        nik_val = (student.nik or "").strip()
        nik_masked = (
            f"{nik_val[:4]}{'*' * max(len(nik_val) - 8, 4)}{nik_val[-4:]}"
            if len(nik_val) >= 8
            else (nik_val or None)
        )

        nisn_val = (student.nisn or "").strip()
        nisn_masked = (
            f"{nisn_val[:3]}{'*' * max(len(nisn_val) - 6, 3)}{nisn_val[-3:]}"
            if len(nisn_val) >= 6
            else (f"{nisn_val[:2]}{'*' * max(len(nisn_val) - 2, 2)}" if nisn_val else "-")
        )

        raw_full_name = f"{student.first_name} {student.last_name or ''}".strip()
        masked_name_parts = []
        for part in raw_full_name.split():
            if len(part) <= 1:
                masked_name_parts.append("*")
            elif len(part) == 2:
                masked_name_parts.append(part[0] + "*")
            else:
                masked_name_parts.append(part[:2] + "*" * (len(part) - 2))
        name_masked = " ".join(masked_name_parts) if masked_name_parts else "-"

        recent_records = [
            {
                "date": r.date.isoformat() if r.date else "-",
                "day": r.day or "-",
                "status": (r.status or "HADIR").upper(),
                "notes": r.notes or "",
            }
            for r in records[:5]
        ]

        return {
            "student": {
                "name": name_masked,
                "nisn": nisn_masked,
                "nik_masked": nik_masked,
                "class_name": class_name,
                "school_name": school_name,
                "periode": periode_label,
            },
            "summary": {
                "hadir": hadir,
                "izin": izin,
                "sakit": sakit,
                "alpa": alpa,
                "total_absent": total_absent,
                "total_recorded": total_recorded,
                "attendance_pct": attendance_pct,
            },
            "evaluation": evaluation,
            "recent_records": recent_records,
        }

    # ─── Dashboard Pembimbing Konseling (Siswa Kehadiran < 95%) ────────────────

    def _serialize_counseling_follow_up(self, item: CounselingFollowUpModel) -> Dict[str, Any]:
        return {
            "id": item.id,
            "id_student": item.id_student,
            "id_school_information": item.id_school_information,
            "attendance_pct": item.attendance_pct,
            "problem_note": item.problem_note,
            "action_plan": item.action_plan,
            "follow_up_status": item.follow_up_status,
            "counselor_id": item.counselor_id,
            "counselor_name": item.counselor_name or "-",
            "created_at": str(item.created_at) if item.created_at else None,
            "updated_at": str(item.updated_at) if item.updated_at else None,
        }

    def get_counseling_dashboard(
        self,
        db: Session,
        id_school_information: str,
        id_class: Optional[str] = None,
        semester: str = "ALL",
        user_payload: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """Dashboard Pembimbing Konseling: siswa dengan kehadiran < 95% (Buku Induk maupun Presensi Guru/Mapel)."""
        self._ensure_table(db)
        base_data = self.get_kesiswaan_dashboard(
            db,
            id_school_information=id_school_information,
            id_class=id_class,
            semester=semester,
            user_payload=user_payload,
        )
        all_students = base_data.get("student_recap") or []
        sem_norm = (semester or "ALL").strip().upper()

        # Agregasi presensi dari Guru (StudentAttendanceModel) termasuk siswa kelas yg tidak scan (ALPA)
        all_student_ids = [s["id_student"] for s in all_students]
        guru_stats_map: Dict[str, Dict[str, Any]] = {}
        guru_subjects_map: Dict[str, Dict[tuple, Dict[str, Any]]] = {}

        if all_student_ids:
            # Peta id_class -> set(id_student) untuk kelas yang sedang dipantau
            target_class_ids = (
                [id_class]
                if id_class and id_class != "ALL"
                else [c["id_class"] for c in (base_data.get("classes") or [])]
            )
            class_student_sets: Dict[str, set] = {}
            for cid in target_class_ids:
                cls_stus = self.repository.get_students_by_class_id(db, cid)
                class_student_sets[cid] = {st.id for st in cls_stus}

            guru_q = db.query(StudentAttendanceModel).filter(
                StudentAttendanceModel.id_school_information == id_school_information,
                StudentAttendanceModel.id_class.in_(list(class_student_sets.keys())),
            )

            # Kelompokkan per sesi (id_class, date, subject_name, jp, teacher_name)
            session_records: Dict[tuple, Dict[str, str]] = {}
            for r in guru_q.all():
                if r.date:
                    if sem_norm == "GANJIL" and r.date.month < 7:
                        continue
                    if sem_norm == "GENAP" and r.date.month >= 7:
                        continue
                sess_key = (
                    r.id_class,
                    r.date,
                    r.subject_name or "-",
                    r.jp or "",
                    r.teacher_name or "-",
                )
                session_records.setdefault(sess_key, {})[r.id_student] = (r.status or "HADIR").upper()

            for (c_id, _dt, subj_name, _jp, t_name), rec_map in session_records.items():
                cls_st_ids = class_student_sets.get(c_id, set()) | set(rec_map.keys())
                subj_key = (subj_name, t_name)
                for sid in cls_st_ids:
                    if sid not in all_student_ids:
                        continue
                    st_bucket = guru_stats_map.setdefault(
                        sid, {"hadir": 0, "sakit": 0, "izin": 0, "alpa": 0}
                    )
                    subj_bucket = guru_subjects_map.setdefault(sid, {}).setdefault(
                        subj_key,
                        {
                            "subject_name": subj_name,
                            "teacher_name": t_name,
                            "hadir": 0,
                            "sakit": 0,
                            "izin": 0,
                            "alpa": 0,
                        },
                    )
                    code = rec_map.get(sid, "ALPA")
                    if code == "HADIR":
                        st_bucket["hadir"] += 1
                        subj_bucket["hadir"] += 1
                    elif code == "SAKIT":
                        st_bucket["sakit"] += 1
                        subj_bucket["sakit"] += 1
                    elif code == "IZIN":
                        st_bucket["izin"] += 1
                        subj_bucket["izin"] += 1
                    else:
                        st_bucket["alpa"] += 1
                        subj_bucket["alpa"] += 1

        def _calc_weighted_pct(h: int, s: int, i: int, a: int) -> Optional[float]:
            tot = h + s + i + a
            if tot <= 0:
                return None
            poin = h * 1.0 + s * 1.0 + i * 0.5
            return round((poin / tot) * 100.0, 1)

        enriched_flagged = []
        for s in all_students:
            sid = s["id_student"]
            bi_pct = s.get("attendance_pct")

            g_raw = guru_stats_map.get(sid, {"hadir": 0, "sakit": 0, "izin": 0, "alpa": 0})
            g_tot = g_raw["hadir"] + g_raw["sakit"] + g_raw["izin"] + g_raw["alpa"]
            g_pct = _calc_weighted_pct(
                g_raw["hadir"], g_raw["sakit"], g_raw["izin"], g_raw["alpa"]
            )

            subj_list = []
            for subj_val in guru_subjects_map.get(sid, {}).values():
                st_tot = subj_val["hadir"] + subj_val["sakit"] + subj_val["izin"] + subj_val["alpa"]
                st_pct = _calc_weighted_pct(
                    subj_val["hadir"], subj_val["sakit"], subj_val["izin"], subj_val["alpa"]
                )
                subj_list.append({
                    **subj_val,
                    "total_recorded": st_tot,
                    "attendance_pct": st_pct,
                })
            subj_list.sort(key=lambda x: float(x["attendance_pct"] if x["attendance_pct"] is not None else 100.0))

            is_bi_low = bi_pct is not None and float(bi_pct) < 95.0
            is_guru_low = g_pct is not None and float(g_pct) < 95.0
            if not is_bi_low and not is_guru_low:
                continue

            min_pct_candidates = [float(p) for p in (bi_pct, g_pct) if p is not None]
            effective_min_pct = min(min_pct_candidates) if min_pct_candidates else 0.0

            enriched_flagged.append({
                **s,
                "effective_min_pct": effective_min_pct,
                "buku_induk_summary": {
                    "hadir": s.get("hadir", 0),
                    "sakit": s.get("sakit", 0),
                    "izin": s.get("izin", 0),
                    "alpa": s.get("alpa", 0),
                    "total_recorded": s.get("total_recorded", 0),
                    "attendance_pct": bi_pct,
                },
                "guru_summary": {
                    "hadir": g_raw["hadir"],
                    "sakit": g_raw["sakit"],
                    "izin": g_raw["izin"],
                    "alpa": g_raw["alpa"],
                    "total_recorded": g_tot,
                    "attendance_pct": g_pct,
                },
                "guru_subjects": subj_list,
            })

        enriched_flagged.sort(key=lambda x: float(x.get("effective_min_pct") or 0.0))

        student_ids = list({s["id_student"] for s in enriched_flagged})
        # Juga kumpulkan id_student yang punya subject < 95% (jika ada)
        follow_ups_by_student: Dict[str, List[Dict[str, Any]]] = {}
        leave_letters_by_student: Dict[str, List[Dict[str, Any]]] = {}

        if student_ids:
            notes = (
                db.query(CounselingFollowUpModel)
                .filter(
                    CounselingFollowUpModel.id_school_information == id_school_information,
                    CounselingFollowUpModel.id_student.in_(student_ids),
                )
                .order_by(CounselingFollowUpModel.created_at.desc())
                .all()
            )
            for n in notes:
                follow_ups_by_student.setdefault(n.id_student, []).append(
                    self._serialize_counseling_follow_up(n)
                )

        # Histori surat izin untuk seluruh siswa di kelas/tahun ajaran terpilih
        leave_q = db.query(LeaveLetterModel).filter(
            LeaveLetterModel.id_school_information == id_school_information
        )
        if id_class and id_class != "ALL":
            leave_q = leave_q.filter(LeaveLetterModel.id_class == id_class)

        leave_rows = leave_q.order_by(LeaveLetterModel.created_at.desc()).all()
        leave_letters_out: List[Dict[str, Any]] = []
        for lr in leave_rows:
            st_obj = lr.student
            cls_obj = lr.class_
            lt_obj = lr.letter_type
            item_lr = {
                "id": lr.id_leave_letter,
                "id_student": lr.id_student,
                "student_name": f"{st_obj.first_name} {st_obj.last_name or ''}".strip() if st_obj else "-",
                "nis": st_obj.nis if st_obj else "-",
                "class_name": cls_obj.name if cls_obj else "-",
                "letter_type_name": lt_obj.name if lt_obj else "-",
                "attendance_status": lt_obj.attendance_status if lt_obj else "IZIN",
                "start_date": lr.start_date.isoformat() if lr.start_date else "",
                "end_date": lr.end_date.isoformat() if lr.end_date else "",
                "reason": lr.reason or "",
                "status": lr.status or "Menunggu",
                "rejection_reason": lr.rejection_reason or "",
                "proof_file_url": lr.proof_file_url or "",
                "submitted_by_name": lr.submitted_by_name or "-",
                "verified_by_name": lr.verified_by_name or "-",
                "created_at": str(lr.created_at) if lr.created_at else None,
            }
            leave_letters_out.append(item_lr)
            leave_letters_by_student.setdefault(lr.id_student, []).append(item_lr)

        students_out = []
        buku_induk_students = []
        subject_records = []
        status_counts = {
            "Perlu Penanganan": 0,
            "Dalam Konseling": 0,
            "Pemanggilan Orang Tua": 0,
            "Selesai": 0,
        }
        for s in enriched_flagged:
            sid = s["id_student"]
            hist = follow_ups_by_student.get(sid, [])
            lr_hist = leave_letters_by_student.get(sid, [])
            latest = hist[0] if hist else None
            cur_status = latest["follow_up_status"] if latest else "Perlu Penanganan"
            if cur_status in status_counts:
                status_counts[cur_status] += 1
            else:
                status_counts["Perlu Penanganan"] += 1

            enriched_row = {
                **s,
                "latest_status": cur_status,
                "latest_problem_note": latest["problem_note"] if latest else "",
                "latest_action_plan": latest["action_plan"] if latest else "",
                "latest_updated_at": latest["created_at"] if latest else None,
                "follow_ups": hist,
                "leave_letters": lr_hist,
            }
            students_out.append(enriched_row)

            bi_pct = (s.get("buku_induk_summary") or {}).get("attendance_pct")
            if bi_pct is not None and float(bi_pct) < 95.0:
                buku_induk_students.append(enriched_row)

            for sub in s.get("guru_subjects") or []:
                sub_pct = sub.get("attendance_pct")
                if sub_pct is not None and float(sub_pct) < 95.0:
                    subject_records.append({
                        "id_student": sid,
                        "nis": s.get("nis", "-"),
                        "name": s.get("name", "-"),
                        "class_name": s.get("class_name", "-"),
                        "subject_name": sub.get("subject_name", "-"),
                        "teacher_name": sub.get("teacher_name", "-"),
                        "hadir": sub.get("hadir", 0),
                        "sakit": sub.get("sakit", 0),
                        "izin": sub.get("izin", 0),
                        "alpa": sub.get("alpa", 0),
                        "total_recorded": sub.get("total_recorded", 0),
                        "attendance_pct": sub_pct,
                        "latest_status": cur_status,
                        "latest_problem_note": latest["problem_note"] if latest else "",
                        "latest_action_plan": latest["action_plan"] if latest else "",
                        "follow_ups": hist,
                        "leave_letters": lr_hist,
                        "student_ref": enriched_row,
                    })

        subject_records.sort(key=lambda x: float(x.get("attendance_pct") or 0.0))

        return {
            "periode": base_data.get("periode", ""),
            "semester": base_data.get("semester", "ALL"),
            "classes": base_data.get("classes", []),
            "selected_class_id": base_data.get("selected_class_id", ""),
            "total_monitored": len(students_out),
            "status_counts": status_counts,
            "students": students_out,
            "buku_induk_students": buku_induk_students,
            "subject_records": subject_records,
            "leave_letters": leave_letters_out,
        }

    def create_counseling_follow_up(
        self,
        db: Session,
        dto: CounselingFollowUpCreateDto,
        user_payload: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        self._ensure_table(db)
        student = (
            db.query(StudentModel)
            .filter(StudentModel.id == dto.id_student, StudentModel.deleted_at.is_(None))
            .first()
        )
        if not student:
            raise ValueError("Data siswa tidak ditemukan.")

        actor_id = user_payload.get("sub") if user_payload else None
        actor_name = (
            (user_payload.get("name") or user_payload.get("username") or "Pembimbing Konseling")
            if user_payload
            else "Pembimbing Konseling"
        )
        rec = CounselingFollowUpModel(
            id_student=dto.id_student,
            id_school_information=dto.id_school_information,
            attendance_pct=dto.attendance_pct,
            problem_note=dto.problem_note.strip(),
            action_plan=dto.action_plan.strip(),
            follow_up_status=(dto.follow_up_status or "Perlu Penanganan").strip(),
            counselor_id=actor_id,
            counselor_name=actor_name,
        )
        db.add(rec)
        db.commit()
        db.refresh(rec)
        return self._serialize_counseling_follow_up(rec)

    def update_counseling_follow_up(
        self,
        db: Session,
        follow_up_id: str,
        dto: CounselingFollowUpUpdateDto,
    ) -> Dict[str, Any]:
        self._ensure_table(db)
        rec = (
            db.query(CounselingFollowUpModel)
            .filter(CounselingFollowUpModel.id == follow_up_id)
            .first()
        )
        if not rec:
            raise ValueError("Catatan konseling tidak ditemukan.")
        if dto.problem_note is not None and dto.problem_note.strip():
            rec.problem_note = dto.problem_note.strip()
        if dto.action_plan is not None and dto.action_plan.strip():
            rec.action_plan = dto.action_plan.strip()
        if dto.follow_up_status is not None and dto.follow_up_status.strip():
            rec.follow_up_status = dto.follow_up_status.strip()
        db.commit()
        db.refresh(rec)
        return self._serialize_counseling_follow_up(rec)

    def _get_class_and_signers(
        self,
        db: Session,
        id_class: str,
        id_school_information: str,
    ) -> Dict[str, str]:
        cls_obj = db.query(ClassModel).filter(ClassModel.id == id_class).first()
        class_name = cls_obj.name if cls_obj else "-"

        school_info = (
            db.query(SchoolInformationModel)
            .filter(SchoolInformationModel.id == id_school_information)
            .first()
        )
        periode = school_info.periode if school_info else ""

        wali_name = "-"
        guardian_id = cls_obj.id_class_guardian if cls_obj else None
        if not guardian_id:
            cd = (
                db.query(ClassDetailModel)
                .filter(
                    ClassDetailModel.id_class == id_class,
                    ClassDetailModel.id_school_information == id_school_information,
                    ClassDetailModel.deleted_at.is_(None),
                )
                .first()
            )
            if cd:
                guardian_id = cd.id_class_guardian
        if guardian_id:
            emp = (
                db.query(EmployeeModel)
                .filter(EmployeeModel.id == guardian_id, EmployeeModel.deleted_at.is_(None))
                .first()
            )
            if emp:
                wali_name = f"{emp.first_name} {emp.last_name or ''}".strip()

        kepsek_name = "-"
        kepsek_user = (
            db.query(UserModel)
            .join(UserModel.roles)
            .filter(RoleModel.name.ilike("%kepala%sekolah%"))
            .first()
        )
        if kepsek_user:
            kepsek_emp = (
                db.query(EmployeeModel)
                .filter(EmployeeModel.user_id == kepsek_user.id, EmployeeModel.deleted_at.is_(None))
                .first()
            )
            if kepsek_emp:
                kepsek_name = f"{kepsek_emp.first_name} {kepsek_emp.last_name or ''}".strip()
            else:
                kepsek_name = kepsek_user.full_name or kepsek_user.username or "-"

        return {
            "class_name": class_name,
            "periode": periode,
            "wali_kelas": wali_name,
            "kepala_sekolah": kepsek_name,
        }

    @staticmethod
    def _set_cell_margins(cell, top=40, bottom=40, left=60, right=60):
        from docx.oxml import OxmlElement
        from docx.oxml.ns import qn

        tcPr = cell._tc.get_or_add_tcPr()
        tcMar = OxmlElement("w:tcMar")
        for m, val in [("top", top), ("bottom", bottom), ("left", left), ("right", right)]:
            node = OxmlElement(f"w:{m}")
            node.set(qn("w:w"), str(val))
            node.set(qn("w:type"), "dxa")
            tcMar.append(node)
        tcPr.append(tcMar)

    @staticmethod
    def _remove_table_borders(table):
        from docx.oxml import OxmlElement
        from docx.oxml.ns import qn

        tblPr = table._tbl.tblPr
        borders = OxmlElement("w:tblBorders")
        for b_name in ("top", "left", "bottom", "right", "insideH", "insideV"):
            b = OxmlElement(f"w:{b_name}")
            b.set(qn("w:val"), "none")
            borders.append(b)
        tblPr.append(borders)

    def export_monthly_ledger_docx(
        self,
        db: Session,
        id_school_information: str,
        id_class: str,
        year: int,
        month: int,
        user_payload: Optional[Dict[str, Any]] = None,
    ) -> Tuple[bytes, str]:
        """Export Format 1: BUKU ABSENSI MURID (Bulanan tanggal 1-31)."""
        from docx import Document
        from docx.shared import Inches, Pt
        from docx.enum.text import WD_ALIGN_PARAGRAPH
        from docx.enum.table import WD_TABLE_ALIGNMENT, WD_ALIGN_VERTICAL
        from docx.enum.section import WD_ORIENT

        ledger = self.get_monthly_ledger(
            db, id_school_information, id_class, year, month, user_payload
        )
        meta = self._get_class_and_signers(db, id_class, id_school_information)
        months_id = [
            "", "JANUARI", "FEBRUARI", "MARET", "APRIL", "MEI", "JUNI",
            "JULI", "AGUSTUS", "SEPTEMBER", "OKTOBER", "NOVEMBER", "DESEMBER",
        ]
        month_name = months_id[month] if 1 <= month <= 12 else str(month)
        max_days = ledger.get("days_in_month", 31)
        rows = ledger.get("rows", [])
        effective_days = ledger.get("effective_days", [])

        doc = Document()
        sec = doc.sections[0]
        sec.orientation = WD_ORIENT.LANDSCAPE
        sec.page_width = Inches(11.69)
        sec.page_height = Inches(8.27)
        sec.top_margin = Inches(0.4)
        sec.bottom_margin = Inches(0.35)
        sec.left_margin = Inches(0.35)
        sec.right_margin = Inches(0.35)

        p_title = doc.add_paragraph()
        p_title.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p_title.paragraph_format.space_after = Pt(6)
        r_t = p_title.add_run("BUKU ABSENSI MURID")
        r_t.bold = True
        r_t.font.size = Pt(14)

        info_tbl = doc.add_table(rows=1, cols=2)
        info_tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
        self._remove_table_borders(info_tbl)
        p_l = info_tbl.rows[0].cells[0].paragraphs[0]
        r_l = p_l.add_run(f"BULAN : {month_name} {year}")
        r_l.bold = True
        r_l.font.size = Pt(9.5)
        p_r = info_tbl.rows[0].cells[1].paragraphs[0]
        p_r.alignment = WD_ALIGN_PARAGRAPH.RIGHT
        r_r = p_r.add_run(f"KELAS : {meta['class_name']}")
        r_r.bold = True
        r_r.font.size = Pt(9.5)

        total_cols = 4 + 31 + 4 + 1
        table = doc.add_table(rows=2, cols=total_cols)
        table.style = "Table Grid"
        table.alignment = WD_TABLE_ALIGNMENT.CENTER

        for c_idx in (0, 1, 2, 3, 39):
            table.rows[0].cells[c_idx].merge(table.rows[1].cells[c_idx])
        table.rows[0].cells[4].merge(table.rows[0].cells[34])
        table.rows[0].cells[35].merge(table.rows[0].cells[38])

        def _set_hdr(cell, text, size=8):
            cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
            self._set_cell_margins(cell, top=25, bottom=25, left=20, right=20)
            p = cell.paragraphs[0]
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            p.paragraph_format.space_before = Pt(0)
            p.paragraph_format.space_after = Pt(0)
            r = p.add_run(text)
            r.bold = True
            r.font.size = Pt(size)

        _set_hdr(table.rows[0].cells[0], "No.", 8)
        _set_hdr(table.rows[0].cells[1], "No.\nInduk", 7.5)
        _set_hdr(table.rows[0].cells[2], "Nama Murid", 8)
        _set_hdr(table.rows[0].cells[3], "L/P", 8)
        _set_hdr(table.rows[0].cells[4], "T A N G G A L", 8.5)
        _set_hdr(table.rows[0].cells[35], "Absen", 8)
        _set_hdr(table.rows[0].cells[39], "Ket", 8)

        for d in range(1, 32):
            _set_hdr(table.rows[1].cells[3 + d], str(d), 7)
        for offset, lbl in enumerate(["S", "I", "A", "Jml"]):
            _set_hdr(table.rows[1].cells[35 + offset], lbl, 7.5)

        col_widths = (
            [Inches(0.3), Inches(0.55), Inches(1.45), Inches(0.3)]
            + [Inches(0.2)] * 31
            + [Inches(0.24), Inches(0.24), Inches(0.24), Inches(0.3), Inches(1.15)]
        )

        total_s = 0
        total_i = 0
        total_a = 0

        for r_data in rows:
            rc = table.add_row().cells
            total_s += int(r_data.get("sakit") or 0)
            total_i += int(r_data.get("izin") or 0)
            total_a += int(r_data.get("alpa") or 0)

            vals = [
                str(r_data.get("no", "")),
                str(r_data.get("nis", "")),
                str(r_data.get("name", "")),
                str(r_data.get("gender", "-")),
            ]
            days_map = r_data.get("days") or {}
            for d in range(1, 32):
                if d > max_days:
                    vals.append("")
                else:
                    code = days_map.get(str(d))
                    if code == "HADIR":
                        vals.append(".")
                    elif code == "SAKIT":
                        vals.append("S")
                    elif code == "IZIN":
                        vals.append("I")
                    elif code == "ALPA":
                        vals.append("A")
                    else:
                        vals.append("")
            vals.extend([
                str(r_data["sakit"]) if r_data.get("sakit") else "",
                str(r_data["izin"]) if r_data.get("izin") else "",
                str(r_data["alpa"]) if r_data.get("alpa") else "",
                str(r_data["total_absent"]) if r_data.get("total_absent") else "",
                str(r_data.get("ket") or "").replace("; ", "\n"),
            ])

            for c_idx, txt in enumerate(vals):
                cell = rc[c_idx]
                cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
                self._set_cell_margins(cell, top=18, bottom=18, left=18, right=18)
                p = cell.paragraphs[0]
                p.alignment = WD_ALIGN_PARAGRAPH.LEFT if c_idx in (2, 39) else WD_ALIGN_PARAGRAPH.CENTER
                p.paragraph_format.space_before = Pt(0)
                p.paragraph_format.space_after = Pt(0)
                run = p.add_run(txt)
                run.font.size = Pt(7.5)

        for row_obj in table.rows:
            for c_idx, w in enumerate(col_widths):
                row_obj.cells[c_idx].width = w

        doc.add_paragraph().paragraph_format.space_after = Pt(4)
        denom = max(1, len(effective_days) * max(1, len(rows)))
        pct_i = (total_i / denom) * 100.0
        pct_s = (total_s / denom) * 100.0
        pct_a = (total_a / denom) * 100.0

        ftr = doc.add_table(rows=1, cols=3)
        ftr.alignment = WD_TABLE_ALIGNMENT.CENTER
        self._remove_table_borders(ftr)

        p_pct = ftr.rows[0].cells[0].paragraphs[0]
        p_pct.paragraph_format.space_after = Pt(0)
        r_p = p_pct.add_run(
            f"Absensi :\n"
            f"Izin ( I )   : {total_i} / {denom} x 100 = {pct_i:.2f} %\n"
            f"Sakit ( S ) : {total_s} / {denom} x 100 = {pct_s:.2f} %\n"
            f"Alpa ( A )  : {total_a} / {denom} x 100 = {pct_a:.2f} %"
        )
        r_p.font.size = Pt(8.5)

        p_ks = ftr.rows[0].cells[1].paragraphs[0]
        p_ks.alignment = WD_ALIGN_PARAGRAPH.CENTER
        r_ks = p_ks.add_run(
            f"Mengetahui,\nKepala Sekolah,\n\n\n\n{meta['kepala_sekolah']}"
        )
        r_ks.font.size = Pt(8.5)

        last_day_str = f"{max_days:02d} {month_name.capitalize()} {year}"
        p_wk = ftr.rows[0].cells[2].paragraphs[0]
        p_wk.alignment = WD_ALIGN_PARAGRAPH.CENTER
        r_wk = p_wk.add_run(
            f"Palembang, {last_day_str}\nWali Kelas,\n\n\n\n{meta['wali_kelas']}"
        )
        r_wk.font.size = Pt(8.5)

        buf = io.BytesIO()
        doc.save(buf)
        safe_cls = re.sub(r"[^A-Za-z0-9_-]+", "_", meta["class_name"])
        filename = f"Buku_Absensi_Murid_{safe_cls}_{month_name}_{year}.docx"
        return buf.getvalue(), filename

    def export_daily_cards_docx(
        self,
        db: Session,
        id_school_information: str,
        id_class: str,
        semester: str = "ALL",
        month_key: Optional[str] = None,
        user_payload: Optional[Dict[str, Any]] = None,
    ) -> Tuple[bytes, str]:
        """Export Format 2: DAFTAR ABSENSI HARIAN PESERTA DIDIK (Grid 2x3 kartu per halaman)."""
        from docx import Document
        from docx.shared import Inches, Pt
        from docx.enum.text import WD_ALIGN_PARAGRAPH
        from docx.enum.table import WD_TABLE_ALIGNMENT, WD_ALIGN_VERTICAL

        meetings_res = self.get_daily_meetings(
            db, id_school_information, id_class, user_payload
        )
        meta = self._get_class_and_signers(db, id_class, id_school_information)
        all_meetings = meetings_res.get("meetings", [])

        sem_norm = (semester or "ALL").strip().upper()
        mk_norm = (month_key or "ALL").strip()
        filtered: List[Dict[str, Any]] = []
        for m in all_meetings:
            d_str = m.get("date") or ""
            sem_lbl = str(m.get("semester") or "").lower()
            if sem_norm == "GANJIL":
                if "genap" in sem_lbl:
                    continue
                if "ganjil" not in sem_lbl and len(d_str) >= 7 and int(d_str[5:7]) < 7:
                    continue
            elif sem_norm == "GENAP":
                if "ganjil" in sem_lbl:
                    continue
                if "genap" not in sem_lbl and len(d_str) >= 7 and int(d_str[5:7]) >= 7:
                    continue
            if mk_norm != "ALL" and not d_str.startswith(mk_norm):
                continue
            filtered.append(m)

        if not filtered:
            filtered = all_meetings[:6]

        doc = Document()
        sec = doc.sections[0]
        sec.page_width = Inches(8.27)
        sec.page_height = Inches(11.69)
        sec.top_margin = Inches(0.4)
        sec.bottom_margin = Inches(0.35)
        sec.left_margin = Inches(0.4)
        sec.right_margin = Inches(0.4)

        chunk_size = 6
        chunks = [filtered[i : i + chunk_size] for i in range(0, len(filtered), chunk_size)]
        if not chunks:
            chunks = [[]]

        for page_idx, chunk in enumerate(chunks):
            if page_idx > 0:
                doc.add_page_break()

            hdr = doc.add_paragraph()
            hdr.alignment = WD_ALIGN_PARAGRAPH.CENTER
            hdr.paragraph_format.space_after = Pt(6)
            r1 = hdr.add_run(
                f"DAFTAR ABSENSI HARIAN PESERTA DIDIK KELAS {meta['class_name']}\n"
                f"SMK XAVERIUS PALEMBANG\n"
                f"TAHUN AJARAN {meta['periode'] or '-'}"
            )
            r1.bold = True
            r1.font.size = Pt(10)

            grid = doc.add_table(rows=3, cols=2)
            grid.alignment = WD_TABLE_ALIGNMENT.CENTER
            self._remove_table_borders(grid)

            for slot_idx in range(6):
                r_idx = slot_idx // 2
                c_idx = slot_idx % 2
                outer_cell = grid.rows[r_idx].cells[c_idx]
                outer_cell.width = Inches(3.7)
                self._set_cell_margins(outer_cell, top=40, bottom=60, left=60, right=60)
                outer_cell.paragraphs[0].paragraph_format.space_after = Pt(0)

                if slot_idx >= len(chunk):
                    continue

                m = chunk[slot_idx]
                d_str = m.get("date") or ""
                try:
                    dt_obj = datetime.strptime(d_str, "%Y-%m-%d")
                    d_fmt = dt_obj.strftime("%d - %m - %Y")
                except Exception:
                    d_fmt = d_str

                card_tbl = outer_cell.add_table(rows=2, cols=5)
                card_tbl.style = "Table Grid"
                card_tbl.alignment = WD_TABLE_ALIGNMENT.CENTER

                card_tbl.rows[0].cells[0].merge(card_tbl.rows[0].cells[4])
                p_top = card_tbl.rows[0].cells[0].paragraphs[0]
                p_top.paragraph_format.space_before = Pt(0)
                p_top.paragraph_format.space_after = Pt(0)
                r_top = p_top.add_run(f"Hari / Tanggal : {m.get('day', '')} / {d_fmt}")
                r_top.bold = True
                r_top.font.size = Pt(8)
                self._set_cell_margins(card_tbl.rows[0].cells[0], top=25, bottom=25, left=40, right=40)

                col_hdrs = ["No", "Nama", "S", "I", "Tanpa Keterangan"]
                sub_widths = [Inches(0.32), Inches(1.78), Inches(0.3), Inches(0.3), Inches(0.85)]
                for ci, h_txt in enumerate(col_hdrs):
                    c = card_tbl.rows[1].cells[ci]
                    c.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
                    self._set_cell_margins(c, top=20, bottom=20, left=25, right=25)
                    p = c.paragraphs[0]
                    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
                    p.paragraph_format.space_before = Pt(0)
                    p.paragraph_format.space_after = Pt(0)
                    rh = p.add_run(h_txt)
                    rh.bold = True
                    rh.font.size = Pt(7.5)

                absents = m.get("absent_students") or []
                total_display_rows = max(6, len(absents))
                for ri in range(total_display_rows):
                    row_cells = card_tbl.add_row().cells
                    if len(absents) == 0:
                        if ri == 2:
                            row_cells[1].paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.CENTER
                            rn = row_cells[1].paragraphs[0].add_run("Nihil" if m.get("is_recorded") else "-")
                            rn.bold = True
                            rn.italic = True
                            rn.font.size = Pt(8.5)
                    elif ri < len(absents):
                        ab = absents[ri]
                        st_code = (ab.get("status") or "").upper()
                        vals = [
                            str(ri + 1),
                            str(ab.get("name") or "-"),
                            "✓" if st_code == "SAKIT" else "",
                            "✓" if st_code == "IZIN" else "",
                            "✓" if st_code == "ALPA" else "",
                        ]
                        for ci, v in enumerate(vals):
                            p = row_cells[ci].paragraphs[0]
                            p.alignment = WD_ALIGN_PARAGRAPH.LEFT if ci == 1 else WD_ALIGN_PARAGRAPH.CENTER
                            p.paragraph_format.space_before = Pt(0)
                            p.paragraph_format.space_after = Pt(0)
                            rv = p.add_run(v)
                            rv.font.size = Pt(7.5)
                    for ci in range(5):
                        self._set_cell_margins(row_cells[ci], top=18, bottom=18, left=25, right=25)
                        row_cells[ci].paragraphs[0].paragraph_format.space_before = Pt(0)
                        row_cells[ci].paragraphs[0].paragraph_format.space_after = Pt(0)

                for r_obj in card_tbl.rows:
                    for ci, w in enumerate(sub_widths):
                        r_obj.cells[ci].width = w

                p_sig = outer_cell.add_paragraph()
                p_sig.alignment = WD_ALIGN_PARAGRAPH.RIGHT
                p_sig.paragraph_format.space_before = Pt(4)
                p_sig.paragraph_format.space_after = Pt(2)
                rs = p_sig.add_run("Ketua Kelas\n\n...........................")
                rs.font.size = Pt(7.5)

        buf = io.BytesIO()
        doc.save(buf)
        safe_cls = re.sub(r"[^A-Za-z0-9_-]+", "_", meta["class_name"])
        filename = f"Daftar_Absensi_Harian_{safe_cls}.docx"
        return buf.getvalue(), filename
