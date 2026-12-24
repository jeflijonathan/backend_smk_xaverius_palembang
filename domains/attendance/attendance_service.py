import html
import io
import json
import calendar as py_calendar
import re
import math
import base64
import os
import tempfile
import threading
import uuid
from concurrent.futures import ThreadPoolExecutor
from typing import Dict, Any, List, Optional, Set, Tuple
from datetime import datetime, date as date_type, timedelta
from sqlalchemy import func
from sqlalchemy.orm import Session
from domains.attendance.attendance_repository import AttendanceRepository
from domains.attendance.attendance_model import (
    StudentAttendanceModel,
    AttendanceSettingModel,
    AttendanceSessionModel,
)
from domains.attendance.dto.attendance_dto import (
    BatchStudentAttendanceCreateDto,
    AttendanceSettingUpdateDto,
    ScanAttendanceDto,
    AttendanceSessionActionDto,
)
from domains.schedule.schedule_model import SchoolMatrixScheduleModel
from domains.classes.class_model import ClassModel, class_student_association
from domains.student.student_model import StudentModel
from domains.uploadFile.upload_file_model import UploadFileModel
from domains.employee.employee_model import EmployeeModel
from domains.schoolInformation.school_information_model import SchoolInformationModel
from domains.academicCalendar.academic_calendar_model import AcademicCalendarModel

DAY_NAMES_ID = ["Senin", "Selasa", "Rabu", "Kamis", "Jumat", "Sabtu", "Minggu"]
ADMIN_BYPASS_ROLES = {"admin", "superadmin", "kurikulum", "kepala_sekolah", "tu"}

# Pool 2 worker sesuai kapasitas 2 core CPU agar tugas AI/OpenCV dapat berjalan paralel tanpa thrashing
_FACE_EXECUTOR = ThreadPoolExecutor(max_workers=2)
_DEEPFACE_INIT_LOCK = threading.Lock()
_DEEPFACE_READY = False


class AttendanceService:
    def __init__(self):
        self.repository = AttendanceRepository()
        # Preload model DeepFace (ArcFace) di background saat worker startup agar scan pertama tidak lambat
        threading.Thread(target=self._warmup_deepface_safe, daemon=True).start()

    @staticmethod
    def _warmup_deepface_safe() -> None:
        global _DEEPFACE_READY
        if _DEEPFACE_READY:
            return
        with _DEEPFACE_INIT_LOCK:
            if _DEEPFACE_READY:
                return
            try:
                _deepface_weights = os.path.join(os.path.expanduser("~"), ".deepface", "weights")
                os.makedirs(_deepface_weights, exist_ok=True)
                from deepface import DeepFace
                DeepFace.build_model("ArcFace")
                _DEEPFACE_READY = True
            except Exception:
                pass

    @staticmethod
    def _resize_image_for_inference(img_path: str, max_dim: int = 720) -> None:
        """Perkecil gambar beresolusi tinggi (misal 1080p/4K) ke maks 720px agar inferensi CPU 2-core jauh lebih cepat."""
        try:
            import cv2
            img = cv2.imread(img_path)
            if img is None:
                return
            h, w = img.shape[:2]
            largest = max(h, w)
            if largest > max_dim:
                scale = max_dim / float(largest)
                new_w = max(1, int(round(w * scale)))
                new_h = max(1, int(round(h * scale)))
                resized = cv2.resize(img, (new_w, new_h), interpolation=cv2.INTER_AREA)
                cv2.imwrite(img_path, resized)
        except Exception:
            pass

    @staticmethod
    def _validate_face_distance_and_spoof(
        img_path: str,
        detected: Dict[str, Any],
        check_spoof: bool = True,
    ) -> Tuple[Optional[Any], int, int, int, int, int, int]:
        """Validasi jarak wajah (tidak terlalu dekat/terpotong/terlalu jauh) serta skor anti-spoofing."""
        import cv2

        img = cv2.imread(img_path)
        fx = fy = fw = fh = ih = iw = 0
        if img is not None:
            ih, iw = img.shape[:2]
            fa = detected.get("facial_area") or {}
            fx = int(fa.get("x", fa.get("left", 0)) or 0)
            fy = int(fa.get("y", fa.get("top", 0)) or 0)
            fw = int(fa.get("w", fa.get("width", 0)) or 0)
            fh = int(fa.get("h", fa.get("height", 0)) or 0)

            area_ratio = (fw * fh) / float(max(1, iw * ih))
            margin_x = max(6, int(iw * 0.02))
            margin_y = max(6, int(ih * 0.02))
            is_clipped = (
                fx <= margin_x
                or fy <= margin_y
                or (fx + fw) >= (iw - margin_x)
                or (fy + fh) >= (ih - margin_y)
            )

            # Ketatkan batas wajah terlalu dekat agar foto jarak dekat / layar HP tidak lolos sebagai wajah asli
            if (
                fh > ih * 0.50
                or fw > iw * 0.42
                or area_ratio > 0.20
                or (is_clipped and (fh > ih * 0.40 or fw > iw * 0.34))
            ):
                raise ValueError(
                    "Posisi wajah terlalu dekat dengan kamera atau terpotong tepi bingkai. "
                    "Jauhkan wajah (±40–50 cm) agar seluruh wajah dan area sekitar terlihat jelas di dalam bingkai."
                )
            if fh < ih * 0.18 or fw < iw * 0.14:
                raise ValueError(
                    "Posisi wajah terlalu jauh dari kamera. Dekatkan wajah (±40–50 cm) "
                    "agar pas di dalam bingkai oval dan wajah terlihat jelas."
                )

        if check_spoof:
            is_real = detected.get("is_real")
            score_val = detected.get("antispoof_score")
            antispoof_score = float(score_val) if score_val is not None else 1.0
            is_moderately_close = ih > 0 and iw > 0 and (fh > ih * 0.40 or fw > iw * 0.34)
            fake_threshold = 0.65 if is_moderately_close else 0.82

            is_spoof_rejected = (
                (is_real is False and antispoof_score >= fake_threshold)
                or (is_real is not False and antispoof_score < 0.55)
            )
            if is_spoof_rejected:
                raise ValueError(
                    f"Presensi ditolak! Terdeteksi manipulasi/wajah palsu (Anti-Spoofing FAKE: skor {antispoof_score:.2f}). "
                    "Dilarang menggunakan foto cetak, foto pada layar HP lain, atau manipulasi gambar. "
                    "Harap gunakan wajah asli Anda di depan kamera!"
                )

        return img, ih, iw, fx, fy, fw, fh

    def is_admin_role(self, user_payload: Optional[Dict[str, Any]]) -> bool:
        """Return True jika role dalam payload termasuk admin/bypass agar filter jadwal guru dilewati.
        Digunakan saat validasi slot siswa agar semua slot kelas tersedia tanpa filter teacher."""
        if not user_payload:
            return False
        roles = [str(r).lower() for r in (user_payload.get("roles") or [])]
        active_role = str(user_payload.get("active_role") or "").lower()
        bypass_roles = {"admin", "superadmin", "kurikulum", "kepala_sekolah", "tu"}
        return bool(
            any(r in bypass_roles for r in roles)
            or active_role in bypass_roles
        )

    def get_employee_by_user(
        self, db: Session, user_payload: Optional[Dict[str, Any]]
    ) -> Optional[EmployeeModel]:
        if not user_payload:
            return None
        user_id = user_payload.get("sub")
        if not user_id:
            return None
        return (
            db.query(EmployeeModel)
            .filter(EmployeeModel.user_id == user_id, EmployeeModel.deleted_at.is_(None))
            .first()
        )

    def check_schedule_approval(
        self, db: Session, id_school_information: str
    ) -> Dict[str, Any]:
        """Cek apakah jadwal pada periode school_information telah disahkan oleh Kepala Sekolah."""
        matrix_record = (
            db.query(SchoolMatrixScheduleModel)
            .filter(
                SchoolMatrixScheduleModel.id_school_information == id_school_information,
                SchoolMatrixScheduleModel.status == True,
            )
            .first()
        )

        if not matrix_record or not matrix_record.approval_data:
            return {
                "is_approved": False,
                "approval_data": None,
                "message": "Jadwal Pelajaran belum dibuat atau belum diajukan pengesahan.",
            }

        try:
            approval_dict = (
                json.loads(matrix_record.approval_data)
                if isinstance(matrix_record.approval_data, str)
                else matrix_record.approval_data
            )
        except Exception:
            approval_dict = {}

        is_approved = bool(approval_dict.get("isApproved", False))
        return {
            "is_approved": is_approved,
            "approval_data": approval_dict,
            "message": (
                "Jadwal resmi telah disahkan oleh Kepala Sekolah."
                if is_approved
                else "Jadwal Pelajaran belum disahkan/dikonfirmasi oleh Kepala Sekolah. Presensi dikunci."
            ),
        }

    def check_holiday(
        self, db: Session, id_school_information: str, date_str: str
    ) -> Dict[str, Any]:
        """Cek apakah tanggal tertentu adalah hari libur menurut Kalender Akademik & hari kerja sekolah."""
        try:
            date_obj = datetime.strptime(date_str, "%Y-%m-%d").date()
        except ValueError:
            date_obj = datetime.now().date()

        weekday = date_obj.weekday()  # 0=Senin .. 5=Sabtu, 6=Minggu
        day_name = DAY_NAMES_ID[weekday]

        school_info = (
            db.query(SchoolInformationModel)
            .filter(SchoolInformationModel.id_school_information == id_school_information)
            .first()
        )
        work_days = school_info.work_days if school_info else 5

        # Cari kalender akademik terkait periode ini
        cal_record = (
            db.query(AcademicCalendarModel)
            .filter(AcademicCalendarModel.id_school_information == id_school_information)
            .first()
        )
        if not cal_record and school_info and school_info.periode:
            # Fallback cari berdasarkan tahun ajaran di periode (misal "TP 2026/2027" -> "2026/2027")
            import re
            m = re.search(r"(\d{4}[/-]\d{4})", school_info.periode)
            if m:
                yr = m.group(1)
                cal_record = (
                    db.query(AcademicCalendarModel)
                    .filter(
                        AcademicCalendarModel.academic_year.in_(
                            [yr, yr.replace("/", "-"), yr.replace("-", "/")]
                        )
                    )
                    .first()
                )

        if cal_record and cal_record.calendar_data:
            try:
                cal_json = (
                    json.loads(cal_record.calendar_data)
                    if isinstance(cal_record.calendar_data, str)
                    else cal_record.calendar_data
                )
                for sem in cal_json.get("semesters", []):
                    for month in sem.get("months", []):
                        if (
                            month.get("year") == date_obj.year
                            and month.get("month_number") == date_obj.month
                        ):
                            cell = month.get("cells", {}).get(str(date_obj.day))
                            if cell and cell.get("valid"):
                                is_effective = cell.get("is_effective", True)
                                if not is_effective:
                                    note = (
                                        cell.get("note")
                                        or cell.get("label")
                                        or "Hari Libur (Kalender Akademik)"
                                    )
                                    return {
                                        "is_holiday": True,
                                        "reason": note,
                                        "day_name": day_name,
                                        "source": "academic_calendar",
                                        "cell_type": cell.get("type", ""),
                                    }
                                return {
                                    "is_holiday": False,
                                    "reason": cell.get("note") or "Hari Efektif Belajar",
                                    "day_name": day_name,
                                    "source": "academic_calendar",
                                    "cell_type": cell.get("type", "effective_day"),
                                }
            except Exception:
                pass

        # Fallback berdasarkan hari kerja sekolah
        if weekday == 6:
            return {
                "is_holiday": True,
                "reason": "Hari Minggu (Libur Akhir Pekan)",
                "day_name": day_name,
                "source": "work_days",
            }
        if weekday == 5 and work_days == 5:
            return {
                "is_holiday": True,
                "reason": "Hari Sabtu (Libur Sistem 5 Hari Kerja)",
                "day_name": day_name,
                "source": "work_days",
            }

        return {
            "is_holiday": False,
            "reason": "Hari Efektif Belajar",
            "day_name": day_name,
            "source": "default",
        }

    def _parse_matrix_schedule(self, db: Session, id_school_information: str) -> Dict[str, Any]:
        matrix_record = (
            db.query(SchoolMatrixScheduleModel)
            .filter(
                SchoolMatrixScheduleModel.id_school_information == id_school_information,
                SchoolMatrixScheduleModel.status == True,
            )
            .first()
        )
        if not matrix_record or not matrix_record.matrix_data:
            return {"rows": [], "teachers": [], "classes": [], "class_map": {}, "teacher_map": {}}

        try:
            rows_data = (
                json.loads(matrix_record.matrix_data)
                if isinstance(matrix_record.matrix_data, str)
                else matrix_record.matrix_data
            )
            teachers_data = (
                json.loads(matrix_record.teachers_data)
                if matrix_record.teachers_data and isinstance(matrix_record.teachers_data, str)
                else (matrix_record.teachers_data or [])
            )
            classes_data = (
                json.loads(matrix_record.classes_data)
                if matrix_record.classes_data and isinstance(matrix_record.classes_data, str)
                else (matrix_record.classes_data or [])
            )
        except Exception:
            return {"rows": [], "teachers": [], "classes": [], "class_map": {}, "teacher_map": {}}

        teacher_map: Dict[int, Dict[str, Any]] = {}
        for t in teachers_data:
            code = t.get("code")
            if code is not None:
                teacher_map[code] = t

        class_map: Dict[str, str] = {}
        for c in classes_data:
            c_name = c.get("name")
            c_id = c.get("id")
            if c_name and c_id:
                class_map[c_name.strip()] = c_id

        db_classes = db.query(ClassModel).filter(ClassModel.deleted_at.is_(None)).all()
        db_classes.sort(
            key=lambda c: 0 if getattr(c, "id_school_information", None) == id_school_information else 1
        )
        for c in db_classes:
            if c.name:
                key = c.name.strip()
                if key not in class_map:
                    class_map[key] = c.id_class

        return {
            "rows": rows_data,
            "teachers": teachers_data,
            "classes": classes_data,
            "class_map": class_map,
            "teacher_map": teacher_map,
        }

    def _get_matching_teacher_codes(
        self, employee: Optional[EmployeeModel], teachers_data: List[Dict[str, Any]]
    ) -> Set[int]:
        if not employee:
            return set()
        codes: Set[int] = set()
        emp_id = str(employee.id)
        emp_niy = str(employee.niy or "").strip()
        emp_base_name = f"{employee.first_name} {employee.last_name or ''}".strip().lower()
        emp_fmt_name = (employee.formatted_name or "").strip().lower()

        for t in teachers_data:
            code = t.get("code")
            if code is None:
                continue
            t_id = str(t.get("teacherId") or t.get("id") or "")
            t_niy = str(t.get("niy") or "").strip()
            t_name = str(t.get("name") or "").strip().lower()

            if t_id:
                if t_id == emp_id:
                    codes.add(code)
            elif emp_niy and t_niy:
                if t_niy == emp_niy:
                    codes.add(code)
            elif t_name and (t_name == emp_fmt_name or (emp_base_name and t_name == emp_base_name)):
                codes.add(code)

        return codes

    def get_teaching_slots(
        self,
        db: Session,
        id_school_information: str,
        day: Optional[str] = None,
        class_name: Optional[str] = None,
        id_class: Optional[str] = None,
        user_payload: Optional[Dict[str, Any]] = None,
    ) -> List[Dict[str, Any]]:
        """Ambil slot jadwal KBM resmi dari matriks jadwal yang sudah disahkan (terfilter MK guru jika bukan admin)."""
        approval_check = self.check_schedule_approval(db, id_school_information)
        if not approval_check["is_approved"]:
            return []

        parsed = self._parse_matrix_schedule(db, id_school_information)
        rows_data = parsed["rows"]
        teacher_map = parsed["teacher_map"]
        class_map = parsed["class_map"]

        is_admin = self.is_admin_role(user_payload)
        allowed_codes: Optional[Set[int]] = None
        if not is_admin:
            employee = self.get_employee_by_user(db, user_payload)
            allowed_codes = self._get_matching_teacher_codes(employee, parsed["teachers"])

        slots = []
        for r in rows_data:
            row_day = r.get("day", "")
            if day and row_day.lower() != day.lower():
                continue

            if r.get("specialActivity"):
                continue

            jp = r.get("jp", "")
            time_range = r.get("timeRange", "")
            class_cells = r.get("classCells", {})

            for cls_key, cell in class_cells.items():
                if class_name and cls_key.strip().lower() != class_name.strip().lower():
                    continue

                resolved_class_id = class_map.get(cls_key.strip())
                if id_class and resolved_class_id != id_class:
                    continue

                t_code = cell.get("teacherCode")
                if not t_code:
                    continue

                if allowed_codes is not None and t_code not in allowed_codes:
                    continue

                t_info = teacher_map.get(t_code, {})
                t_id = t_info.get("teacherId") or t_info.get("id")
                t_name = cell.get("teacherName") or t_info.get("name", f"Guru #{t_code}")
                sub_name = cell.get("subjectName") or t_info.get("subjectName", "Mata Pelajaran")

                slots.append({
                    "day": row_day,
                    "jp": jp,
                    "time_range": time_range,
                    "class_name": cls_key,
                    "id_class": resolved_class_id,
                    "teacher_code": t_code,
                    "teacher_id": t_id,
                    "teacher_name": t_name,
                    "subject_name": sub_name,
                    "notes": cell.get("notes", ""),
                })

        return slots

    def get_teacher_session_options(
        self,
        db: Session,
        id_school_information: str,
        date_str: str,
        id_class: Optional[str] = None,
        user_payload: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """Ambil opsi kelas yang diampu guru, status kalender akademik (libur/efektif), dan daftar pertemuan (slot) pada tanggal tersebut."""
        approval_check = self.check_schedule_approval(db, id_school_information)
        is_admin = self.is_admin_role(user_payload)
        employee = self.get_employee_by_user(db, user_payload)

        holiday_info = self.check_holiday(db, id_school_information, date_str)
        day_name = holiday_info["day_name"]

        if not approval_check["is_approved"]:
            return {
                "is_approved": False,
                "approval_data": approval_check.get("approval_data"),
                "message": approval_check["message"],
                "is_holiday": holiday_info["is_holiday"],
                "holiday_reason": holiday_info["reason"],
                "day_name": day_name,
                "is_admin_view": is_admin,
                "classes": [],
                "slots": [],
                "class_weekly_slots": [],
            }

        # Ambil seluruh slot mingguan yang boleh diakses user (sudah terfilter MK guru jika bukan admin)
        all_accessible_slots = self.get_teaching_slots(
            db,
            id_school_information=id_school_information,
            user_payload=user_payload,
        )

        # Agregasi daftar kelas yang diampu guru
        classes_dict: Dict[str, Dict[str, Any]] = {}
        for s in all_accessible_slots:
            cid = s.get("id_class")
            cname = s.get("class_name")
            if not cid:
                continue
            if cid not in classes_dict:
                classes_dict[cid] = {
                    "id_class": cid,
                    "name": cname,
                    "subjects": [],
                    "days": [],
                }
            if s["subject_name"] and s["subject_name"] not in classes_dict[cid]["subjects"]:
                classes_dict[cid]["subjects"].append(s["subject_name"])
            if s["day"] and s["day"] not in classes_dict[cid]["days"]:
                classes_dict[cid]["days"].append(s["day"])

        accessible_classes = sorted(classes_dict.values(), key=lambda x: x["name"])

        # Tentukan id_class aktif
        effective_class_id = id_class
        if effective_class_id and effective_class_id not in classes_dict and not is_admin:
            effective_class_id = accessible_classes[0]["id_class"] if accessible_classes else None
        elif not effective_class_id and accessible_classes:
            effective_class_id = accessible_classes[0]["id_class"]

        # Slot mingguan untuk kelas terpilih (petunjuk hari mengajar)
        class_weekly_slots = [
            s for s in all_accessible_slots if s.get("id_class") == effective_class_id
        ] if effective_class_id else []

        # Jika hari libur menurut kalender akademik -> JANGAN tampilkan slot pertemuan untuk pembukaan kehadiran!
        if holiday_info["is_holiday"]:
            return {
                "is_approved": True,
                "approval_data": approval_check.get("approval_data"),
                "message": f"Hari Libur: {holiday_info['reason']}",
                "is_holiday": True,
                "holiday_reason": holiday_info["reason"],
                "day_name": day_name,
                "is_admin_view": is_admin,
                "teacher_name": employee.formatted_name if employee else None,
                "classes": accessible_classes,
                "selected_class_id": effective_class_id,
                "slots": [],
                "class_weekly_slots": class_weekly_slots,
            }

        # Filter slot untuk tanggal/hari terpilih dan kelas terpilih
        day_slots = [
            s
            for s in class_weekly_slots
            if s["day"].lower() == day_name.lower()
        ]

        # Cek apakah tiap slot sudah pernah dicatat presensinya pada tanggal tersebut
        try:
            date_obj = datetime.strptime(date_str, "%Y-%m-%d").date()
        except ValueError:
            date_obj = datetime.now().date()

        enriched_slots = []
        for s in day_slots:
            existing_count = (
                db.query(StudentAttendanceModel)
                .filter(
                    StudentAttendanceModel.id_school_information == id_school_information,
                    StudentAttendanceModel.id_class == effective_class_id,
                    StudentAttendanceModel.date == date_obj,
                    StudentAttendanceModel.jp == str(s["jp"]),
                    StudentAttendanceModel.subject_name == s["subject_name"],
                    StudentAttendanceModel.deleted_at.is_(None),
                )
                .count()
            )
            enriched_slots.append({
                **s,
                "is_recorded": existing_count > 0,
                "recorded_count": existing_count,
            })

        return {
            "is_approved": True,
            "approval_data": approval_check.get("approval_data"),
            "message": "Sesi KBM siap dibuka untuk pencatatan presensi.",
            "is_holiday": False,
            "holiday_reason": holiday_info["reason"],
            "day_name": day_name,
            "is_admin_view": is_admin,
            "teacher_name": employee.formatted_name if employee else None,
            "classes": accessible_classes,
            "selected_class_id": effective_class_id,
            "slots": enriched_slots,
            "class_weekly_slots": class_weekly_slots,
        }

    def _get_effective_dates_for_year(
        self, db: Session, id_school_information: str
    ) -> Tuple[List[Tuple[date_type, str]], bool]:
        """Ambil seluruh tanggal efektif belajar sepanjang tahun ajaran dari Kalender Akademik."""
        school_info = (
            db.query(SchoolInformationModel)
            .filter(SchoolInformationModel.id_school_information == id_school_information)
            .first()
        )
        work_days = school_info.work_days if school_info else 5

        cal_record = (
            db.query(AcademicCalendarModel)
            .filter(AcademicCalendarModel.id_school_information == id_school_information)
            .first()
        )
        if not cal_record and school_info and school_info.periode:
            m = re.search(r"(\d{4}[/-]\d{4})", school_info.periode)
            if m:
                yr = m.group(1)
                cal_record = (
                    db.query(AcademicCalendarModel)
                    .filter(
                        AcademicCalendarModel.academic_year.in_(
                            [yr, yr.replace("/", "-"), yr.replace("-", "/")]
                        )
                    )
                    .first()
                )

        effective_dates: List[Tuple[date_type, str]] = []
        has_calendar = False

        if cal_record and cal_record.calendar_data:
            try:
                cal_json = (
                    json.loads(cal_record.calendar_data)
                    if isinstance(cal_record.calendar_data, str)
                    else cal_record.calendar_data
                )
                semesters = cal_json.get("semesters", [])
                if semesters:
                    has_calendar = True
                    seen_dates: Set[date_type] = set()
                    for sem in semesters:
                        sem_name = sem.get("name") or sem.get("semester") or ""
                        for month in sem.get("months", []):
                            m_year = month.get("year")
                            m_num = month.get("month_number")
                            if not m_year or not m_num:
                                continue
                            _, max_days = py_calendar.monthrange(int(m_year), int(m_num))
                            cells = month.get("cells", {})
                            resolved_sem = sem_name or (
                                "Semester Ganjil" if int(m_num) >= 7 else "Semester Genap"
                            )
                            for d in range(1, max_days + 1):
                                cell = cells.get(str(d))
                                if not cell or not cell.get("valid"):
                                    continue
                                cell_type = str(cell.get("type") or "").lower()
                                if (
                                    not cell.get("is_effective", True)
                                    or cell_type.startswith("holiday_")
                                    or cell_type.startswith("weekend_")
                                    or cell_type == "disabled"
                                ):
                                    continue
                                cur_d = date_type(int(m_year), int(m_num), d)
                                if cur_d not in seen_dates:
                                    seen_dates.add(cur_d)
                                    effective_dates.append((cur_d, resolved_sem))
            except Exception:
                effective_dates = []
                has_calendar = False

        if not effective_dates:
            # Fallback 1 tahun ajaran (Juli - Juni) berdasarkan periode atau tahun saat ini
            start_year = datetime.now().year
            if school_info and school_info.periode:
                m = re.search(r"(\d{4})", school_info.periode)
                if m:
                    start_year = int(m.group(1))
            cur = date_type(start_year, 7, 1)
            end = date_type(start_year + 1, 6, 30)
            max_wd = 6 if work_days == 6 else 5
            while cur <= end:
                if cur.weekday() < max_wd:
                    sem_label = "Semester Ganjil" if cur.month >= 7 else "Semester Genap"
                    effective_dates.append((cur, sem_label))
                cur += timedelta(days=1)

        effective_dates.sort(key=lambda x: x[0])
        return effective_dates, has_calendar

    def get_academic_year_meetings(
        self,
        db: Session,
        id_school_information: str,
        id_class: Optional[str] = None,
        user_payload: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """Menghasilkan seluruh daftar pertemuan sepanjang Tahun Ajaran untuk kelas & MK yang diampu guru, dengan mengecualikan hari libur Kalender Akademik."""
        approval_check = self.check_schedule_approval(db, id_school_information)
        is_admin = self.is_admin_role(user_payload)
        employee = self.get_employee_by_user(db, user_payload)

        if not approval_check["is_approved"]:
            return {
                "is_approved": False,
                "approval_data": approval_check.get("approval_data"),
                "message": approval_check["message"],
                "is_admin_view": is_admin,
                "teacher_name": employee.formatted_name if employee else None,
                "has_calendar": False,
                "classes": [],
                "selected_class_id": None,
                "meetings": [],
            }

        all_accessible_slots = self.get_teaching_slots(
            db,
            id_school_information=id_school_information,
            user_payload=user_payload,
        )

        classes_dict: Dict[str, Dict[str, Any]] = {}
        for s in all_accessible_slots:
            cid = s.get("id_class")
            cname = s.get("class_name")
            if not cid:
                continue
            if cid not in classes_dict:
                classes_dict[cid] = {
                    "id_class": cid,
                    "name": cname,
                    "subjects": [],
                    "days": [],
                }
            if s["subject_name"] and s["subject_name"] not in classes_dict[cid]["subjects"]:
                classes_dict[cid]["subjects"].append(s["subject_name"])
            if s["day"] and s["day"] not in classes_dict[cid]["days"]:
                classes_dict[cid]["days"].append(s["day"])

        accessible_classes = sorted(classes_dict.values(), key=lambda x: x["name"])

        effective_class_id = id_class
        if effective_class_id and effective_class_id not in classes_dict and not is_admin:
            effective_class_id = accessible_classes[0]["id_class"] if accessible_classes else None
        elif not effective_class_id and accessible_classes:
            effective_class_id = accessible_classes[0]["id_class"]

        if not effective_class_id:
            return {
                "is_approved": True,
                "approval_data": approval_check.get("approval_data"),
                "message": "Tidak ada kelas yang diampu pada Tahun Pelajaran ini.",
                "is_admin_view": is_admin,
                "teacher_name": employee.formatted_name if employee else None,
                "has_calendar": False,
                "classes": accessible_classes,
                "selected_class_id": None,
                "meetings": [],
            }

        class_slots = [
            s for s in all_accessible_slots if s.get("id_class") == effective_class_id
        ]
        slots_by_day: Dict[str, List[Dict[str, Any]]] = {}
        for s in class_slots:
            d_key = str(s.get("day", "")).strip().lower()
            slots_by_day.setdefault(d_key, []).append(s)

        # Sort slots within each day by JP
        for d_key in slots_by_day:
            slots_by_day[d_key].sort(
                key=lambda x: int(x["jp"]) if str(x.get("jp", "")).isdigit() else 999
            )

        effective_dates, has_calendar = self._get_effective_dates_for_year(
            db, id_school_information
        )

        # Hitung status presensi yang sudah tercatat sekaligus dalam 1 query
        recorded_rows = (
            db.query(
                StudentAttendanceModel.date,
                StudentAttendanceModel.jp,
                StudentAttendanceModel.subject_name,
                func.count(StudentAttendanceModel.id_student_attendance),
            )
            .filter(
                StudentAttendanceModel.id_school_information == id_school_information,
                StudentAttendanceModel.id_class == effective_class_id,
                StudentAttendanceModel.deleted_at.is_(None),
            )
            .group_by(
                StudentAttendanceModel.date,
                StudentAttendanceModel.jp,
                StudentAttendanceModel.subject_name,
            )
            .all()
        )
        recorded_map: Dict[Tuple[str, str, str], int] = {}
        for r_date, r_jp, r_sub, r_cnt in recorded_rows:
            if r_date:
                key = (r_date.strftime("%Y-%m-%d"), str(r_jp or ""), str(r_sub or ""))
                recorded_map[key] = int(r_cnt or 0)

        # Ambil status buka/tutup per sesi pertemuan
        self._ensure_session_table(db)
        session_rows = (
            db.query(AttendanceSessionModel)
            .filter(
                AttendanceSessionModel.id_school_information == id_school_information,
                AttendanceSessionModel.id_class == effective_class_id,
            )
            .all()
        )
        session_status_map: Dict[Tuple[str, str, str], str] = {}
        for sr in session_rows:
            if not sr.date:
                continue
            s_key = (sr.date.strftime("%Y-%m-%d"), str(sr.jp or ""), str(sr.subject_name or ""))
            session_status_map[s_key] = sr.status or "BELUM_DIBUKA"

        meetings: List[Dict[str, Any]] = []
        subject_counters: Dict[str, int] = {}

        for d_obj, sem_name in effective_dates:
            day_name = DAY_NAMES_ID[d_obj.weekday()]
            day_slots = slots_by_day.get(day_name.lower(), [])
            if not day_slots:
                continue

            d_str = d_obj.strftime("%Y-%m-%d")
            for s in day_slots:
                sub = str(s.get("subject_name") or "Mata Pelajaran")
                subject_counters[sub] = subject_counters.get(sub, 0) + 1
                m_key = (d_str, str(s.get("jp", "")), sub)
                rec_cnt = recorded_map.get(m_key, 0)
                ses_status = session_status_map.get(m_key, "BELUM_DIBUKA")

                meetings.append({
                    "pertemuan_ke": subject_counters[sub],
                    "date": d_str,
                    "day": day_name,
                    "semester": sem_name,
                    "jp": s["jp"],
                    "time_range": s["time_range"],
                    "class_name": s["class_name"],
                    "id_class": s["id_class"],
                    "teacher_code": s["teacher_code"],
                    "teacher_id": s.get("teacher_id"),
                    "teacher_name": s["teacher_name"],
                    "subject_name": sub,
                    "is_recorded": rec_cnt > 0,
                    "recorded_count": rec_cnt,
                    "session_status": ses_status,
                })

        return {
            "is_approved": True,
            "approval_data": approval_check.get("approval_data"),
            "message": f"Ditemukan {len(meetings)} pertemuan terjadwal pada Tahun Pelajaran ini.",
            "is_admin_view": is_admin,
            "teacher_name": employee.formatted_name if employee else None,
            "has_calendar": has_calendar,
            "classes": accessible_classes,
            "selected_class_id": effective_class_id,
            "meetings": meetings,
        }

    def get_student_attendance_matrix(
        self,
        db: Session,
        id_school_information: str,
        user_payload: Dict[str, Any],
    ) -> Dict[str, Any]:
        """Menghasilkan matriks presensi pertemuan untuk siswa per mata pelajaran dengan sistem poin (Hadir=1, Sakit=1 toleransi medis, Izin=0.5, Alpa=0)."""
        user_id = user_payload.get("sub") or user_payload.get("user_id")
        student = (
            db.query(StudentModel)
            .filter(
                (StudentModel.user_id == user_id)
                | (StudentModel.nis == user_payload.get("identifier")),
                StudentModel.deleted_at.is_(None),
            )
            .first()
        )
        if not student:
            student = db.query(StudentModel).filter(StudentModel.user_id == user_id, StudentModel.deleted_at.is_(None)).first()
            if not student and user_payload.get("identifier"):
                student = db.query(StudentModel).filter(StudentModel.nis == user_payload.get("identifier"), StudentModel.deleted_at.is_(None)).first()

        if not student:
            raise ValueError("Data siswa tidak ditemukan untuk akun ini.")

        # Cari kelas siswa (siswa bisa terdaftar di lebih dari 1 kelas lintas tahun ajaran)
        enrolled_classes = (
            db.query(ClassModel)
            .join(
                class_student_association,
                ClassModel.id == class_student_association.c.id_class,
            )
            .filter(
                class_student_association.c.id_student == student.id,
                ClassModel.deleted_at.is_(None),
            )
            .all()
        )
        if not enrolled_classes:
            raise ValueError(f"Siswa {student.first_name} belum terdaftar pada kelas manapun.")

        # Prioritaskan kelas yang sesuai tahun ajaran, lalu pilih yang memiliki jadwal/pertemuan aktif
        enrolled_classes.sort(
            key=lambda c: 0 if getattr(c, "id_school_information", None) == id_school_information else 1
        )

        enrolled_class = enrolled_classes[0]
        meetings_data: Dict[str, Any] = {"meetings": []}
        for candidate_cls in enrolled_classes:
            candidate_meetings = self.get_academic_year_meetings(
                db,
                id_school_information=id_school_information,
                id_class=candidate_cls.id,
                user_payload={"roles": ["admin"]},
            )
            if candidate_meetings.get("meetings"):
                enrolled_class = candidate_cls
                meetings_data = candidate_meetings
                break
            if candidate_cls.id == enrolled_classes[0].id:
                meetings_data = candidate_meetings

        all_meetings = meetings_data.get("meetings", [])

        # Ambil seluruh data presensi siswa ini pada Tahun Ajaran & kelas ini
        records = (
            db.query(StudentAttendanceModel)
            .filter(
                StudentAttendanceModel.id_school_information == id_school_information,
                StudentAttendanceModel.id_class == enrolled_class.id,
                StudentAttendanceModel.id_student == student.id,
                StudentAttendanceModel.deleted_at.is_(None),
            )
            .all()
        )

        att_map = {}
        for r in records:
            d_str = r.date.strftime("%Y-%m-%d") if r.date else ""
            key = (str(r.subject_name or "").strip().lower(), d_str, str(r.jp or ""))
            att_map[key] = r
            att_map[(str(r.subject_name or "").strip().lower(), d_str)] = r

        today_str = datetime.now().strftime("%Y-%m-%d")
        subjects_map: Dict[str, Dict[str, Any]] = {}

        for m in all_meetings:
            sub = str(m.get("subject_name") or "Mata Pelajaran").strip()
            sub_key = sub.lower()
            if sub_key not in subjects_map:
                subjects_map[sub_key] = {
                    "subject_name": sub,
                    "class_name": enrolled_class.name,
                    "teacher_name": m.get("teacher_name") or "-",
                    "jp": m.get("jp") or "1",
                    "time_range": m.get("time_range") or "-",
                    "meetings": [],
                    "total_points": 0.0,
                    "completed_meetings": 0,
                    "hadir_count": 0,
                    "sakit_count": 0,
                    "izin_count": 0,
                    "alpa_count": 0,
                }

            d_str = m.get("date")
            jp_str = str(m.get("jp") or "")
            rec = att_map.get((sub_key, d_str, jp_str)) or att_map.get((sub_key, d_str))

            status_code = rec.status.upper() if rec and rec.status else None
            notes = rec.notes if rec else None

            # Penilaian poin kehadiran sesuai ketentuan:
            # Hadir = 1.0, Sakit = 1.0 (disertai toleransi medis formal), Izin = 0.5, Alpa = 0.0
            pts = None
            if status_code:
                if status_code == "HADIR":
                    pts = 1.0
                    subjects_map[sub_key]["hadir_count"] += 1
                elif status_code == "SAKIT":
                    pts = 1.0
                    subjects_map[sub_key]["sakit_count"] += 1
                elif status_code == "IZIN":
                    pts = 0.5
                    subjects_map[sub_key]["izin_count"] += 1
                elif status_code == "ALPA":
                    pts = 0.0
                    subjects_map[sub_key]["alpa_count"] += 1
                subjects_map[sub_key]["total_points"] += pts
                subjects_map[sub_key]["completed_meetings"] += 1
            elif d_str < today_str and m.get("is_recorded"):
                status_code = "ALPA"
                pts = 0.0
                subjects_map[sub_key]["alpa_count"] += 1
                subjects_map[sub_key]["completed_meetings"] += 1

            subjects_map[sub_key]["meetings"].append({
                "pertemuan_ke": m.get("pertemuan_ke"),
                "date": d_str,
                "day": m.get("day"),
                "semester": m.get("semester"),
                "jp": m.get("jp"),
                "time_range": m.get("time_range"),
                "status": status_code,
                "points": pts,
                "notes": notes,
                "is_future": d_str > today_str,
            })

        # Hitung Persentase kehadiran = (jumlah point / total pertemuan berjalan) * 100%
        subject_list = []
        total_points_all = 0.0
        total_completed_all = 0
        below_threshold_count = 0
        max_meetings_count = 0

        for sub_key, data in subjects_map.items():
            completed = data["completed_meetings"]
            pts = data["total_points"]
            total_points_all += pts
            total_completed_all += completed

            if completed > 0:
                pct = round((pts / completed) * 100.0, 1)
            else:
                pct = 100.0

            data["percentage"] = pct
            data["is_below_threshold"] = (pct < 95.0 and completed > 0)
            if data["is_below_threshold"]:
                below_threshold_count += 1

            if len(data["meetings"]) > max_meetings_count:
                max_meetings_count = len(data["meetings"])

            subject_list.append(data)

        subject_list.sort(key=lambda x: x["subject_name"])

        overall_pct = (
            round((total_points_all / total_completed_all) * 100.0, 1)
            if total_completed_all > 0
            else 100.0
        )

        return {
            "student": {
                "id": student.id,
                "name": f"{student.first_name} {student.last_name or ''}".strip(),
                "nis": student.nis,
                "nisn": student.nisn,
                "profile_url": student.profile_url,
                "class_id": enrolled_class.id,
                "class_name": enrolled_class.name,
            },
            "overall": {
                "average_percentage": overall_pct,
                "total_points": total_points_all,
                "total_completed": total_completed_all,
                "subjects_below_75": below_threshold_count,
                "total_subjects": len(subject_list),
                "threshold": 95.0,
            },
            "point_rules": {
                "HADIR": 1.0,
                "SAKIT": 1.0,
                "IZIN": 0.5,
                "ALPA": 0.0,
                "formula": "Persentase = (Jumlah Poin / Total Pertemuan) * 100%",
            },
            "max_meetings": max(max_meetings_count, 16),
            "subjects": subject_list,
        }

    def _verify_teacher_session_access(
        self,
        db: Session,
        id_school_information: str,
        id_class: str,
        day_name: str,
        jp: Optional[str],
        subject_name: Optional[str],
        user_payload: Optional[Dict[str, Any]],
    ) -> bool:
        """Pastikan guru yang login benar-benar mengampu MK & kelas tersebut pada jadwal sah."""
        if self.is_admin_role(user_payload):
            return True

        accessible_slots = self.get_teaching_slots(
            db,
            id_school_information=id_school_information,
            day=day_name,
            id_class=id_class,
            user_payload=user_payload,
        )
        if not accessible_slots:
            return False

        for s in accessible_slots:
            jp_match = (not jp) or (str(s.get("jp")) == str(jp))
            sub_match = (not subject_name) or (
                str(s.get("subject_name", "")).strip().lower() == str(subject_name).strip().lower()
            )
            if jp_match and sub_match:
                return True
        return False

    def get_class_attendance_sheet(
        self,
        db: Session,
        id_school_information: str,
        id_class: str,
        date_str: str,
        jp: Optional[str] = None,
        subject_name: Optional[str] = None,
        user_payload: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """Ambil lembar presensi kelas untuk tanggal dan slot KBM tertentu dengan validasi pengesahan, kalender akademik, & hak akses guru."""
        approval_check = self.check_schedule_approval(db, id_school_information)

        # STRICT RULE 1: Jika jadwal belum disahkan, JANGAN tampilkan siswa dan guru!
        if not approval_check["is_approved"]:
            return {
                "is_schedule_approved": False,
                "is_holiday": False,
                "is_authorized": False,
                "message": (
                    "Jadwal Pelajaran belum disahkan/dikonfirmasi oleh Kepala Sekolah. "
                    "Data siswa dan guru tidak dapat ditampilkan sampai jadwal resmi disahkan."
                ),
                "approval_data": approval_check.get("approval_data"),
                "students": [],
                "recap": {"HADIR": 0, "IZIN": 0, "SAKIT": 0, "ALPA": 0, "TOTAL": 0},
            }

        # STRICT RULE 2: Jika tanggal adalah hari libur (kalender akademik / akhir pekan), JANGAN tampilkan siswa!
        holiday_info = self.check_holiday(db, id_school_information, date_str)
        if holiday_info["is_holiday"]:
            return {
                "is_schedule_approved": True,
                "is_holiday": True,
                "holiday_reason": holiday_info["reason"],
                "is_authorized": True,
                "message": f"Tidak ada pembukaan presensi pada hari libur ({holiday_info['reason']}).",
                "approval_data": approval_check.get("approval_data"),
                "students": [],
                "recap": {"HADIR": 0, "IZIN": 0, "SAKIT": 0, "ALPA": 0, "TOTAL": 0},
            }

        # STRICT RULE 3: Guru hanya bisa mengakses MK & kelas yang diampu
        if not self._verify_teacher_session_access(
            db,
            id_school_information=id_school_information,
            id_class=id_class,
            day_name=holiday_info["day_name"],
            jp=jp,
            subject_name=subject_name,
            user_payload=user_payload,
        ):
            return {
                "is_schedule_approved": True,
                "is_holiday": False,
                "is_authorized": False,
                "message": "Akses ditolak: Anda tidak mengampu mata pelajaran pada kelas atau sesi pertemuan ini.",
                "approval_data": approval_check.get("approval_data"),
                "students": [],
                "recap": {"HADIR": 0, "IZIN": 0, "SAKIT": 0, "ALPA": 0, "TOTAL": 0},
            }

        try:
            date_obj = datetime.strptime(date_str, "%Y-%m-%d").date()
        except ValueError:
            date_obj = datetime.now().date()
            date_str = date_obj.strftime("%Y-%m-%d")

        student_models = self.repository.get_students_by_class_id(db, id_class)
        existing_records = self.repository.get_session_attendances(
            db,
            id_school_information=id_school_information,
            id_class=id_class,
            date_obj=date_obj,
            jp=jp,
            subject_name=subject_name,
        )

        attendance_by_student: Dict[str, StudentAttendanceModel] = {
            r.id_student: r for r in existing_records
        }

        # Cek surat izin yang sudah Dikonfirmasi pada tanggal ini untuk integrasi otomatis
        leave_by_student: Dict[str, tuple] = {}
        try:
            from domains.dailyAttendance.daily_attendance_model import LeaveLetterModel, LetterTypeModel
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
            leave_by_student = {lv.id_student: (lv, lt) for lv, lt in confirmed_leaves}
        except Exception:
            leave_by_student = {}

        recap = {"HADIR": 0, "IZIN": 0, "SAKIT": 0, "ALPA": 0, "TOTAL": len(student_models)}
        student_items = []

        for st in student_models:
            existing = attendance_by_student.get(st.id)
            lv_pair = leave_by_student.get(st.id)

            if existing:
                current_status = existing.status
                current_notes = existing.notes or ""
            elif lv_pair:
                lv, lt = lv_pair
                current_status = (lt.attendance_status or "IZIN").upper()
                plain_reason = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", lv.reason or "")).strip()
                current_notes = f"[Surat {lt.name}] {plain_reason}" if plain_reason else f"[Surat {lt.name} Dikonfirmasi]"
            else:
                current_status = "ALPA"
                current_notes = ""

            if current_status in recap:
                recap[current_status] += 1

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

            full_name = f"{st.first_name} {st.last_name or ''}".strip()
            student_items.append({
                "id_student": st.id,
                "nis": st.nis,
                "nisn": st.nisn,
                "name": full_name,
                "gender": st.gender,
                "profile_url": st.profile_url,
                "status": current_status,
                "notes": current_notes,
                "attendance_id": existing.id_student_attendance if existing else None,
                "leave_letter": leave_info,
            })

        return {
            "is_schedule_approved": True,
            "is_holiday": False,
            "is_authorized": True,
            "message": "Data siswa siap untuk pencatatan presensi.",
            "approval_data": approval_check.get("approval_data"),
            "date": date_str,
            "id_class": id_class,
            "jp": jp,
            "subject_name": subject_name,
            "students": student_items,
            "recap": recap,
        }

    def save_batch_attendance(
        self,
        db: Session,
        payload: BatchStudentAttendanceCreateDto,
        user_payload: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """Menyimpan data presensi banyak siswa dengan validasi pengesahan jadwal, kalender akademik, & otorisasi guru."""
        approval_check = self.check_schedule_approval(db, payload.id_school_information)
        if not approval_check["is_approved"]:
            raise ValueError(
                "Pencatatan presensi ditolak: Roster Jadwal Pelajaran belum disahkan oleh Kepala Sekolah."
            )

        holiday_info = self.check_holiday(db, payload.id_school_information, payload.date)
        if holiday_info["is_holiday"]:
            raise ValueError(
                f"Pencatatan presensi ditolak: Tanggal {payload.date} adalah hari libur ({holiday_info['reason']})."
            )

        if not self._verify_teacher_session_access(
            db,
            id_school_information=payload.id_school_information,
            id_class=payload.id_class,
            day_name=holiday_info["day_name"],
            jp=payload.jp,
            subject_name=payload.subject_name,
            user_payload=user_payload,
        ):
            raise ValueError(
                "Akses ditolak: Anda tidak mengampu mata pelajaran pada kelas atau jam pelajaran ini."
            )

        employee = self.get_employee_by_user(db, user_payload)
        if employee and not payload.id_teacher:
            payload.id_teacher = employee.id
        if employee and not payload.teacher_name:
            payload.teacher_name = employee.formatted_name

        saved = self.repository.save_batch_attendance(db, payload)

        # Simpan juga keterangan agenda mengajar jika dikirim
        if payload.teaching_agenda is not None:
            self._upsert_session_agenda(
                db,
                id_school_information=payload.id_school_information,
                id_class=payload.id_class,
                date_str=payload.date,
                jp=payload.jp,
                subject_name=payload.subject_name,
                teaching_agenda=payload.teaching_agenda,
            )

        return {
            "saved_count": len(saved),
            "date": payload.date,
            "id_class": payload.id_class,
            "jp": payload.jp,
            "subject_name": payload.subject_name,
        }

    def get_recap(
        self,
        db: Session,
        id_school_information: str,
        id_class: Optional[str] = None,
        date_start: Optional[str] = None,
        date_end: Optional[str] = None,
    ) -> Dict[str, int]:
        d_start = datetime.strptime(date_start, "%Y-%m-%d").date() if date_start else None
        d_end = datetime.strptime(date_end, "%Y-%m-%d").date() if date_end else None
        return self.repository.get_recap(db, id_school_information, id_class, d_start, d_end)

    def get_class_subject_meeting_matrix(
        self,
        db: Session,
        id_school_information: str,
        id_class: str,
        subject_name: str,
        semester: Optional[str] = None,
        user_payload: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """Rekap keseluruhan kehadiran siswa per pertemuan (1..N) untuk kelas & mata pelajaran tertentu."""
        meetings_res = self.get_academic_year_meetings(
            db,
            id_school_information=id_school_information,
            id_class=id_class,
            user_payload=user_payload,
        )
        all_meetings = meetings_res.get("meetings") or []
        subject_meetings = [
            m
            for m in all_meetings
            if (m.get("subject_name") or "").strip().lower() == subject_name.strip().lower()
        ]
        if semester and semester.strip().upper() in ("GANJIL", "GENAP"):
            target_sem = semester.strip().upper()
            def _infer_sem(m_item: Dict[str, Any]) -> str:
                s_val = str(m_item.get("semester") or "").strip().upper()
                if "GANJIL" in s_val:
                    return "GANJIL"
                if "GENAP" in s_val:
                    return "GENAP"
                d_str = str(m_item.get("date") or "")
                try:
                    month = int(d_str.split("-")[1])
                    return "GANJIL" if month >= 7 else "GENAP"
                except Exception:
                    return "GANJIL"
            subject_meetings = [m for m in subject_meetings if _infer_sem(m) == target_sem]

        subject_meetings.sort(key=lambda m: (str(m.get("date") or ""), str(m.get("jp") or "")))

        student_models = self.repository.get_students_by_class_id(db, id_class)
        student_models.sort(key=lambda s: (s.first_name or "").lower())

        records = (
            db.query(StudentAttendanceModel)
            .filter(
                StudentAttendanceModel.id_school_information == id_school_information,
                StudentAttendanceModel.id_class == id_class,
                StudentAttendanceModel.deleted_at.is_(None),
            )
            .all()
        )

        code_map = {"HADIR": "H", "IZIN": "I", "SAKIT": "S", "ALPA": "A"}
        by_exact: Dict[Tuple[str, str, str], str] = {}
        by_date: Dict[Tuple[str, str], str] = {}
        recorded_sessions = set()

        for rec in records:
            if rec.subject_name and rec.subject_name.strip().lower() != subject_name.strip().lower():
                continue
            d_str = str(rec.date)
            jp_str = str(rec.jp or "").strip()
            short_code = code_map.get((rec.status or "").upper(), "H")
            by_exact[(rec.id_student, d_str, jp_str)] = short_code
            by_date[(rec.id_student, d_str)] = short_code
            recorded_sessions.add((d_str, jp_str))

        meeting_cols = []
        recorded_meeting_indices = set()
        for idx, m in enumerate(subject_meetings):
            d_str = str(m.get("date") or "")
            jp_str = str(m.get("jp") or "").strip()
            has_records = (d_str, jp_str) in recorded_sessions or any(
                (st.id, d_str) in by_date for st in student_models
            )
            if has_records:
                recorded_meeting_indices.add(idx)
            meeting_cols.append(
                {
                    "meeting_no": idx + 1,
                    "date": d_str,
                    "day": m.get("day") or "",
                    "jp": jp_str,
                    "time_range": m.get("time_range") or "",
                    "has_records": has_records,
                }
            )

        student_rows = []
        for st in student_models:
            statuses: List[Optional[str]] = []
            hadir_count = 0
            counted_meetings = 0

            for idx, mc in enumerate(meeting_cols):
                code = by_exact.get((st.id, mc["date"], mc["jp"])) or by_date.get(
                    (st.id, mc["date"])
                )
                statuses.append(code)
                if code is not None or idx in recorded_meeting_indices:
                    counted_meetings += 1
                    if code == "H":
                        hadir_count += 1

            pct = round((hadir_count / counted_meetings) * 100) if counted_meetings > 0 else 0
            student_rows.append(
                {
                    "id_student": st.id,
                    "nis": st.nis or "-",
                    "name": f"{st.first_name or ''} {st.last_name or ''}".strip(),
                    "gender": st.gender or "-",
                    "statuses": statuses,
                    "hadir_count": hadir_count,
                    "recorded_count": counted_meetings,
                    "percentage": pct,
                }
            )

        return {
            "meetings": meeting_cols,
            "students": student_rows,
        }

    def _ensure_settings_table(self, db: Session):
        try:
            AttendanceSettingModel.__table__.create(bind=db.get_bind(), checkfirst=True)
        except Exception:
            pass

    def get_user_settings(
        self, db: Session, user_payload: Optional[Dict[str, Any]]
    ) -> Dict[str, Any]:
        self._ensure_settings_table(db)
        user_id = (user_payload or {}).get("sub")
        if not user_id:
            return {
                "use_face_verification": True,
                "use_geolocation": True,
                "school_latitude": None,
                "school_longitude": None,
                "max_radius_meters": 200,
            }

        setting = (
            db.query(AttendanceSettingModel)
            .filter(AttendanceSettingModel.user_id == user_id)
            .first()
        )
        if not setting:
            setting = AttendanceSettingModel(
                user_id=user_id,
                use_face_verification=True,
                use_geolocation=True,
                school_latitude=None,
                school_longitude=None,
                max_radius_meters=200,
            )
            db.add(setting)
            db.commit()
            db.refresh(setting)

        return {
            "id_setting": setting.id_setting,
            "user_id": setting.user_id,
            "use_face_verification": bool(setting.use_face_verification),
            "use_geolocation": bool(setting.use_geolocation),
            "school_latitude": setting.school_latitude,
            "school_longitude": setting.school_longitude,
            "max_radius_meters": setting.max_radius_meters,
        }

    def update_user_settings(
        self,
        db: Session,
        user_payload: Optional[Dict[str, Any]],
        payload: AttendanceSettingUpdateDto,
    ) -> Dict[str, Any]:
        self._ensure_settings_table(db)
        user_id = (user_payload or {}).get("sub")
        if not user_id:
            raise ValueError("User tidak terautentikasi.")

        setting = (
            db.query(AttendanceSettingModel)
            .filter(AttendanceSettingModel.user_id == user_id)
            .first()
        )
        if not setting:
            setting = AttendanceSettingModel(user_id=user_id)

        setting.use_face_verification = payload.use_face_verification
        setting.use_geolocation = payload.use_geolocation
        setting.school_latitude = payload.school_latitude
        setting.school_longitude = payload.school_longitude
        setting.max_radius_meters = payload.max_radius_meters

        db.add(setting)
        db.commit()
        db.refresh(setting)

        return {
            "id_setting": setting.id_setting,
            "user_id": setting.user_id,
            "use_face_verification": bool(setting.use_face_verification),
            "use_geolocation": bool(setting.use_geolocation),
            "school_latitude": setting.school_latitude,
            "school_longitude": setting.school_longitude,
            "max_radius_meters": setting.max_radius_meters,
        }

    @staticmethod
    def _haversine_meters(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
        r = 6371000.0
        phi1, phi2 = math.radians(lat1), math.radians(lat2)
        dphi = math.radians(lat2 - lat1)
        dlambda = math.radians(lon2 - lon1)
        a = (
            math.sin(dphi / 2) ** 2
            + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2) ** 2
        )
        return 2 * r * math.atan2(math.sqrt(a), math.sqrt(1 - a))

    def _extract_main_face_with_spoof(self, DeepFace, img_path: str) -> Dict[str, Any]:
        """Ekstrak wajah utama beserta skor anti-spoofing (MiniFASNet)."""
        extract_res = None
        try:
            extract_res = DeepFace.extract_faces(
                img_path=img_path,
                detector_backend="yunet",
                anti_spoofing=True,
                enforce_detection=False,
            )
        except Exception:
            extract_res = DeepFace.extract_faces(
                img_path=img_path,
                detector_backend="opencv",
                anti_spoofing=True,
                enforce_detection=False,
            )

        if not extract_res or not isinstance(extract_res, list):
            raise ValueError(
                "Wajah tidak terdeteksi oleh kamera. Hadapkan wajah Anda secara langsung ke kamera dengan pencahayaan memadai."
            )

        def _face_box(face_dict: Dict[str, Any]) -> Tuple[int, int, int]:
            fa = face_dict.get("facial_area") or {}
            fw = int(fa.get("w", fa.get("width", 0)) or 0)
            fh = int(fa.get("h", fa.get("height", 0)) or 0)
            return fw, fh, fw * fh

        valid_detected = [
            f
            for f in extract_res
            if isinstance(f, dict)
            and _face_box(f)[0] >= 65
            and _face_box(f)[1] >= 65
            and (f.get("confidence") is None or float(f.get("confidence", 1.0)) >= 0.70)
        ]
        if not valid_detected:
            raise ValueError(
                "Wajah tidak terdeteksi dengan jelas di kamera. Pastikan wajah tidak tertutup masker atau bayangan gelap."
            )
        if len(valid_detected) > 1:
            valid_detected.sort(key=lambda f: _face_box(f)[2], reverse=True)
            main_area = max(1, _face_box(valid_detected[0])[2])
            significant_others = [
                f
                for f in valid_detected[1:]
                if _face_box(f)[2] >= main_area * 0.45
                and (f.get("confidence") is None or float(f.get("confidence", 1.0)) >= 0.75)
            ]
            if significant_others:
                raise ValueError(
                    "Terdeteksi lebih dari 1 wajah di kamera. Pastikan hanya wajah Anda sendiri yang berada di depan kamera saat melakukan presensi."
                )
            valid_detected = [valid_detected[0]]

        return valid_detected[0]

    def _detect_screen_bezel_spoof(self, img_path: str, facial_area: Dict[str, Any]) -> bool:
        """Deteksi bingkai layar HP/tablet persegi panjang atau garis tepi bezel gelap di sekitar wajah."""
        try:
            import cv2
            import numpy as np

            img = cv2.imread(img_path)
            if img is None:
                return False

            img_h, img_w = img.shape[:2]
            fx = int(facial_area.get("x", facial_area.get("left", 0)) or 0)
            fy = int(facial_area.get("y", facial_area.get("top", 0)) or 0)
            fw = int(facial_area.get("w", facial_area.get("width", 0)) or 0)
            fh = int(facial_area.get("h", facial_area.get("height", 0)) or 0)
            face_area = max(1, fw * fh)
            cx, cy = fx + fw / 2.0, fy + fh / 2.0

            gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
            blurred = cv2.GaussianBlur(gray, (5, 5), 0)
            edges = cv2.Canny(blurred, 50, 150)
            kernel = np.ones((3, 3), np.uint8)
            edges = cv2.dilate(edges, kernel, iterations=1)

            contours, _ = cv2.findContours(edges, cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE)
            img_area = img_h * img_w

            for cnt in contours:
                area = cv2.contourArea(cnt)
                if area < face_area * 1.4 or area > img_area * 0.92:
                    continue
                peri = cv2.arcLength(cnt, True)
                approx = cv2.approxPolyDP(cnt, 0.02 * peri, True)
                if len(approx) != 4 or not cv2.isContourConvex(approx):
                    continue
                rx, ry, rw, rh = cv2.boundingRect(approx)
                rect_area = max(1, rw * rh)
                rectangularity = area / float(rect_area)
                # Bingkai persegi panjang tegas membungkus titik tengah wajah
                if (
                    rectangularity >= 0.88
                    and rx < cx < rx + rw
                    and ry < cy < ry + rh
                    and rw >= fw * 1.15
                    and rh >= fh * 1.15
                ):
                    return True

            # Deteksi garis lurus bezel layar HP (misal hanya sisi kiri/kanan yang masuk frame)
            lines = cv2.HoughLinesP(
                edges,
                rho=1,
                theta=np.pi / 180,
                threshold=80,
                minLineLength=max(80, int(min(img_h, img_w) * 0.35)),
                maxLineGap=20,
            )
            if lines is not None:
                for line in lines:
                    x1, y1, x2, y2 = line[0]
                    dx, dy = abs(x2 - x1), abs(y2 - y1)
                    # Garis vertikal tegas di kiri/kanan wajah dengan sisi luar jauh lebih gelap (bezel HP)
                    if dx <= 8 and dy >= img_h * 0.35:
                        lx = (x1 + x2) // 2
                        if lx > 18 and lx < img_w - 18 and (lx < fx or lx > fx + fw):
                            y_top, y_bot = min(y1, y2), max(y1, y2)
                            left_strip = gray[y_top:y_bot, max(0, lx - 16):max(1, lx - 3)]
                            right_strip = gray[y_top:y_bot, min(img_w - 1, lx + 3):min(img_w, lx + 16)]
                            if left_strip.size > 0 and right_strip.size > 0:
                                l_mean = float(np.mean(left_strip))
                                r_mean = float(np.mean(right_strip))
                                # Sisi yang menghadap wajah terang, sisi luar gelap (bezel hitam HP)
                                if lx > fx + fw and (l_mean - r_mean) >= 28 and r_mean < 65:
                                    return True
                                if lx < fx and (r_mean - l_mean) >= 28 and l_mean < 65:
                                    return True
                    # Garis horizontal tegas di atas/bawah wajah dengan sisi luar bezel gelap
                    elif dy <= 8 and dx >= img_w * 0.35:
                        ly = (y1 + y2) // 2
                        if ly > 18 and ly < img_h - 18 and (ly < fy or ly > fy + fh):
                            x_left, x_right = min(x1, x2), max(x1, x2)
                            top_strip = gray[max(0, ly - 16):max(1, ly - 3), x_left:x_right]
                            bot_strip = gray[min(img_h - 1, ly + 3):min(img_h, ly + 16), x_left:x_right]
                            if top_strip.size > 0 and bot_strip.size > 0:
                                t_mean = float(np.mean(top_strip))
                                b_mean = float(np.mean(bot_strip))
                                if ly > fy + fh and (t_mean - b_mean) >= 28 and b_mean < 65:
                                    return True
                                if ly < fy and (b_mean - t_mean) >= 28 and t_mean < 65:
                                    return True
            return False
        except Exception:
            return False

    def _verify_active_liveness(
        self,
        DeepFace,
        path1: str,
        det1: Dict[str, Any],
        path2: str,
        det2: Dict[str, Any],
        challenge: Optional[str] = None,
    ) -> None:
        """Pastikan Frame 1 dan Frame 2 berasal dari wajah 3D hidup yang sama (bukan foto statis/layar HP)."""
        import cv2
        import numpy as np

        if det2.get("is_real") is False:
            s2 = float(det2.get("antispoof_score") or 0.0)
            raise ValueError(
                f"Presensi ditolak! Foto tantangan terdeteksi palsu/layar HP (Anti-Spoofing FAKE: {s2:.2f})."
            )

        # Pastikan kedua frame adalah orang yang sama
        same_person = DeepFace.verify(
            img1_path=path1,
            img2_path=path2,
            model_name="ArcFace",
            detector_backend="yunet",
            enforce_detection=False,
            distance_metric="cosine",
        )
        if same_person.get("distance", 1.0) > 0.80:   # threshold longgar antar 2 frame selfie
            raise ValueError(
                "Verifikasi liveness gagal: wajah pada foto pertama dan foto tantangan tidak cocok."
            )

        # Bandingkan crop wajah yang dinormalisasi untuk mendeteksi foto statis
        face1 = det1.get("face")
        face2 = det2.get("face")
        mean_diff = 10.0
        if isinstance(face1, np.ndarray) and isinstance(face2, np.ndarray) and face1.size > 0 and face2.size > 0:
            f1_u8 = (face1 * 255).astype(np.uint8) if face1.max() <= 1.0 else face1.astype(np.uint8)
            f2_u8 = (face2 * 255).astype(np.uint8) if face2.max() <= 1.0 else face2.astype(np.uint8)
            g1 = cv2.resize(cv2.cvtColor(f1_u8, cv2.COLOR_RGB2GRAY) if f1_u8.ndim == 3 else f1_u8, (128, 128))
            g2 = cv2.resize(cv2.cvtColor(f2_u8, cv2.COLOR_RGB2GRAY) if f2_u8.ndim == 3 else f2_u8, (128, 128))
            # Normalisasi pencahayaan (z-score) agar perbedaan kecerahan layar tidak menipu
            g1_n = (g1.astype(np.float32) - g1.mean()) / (g1.std() + 1e-5)
            g2_n = (g2.astype(np.float32) - g2.mean()) / (g2.std() + 1e-5)
            mean_diff = float(np.mean(np.abs(g1_n - g2_n)))

        fa1 = det1.get("facial_area") or {}
        fa2 = det2.get("facial_area") or {}
        le1, re1, n1 = fa1.get("left_eye"), fa1.get("right_eye"), fa1.get("nose")
        le2, re2, n2 = fa2.get("left_eye"), fa2.get("right_eye"), fa2.get("nose")

        yaw_delta = None
        if le1 and re1 and n1 and le2 and re2 and n2:
            eye_dx1 = max(1.0, abs(float(re1[0]) - float(le1[0])))
            eye_dx2 = max(1.0, abs(float(re2[0]) - float(le2[0])))
            yaw1 = (float(n1[0]) - min(float(le1[0]), float(re1[0]))) / eye_dx1
            yaw2 = (float(n2[0]) - min(float(le2[0]), float(re2[0]))) / eye_dx2
            yaw_delta = abs(yaw2 - yaw1)

        chal = (challenge or "").upper()
        if chal in ("TOLEH_KIRI", "TOLEH_KANAN"):
            # Foto datar 2D dari HP tidak bisa mengubah rasio yaw 3D (hidung vs kedua mata)
            # Threshold diturunkan agar toleran: perlu salah SATU dari dua kondisi terpenuhi
            yaw_ok = yaw_delta is not None and yaw_delta >= 0.025   # gerakan kepala kecil pun valid
            diff_ok = mean_diff >= 0.18                              # perubahan ekspresi/pencahayaan
            if not yaw_ok and not diff_ok:
                raise ValueError(
                    "Liveness gagal! Tidak terdeteksi gerakan menoleh 3D yang valid (terindikasi foto/layar HP statis). "
                    "Silakan hadapkan wajah asli Anda dan tolehkan kepala sedikit sesuai instruksi."
                )
        else:
            # Tantangan senyum/kedip: cukup ada perubahan ekspresi atau yaw
            diff_ok = mean_diff >= 0.12
            yaw_ok = yaw_delta is not None and yaw_delta >= 0.025
            if not diff_ok and not yaw_ok:
                raise ValueError(
                    "Liveness gagal! Ekspresi/gerakan wajah tidak berubah antar foto (terindikasi foto statis / layar HP). "
                    "Silakan ikuti instruksi tantangan dengan wajah asli Anda."
                )

    def scan_student_attendance(
        self,
        db: Session,
        payload: ScanAttendanceDto,
        user_payload: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """Catat presensi siswa melalui Scan Barcode/QR Guru dengan verifikasi wajah DeepFace & Anti-Spoofing (MiniFASNet) serta Geolocation."""
        approval_check = self.check_schedule_approval(db, payload.id_school_information)
        if not approval_check["is_approved"]:
            raise ValueError(
                "Scan presensi ditolak: Roster Jadwal Pelajaran belum disahkan oleh Kepala Sekolah."
            )

        holiday_info = self.check_holiday(db, payload.id_school_information, payload.date)
        if holiday_info["is_holiday"]:
            raise ValueError(
                f"Scan presensi ditolak: Tanggal {payload.date} adalah hari libur ({holiday_info['reason']})."
            )

        user_roles_lower = [str(r).lower() for r in (user_payload.get("roles") or [])] if user_payload else []
        active_role_lower = str(user_payload.get("active_role") or "").lower() if user_payload else ""
        is_student_user = (
            (
                user_payload.get("user_type") in ("student", "siswa")
                or active_role_lower in ("student", "siswa")
                or any(r in ("student", "siswa") for r in user_roles_lower)
            )
            if user_payload
            else False
        )

        student = None
        teacher_id = payload.id_teacher
        teacher_name = payload.teacher_name

        if is_student_user:
            # Siswa login mandiri yang melakukan scan QR barcode guru
            current_user_id = user_payload.get("sub") or user_payload.get("user_id")
            student = (
                db.query(StudentModel)
                .join(
                    class_student_association,
                    StudentModel.id == class_student_association.c.id_student,
                )
                .filter(
                    class_student_association.c.id_class == payload.id_class,
                    StudentModel.user_id == current_user_id,
                    StudentModel.deleted_at.is_(None),
                )
                .first()
            )
            if not student and payload.barcode_value:
                b_clean = payload.barcode_value.strip()
                student = (
                    db.query(StudentModel)
                    .join(
                        class_student_association,
                        StudentModel.id == class_student_association.c.id_student,
                    )
                    .filter(
                        class_student_association.c.id_class == payload.id_class,
                        StudentModel.deleted_at.is_(None),
                        (
                            (StudentModel.nis == b_clean)
                            | (StudentModel.nisn == b_clean)
                            | (StudentModel.id == b_clean)
                        ),
                    )
                    .first()
                )
            if not student:
                raise ValueError("Akses ditolak: Anda tidak terdaftar sebagai siswa aktif pada kelas ini.")

            # Pastikan kelas ini memiliki jadwal sah untuk sesi & mapel ini pada hari tersebut
            class_slots = self.get_teaching_slots(
                db,
                id_school_information=payload.id_school_information,
                day=holiday_info["day_name"],
                id_class=payload.id_class,
                user_payload={"roles": ["admin"]},
            )
            matched_slot = next(
                (
                    s
                    for s in class_slots
                    if (not payload.jp or str(s.get("jp")) == str(payload.jp))
                    and (not payload.subject_name or s.get("subject_name") == payload.subject_name)
                ),
                None,
            )
            if not matched_slot:
                raise ValueError(
                    f"Sesi KBM {payload.subject_name or ''} {payload.jp or ''} tidak terjadwal untuk kelas ini pada hari {holiday_info['day_name']}."
                )

            # Validasi status pembukaan sesi & token barcode
            session_obj = self._get_attendance_session_record(
                db,
                id_school_information=payload.id_school_information,
                id_class=payload.id_class,
                date_str=payload.date,
                jp=payload.jp,
                subject_name=payload.subject_name,
            )
            if not session_obj or session_obj.status == "BELUM_DIBUKA":
                raise ValueError("Presensi sesi ini belum dibuka oleh guru.")
            if session_obj.status == "DITUTUP":
                raise ValueError("Presensi sesi ini sudah ditutup oleh guru. Barcode tidak dapat digunakan.")
            if not payload.session_token or payload.session_token != session_obj.session_token:
                raise ValueError(
                    "Barcode sudah tidak berlaku karena guru telah membuka kembali sesi presensi. Silakan scan barcode terbaru."
                )
            if not teacher_id:
                teacher_id = matched_slot.get("teacher_id") or matched_slot.get("id_employee")
            if not teacher_name:
                teacher_name = matched_slot.get("teacher_name")
        else:
            # Guru atau Admin yang melakukan scan barcode siswa
            if not self._verify_teacher_session_access(
                db,
                id_school_information=payload.id_school_information,
                id_class=payload.id_class,
                day_name=holiday_info["day_name"],
                jp=payload.jp,
                subject_name=payload.subject_name,
                user_payload=user_payload,
            ):
                raise ValueError(
                    "Akses ditolak: Anda tidak mengampu mata pelajaran pada kelas atau sesi ini."
                )

            barcode_clean = payload.barcode_value.strip() if payload.barcode_value else ""
            student = (
                db.query(StudentModel)
                .join(
                    class_student_association,
                    StudentModel.id == class_student_association.c.id_student,
                )
                .filter(
                    class_student_association.c.id_class == payload.id_class,
                    StudentModel.deleted_at.is_(None),
                    (
                        (StudentModel.nis == barcode_clean)
                        | (StudentModel.nisn == barcode_clean)
                        | (StudentModel.id == barcode_clean)
                    ),
                )
                .first()
            )
            if not student:
                raise ValueError(
                    f"Siswa dengan kode/NIS/NISN '{barcode_clean}' tidak ditemukan pada kelas ini."
                )

            employee = self.get_employee_by_user(db, user_payload)
            if not teacher_id and employee:
                teacher_id = employee.id
            if not teacher_name and employee:
                teacher_name = employee.formatted_name

        student_name = f"{student.first_name} {student.last_name or ''}".strip()
        settings = self.get_user_settings(db, user_payload)
        if settings.get("school_latitude") is None or settings.get("school_longitude") is None:
            school_setting = None
            if is_student_user and "session_obj" in locals() and session_obj and getattr(session_obj, "opened_by", None):
                school_setting = (
                    db.query(AttendanceSettingModel)
                    .filter(
                        AttendanceSettingModel.user_id == session_obj.opened_by,
                        AttendanceSettingModel.school_latitude.isnot(None),
                        AttendanceSettingModel.school_longitude.isnot(None),
                    )
                    .first()
                )
            if not school_setting:
                school_setting = (
                    db.query(AttendanceSettingModel)
                    .filter(
                        AttendanceSettingModel.school_latitude.isnot(None),
                        AttendanceSettingModel.school_longitude.isnot(None),
                    )
                    .order_by(AttendanceSettingModel.updated_at.desc())
                    .first()
                )
            if school_setting:
                settings["school_latitude"] = school_setting.school_latitude
                settings["school_longitude"] = school_setting.school_longitude
                settings["max_radius_meters"] = school_setting.max_radius_meters
                settings["use_geolocation"] = bool(school_setting.use_geolocation)
                settings["use_face_verification"] = bool(school_setting.use_face_verification)

        # 1. Geolocation Check (jika aktif)
        geo_verified = False
        distance_meters: Optional[float] = None
        if settings["use_geolocation"]:
            if payload.latitude is None or payload.longitude is None:
                raise ValueError(
                    "Lokasi GPS diperlukan karena fitur Geolocation sedang aktif. Izinkan akses lokasi di browser perangkat Anda."
                )
            if (
                settings["school_latitude"] is not None
                and settings["school_longitude"] is not None
            ):
                distance_meters = self._haversine_meters(
                    payload.latitude,
                    payload.longitude,
                    float(settings["school_latitude"]),
                    float(settings["school_longitude"]),
                )
                max_r = int(settings["max_radius_meters"] or 200)
                if distance_meters > max_r:
                    raise ValueError(
                        f"Lokasi berada di luar radius sekolah ({int(distance_meters)}m > batas {max_r}m)."
                    )
            geo_verified = True

        # 2. DeepFace Verification with Anti-Spoofing (jika aktif)
        face_verified = False
        face_distance: Optional[float] = None
        antispoof_verified = False
        antispoof_score: Optional[float] = None

        if settings["use_face_verification"]:
            if not payload.face_image_base64:
                raise ValueError(
                    "Foto kamera wajah diperlukan untuk verifikasi presensi (DeepFace + Anti-Spoofing)."
                )
            if not student.profile_url:
                raise ValueError(
                    f"Siswa {student_name} belum memiliki foto profil terdaftar untuk dicocokkan oleh DeepFace."
                )

            upload_rec = (
                db.query(UploadFileModel)
                .filter(UploadFileModel.id == student.profile_url)
                .first()
            )
            if not upload_rec or not upload_rec.file_url:
                raise ValueError(
                    f"File foto profil siswa {student_name} tidak ditemukan di server."
                )

            ref_path = upload_rec.file_url
            if not os.path.isabs(ref_path):
                ref_path = os.path.join(os.getcwd(), ref_path)
            if not os.path.exists(ref_path):
                raise ValueError(
                    f"File foto profil siswa {student_name} tidak tersedia di penyimpanan ({upload_rec.file_url})."
                )

            b64_data = payload.face_image_base64
            if "," in b64_data:
                b64_data = b64_data.split(",", 1)[1]

            tmp_path = None
            liveness_path = None
            main_face_crop_path = None
            try:
                img_bytes = base64.b64decode(b64_data)
                with tempfile.NamedTemporaryFile(delete=False, suffix=".jpg") as tmp:
                    tmp.write(img_bytes)
                    tmp_path = tmp.name

                if payload.liveness_image_base64:
                    b64_live = payload.liveness_image_base64
                    if "," in b64_live:
                        b64_live = b64_live.split(",", 1)[1]
                    live_bytes = base64.b64decode(b64_live)
                    with tempfile.NamedTemporaryFile(delete=False, suffix=".jpg") as tmp_l:
                        tmp_l.write(live_bytes)
                        liveness_path = tmp_l.name

                # Pastikan model DeepFace sudah siap sebelum inferensi paralel
                self._warmup_deepface_safe()
                from deepface import DeepFace

                # Perkecil resolusi gambar tinggi agar proses pada CPU 2-core jauh lebih cepat
                if liveness_path:
                    f_res1 = _FACE_EXECUTOR.submit(self._resize_image_for_inference, tmp_path)
                    f_res2 = _FACE_EXECUTOR.submit(self._resize_image_for_inference, liveness_path)
                    f_res1.result()
                    f_res2.result()
                else:
                    self._resize_image_for_inference(tmp_path)

                # Langkah A: Deteksi Anti-Spoofing (MiniFASNet via DeepFace) - paralel 2 core jika ada frame liveness
                if liveness_path:
                    fut_main = _FACE_EXECUTOR.submit(self._extract_main_face_with_spoof, DeepFace, tmp_path)
                    fut_live = _FACE_EXECUTOR.submit(self._extract_main_face_with_spoof, DeepFace, liveness_path)
                    main_detected = fut_main.result()
                    live_detected = fut_live.result()
                else:
                    main_detected = self._extract_main_face_with_spoof(DeepFace, tmp_path)
                    live_detected = None

                # Validasi jarak wajah utama (ketat terhadap jarak terlalu dekat/terpotong) & skor anti-spoofing
                _img_chk, _ih, _iw, _cx, _cy, _cw, _ch = self._validate_face_distance_and_spoof(
                    tmp_path, main_detected, check_spoof=True
                )
                score_val = main_detected.get("antispoof_score")
                antispoof_score = float(score_val) if score_val is not None else 1.0

                if liveness_path and live_detected is not None:
                    self._validate_face_distance_and_spoof(
                        liveness_path, live_detected, check_spoof=True
                    )

                # Langkah A2: Deteksi bingkai layar HP / kertas di sekitar wajah (paralel jika ada liveness)
                if liveness_path and live_detected is not None:
                    fut_bez1 = _FACE_EXECUTOR.submit(
                        self._detect_screen_bezel_spoof, tmp_path, main_detected.get("facial_area") or {}
                    )
                    fut_bez2 = _FACE_EXECUTOR.submit(
                        self._detect_screen_bezel_spoof, liveness_path, live_detected.get("facial_area") or {}
                    )
                    if fut_bez1.result():
                        raise ValueError(
                            "Presensi ditolak! Terdeteksi bingkai layar/perangkat lain di sekitar wajah. "
                            "Harap gunakan wajah asli Anda secara langsung di depan kamera!"
                        )
                    if fut_bez2.result():
                        raise ValueError(
                            "Presensi ditolak! Terdeteksi bingkai layar/perangkat lain pada foto tantangan."
                        )
                else:
                    if self._detect_screen_bezel_spoof(tmp_path, main_detected.get("facial_area") or {}):
                        raise ValueError(
                            "Presensi ditolak! Terdeteksi bingkai layar/perangkat lain di sekitar wajah. "
                            "Harap gunakan wajah asli Anda secara langsung di depan kamera!"
                        )

                antispoof_verified = True

                # Langkah B: Persiapkan crop wajah utama untuk pencocokan DeepFace Verify
                import cv2 as _cv2_chk
                verify_input_path = tmp_path
                if _img_chk is not None and _cw > 0 and _ch > 0:
                    _pad_x = int(_cw * 0.25)
                    _pad_y = int(_ch * 0.25)
                    _x1 = max(0, _cx - _pad_x)
                    _y1 = max(0, _cy - _pad_y)
                    _x2 = min(_iw, _cx + _cw + _pad_x)
                    _y2 = min(_ih, _cy + _ch + _pad_y)
                    _cropped = _img_chk[_y1:_y2, _x1:_x2]
                    if _cropped.size > 0:
                        with tempfile.NamedTemporaryFile(delete=False, suffix=".jpg") as tmp_c:
                            main_face_crop_path = tmp_c.name
                        _cv2_chk.imwrite(main_face_crop_path, _cropped)
                        verify_input_path = main_face_crop_path

                def _run_face_verify():
                    return DeepFace.verify(
                        img1_path=verify_input_path,
                        img2_path=ref_path,
                        model_name="ArcFace",
                        detector_backend="yunet",
                        enforce_detection=True,
                        distance_metric="cosine",
                        align=True,
                    )

                FACE_DISTANCE_THRESHOLD = 0.60
                try:
                    # Jalankan Active Liveness & Verifikasi ArcFace secara paralel di 2 core
                    if liveness_path and live_detected is not None:
                        fut_live_chk = _FACE_EXECUTOR.submit(
                            self._verify_active_liveness,
                            DeepFace,
                            tmp_path,
                            main_detected,
                            liveness_path,
                            live_detected,
                            payload.liveness_challenge,
                        )
                        fut_verify = _FACE_EXECUTOR.submit(_run_face_verify)
                        fut_live_chk.result()
                        verify_res = fut_verify.result()
                    else:
                        verify_res = _run_face_verify()
                except ValueError as ve_inner:
                    # Pertahankan pesan error liveness yang spesifik; bungkus error deteksi wajah ArcFace
                    msg_inner = str(ve_inner)
                    if "Presensi ditolak" in msg_inner or "Verifikasi liveness gagal" in msg_inner:
                        raise
                    raise ValueError(
                        f"Verifikasi wajah gagal: wajah tidak terdeteksi dengan jelas pada foto kamera atau foto profil {student_name}."
                    )

                face_distance = float(verify_res.get("distance", 1.0))
                is_verified = bool(verify_res.get("verified", False))
                if not is_verified or face_distance > FACE_DISTANCE_THRESHOLD:
                    raise ValueError(
                        f"Verifikasi wajah gagal: wajah kamera tidak cocok dengan foto profil siswa {student_name} "
                        f"(jarak kemiripan: {face_distance:.3f}, batas maksimal: {FACE_DISTANCE_THRESHOLD}). "
                        f"Pastikan Anda menggunakan akun Anda sendiri, wajah terlihat jelas, dan pencahayaan cukup."
                    )
                face_verified = True
            except ValueError:
                raise
            except Exception as df_err:
                raise ValueError(
                    f"Gagal memverifikasi wajah dengan DeepFace: {str(df_err)}"
                )
            finally:
                for p in (tmp_path, liveness_path, main_face_crop_path):
                    if p and os.path.exists(p):
                        try:
                            os.remove(p)
                        except Exception:
                            pass

        # Simpan presensi siswa sebagai HADIR
        note_parts = ["Scan Barcode Guru" if is_student_user else "Scan Barcode"]
        if face_verified:
            spoof_txt = f"Anti-Spoofing ASLI: {antispoof_score:.2f}" if antispoof_score is not None else "Anti-Spoofing ASLI"
            note_parts.append(f"DeepFace Verified ({spoof_txt})")
        if geo_verified:
            coord_txt = f"GPS ({payload.latitude:.5f}, {payload.longitude:.5f})"
            if distance_meters is not None:
                coord_txt += f" [{int(distance_meters)}m]"
            note_parts.append(coord_txt)

        batch_dto = BatchStudentAttendanceCreateDto(
            id_school_information=payload.id_school_information,
            id_class=payload.id_class,
            id_teacher=teacher_id,
            teacher_name=teacher_name,
            subject_name=payload.subject_name,
            date=payload.date,
            day=payload.day,
            jp=payload.jp,
            time_range=payload.time_range,
            attendances=[
                {
                    "id_student": student.id,
                    "status": "HADIR",
                    "notes": " • ".join(note_parts),
                }
            ],
        )
        self.repository.save_batch_attendance(db, batch_dto)

        return {
            "id_student": student.id,
            "name": student_name,
            "nis": student.nis,
            "nisn": student.nisn,
            "status": "HADIR",
            "face_verified": face_verified,
            "face_distance": face_distance,
            "antispoof_verified": antispoof_verified,
            "antispoof_score": antispoof_score,
            "geo_verified": geo_verified,
            "distance_meters": round(distance_meters, 1) if distance_meters is not None else None,
            "notes": " • ".join(note_parts),
        }

    def _ensure_session_table(self, db: Session) -> None:
        try:
            bind = db.get_bind()
            AttendanceSessionModel.__table__.create(bind=bind, checkfirst=True)
            from sqlalchemy import inspect as sqla_inspect, text as sqla_text
            cols = [c["name"] for c in sqla_inspect(bind).get_columns("attendance_sessions")]
            if "teaching_agenda" not in cols:
                db.execute(sqla_text("ALTER TABLE attendance_sessions ADD COLUMN teaching_agenda TEXT"))
                db.commit()
        except Exception:
            try:
                db.rollback()
            except Exception:
                pass

    def _get_attendance_session_record(
        self,
        db: Session,
        id_school_information: str,
        id_class: str,
        date_str: str,
        jp: Optional[str] = None,
        subject_name: Optional[str] = None,
    ) -> Optional[AttendanceSessionModel]:
        self._ensure_session_table(db)
        parsed_date = datetime.strptime(date_str, "%Y-%m-%d").date()
        query = db.query(AttendanceSessionModel).filter(
            AttendanceSessionModel.id_school_information == id_school_information,
            AttendanceSessionModel.id_class == id_class,
            AttendanceSessionModel.date == parsed_date,
        )
        if jp is not None and str(jp).strip() != "":
            query = query.filter(AttendanceSessionModel.jp == str(jp))
        if subject_name:
            query = query.filter(AttendanceSessionModel.subject_name == subject_name)
        return query.first()

    def get_attendance_session_status(
        self,
        db: Session,
        id_school_information: str,
        id_class: str,
        date_str: str,
        jp: Optional[str] = None,
        subject_name: Optional[str] = None,
    ) -> Dict[str, Any]:
        session_obj = self._get_attendance_session_record(
            db, id_school_information, id_class, date_str, jp, subject_name
        )
        if not session_obj:
            return {
                "status": "BELUM_DIBUKA",
                "session_token": None,
                "teaching_agenda": "",
            }
        return {
            "status": session_obj.status,
            "session_token": session_obj.session_token if session_obj.status == "DIBUKA" else None,
            "teaching_agenda": session_obj.teaching_agenda or "",
        }

    def _upsert_session_agenda(
        self,
        db: Session,
        id_school_information: str,
        id_class: str,
        date_str: str,
        jp: Optional[str],
        subject_name: Optional[str],
        teaching_agenda: str,
    ) -> AttendanceSessionModel:
        self._ensure_session_table(db)
        session_obj = self._get_attendance_session_record(
            db,
            id_school_information=id_school_information,
            id_class=id_class,
            date_str=date_str,
            jp=jp,
            subject_name=subject_name,
        )
        parsed_date = datetime.strptime(date_str, "%Y-%m-%d").date()
        if not session_obj:
            session_obj = AttendanceSessionModel(
                id_school_information=id_school_information,
                id_class=id_class,
                date=parsed_date,
                jp=str(jp) if jp is not None else None,
                subject_name=subject_name,
                status="BELUM_DIBUKA",
            )
            db.add(session_obj)
        session_obj.teaching_agenda = teaching_agenda
        db.commit()
        db.refresh(session_obj)
        return session_obj

    def update_attendance_session_agenda(
        self,
        db: Session,
        payload,
    ) -> Dict[str, Any]:
        session_obj = self._upsert_session_agenda(
            db,
            id_school_information=payload.id_school_information,
            id_class=payload.id_class,
            date_str=payload.date,
            jp=payload.jp,
            subject_name=payload.subject_name,
            teaching_agenda=payload.teaching_agenda or "",
        )
        return {
            "status": session_obj.status,
            "session_token": session_obj.session_token if session_obj.status == "DIBUKA" else None,
            "teaching_agenda": session_obj.teaching_agenda or "",
        }

    def update_attendance_session_status(
        self,
        db: Session,
        payload: AttendanceSessionActionDto,
        user_payload: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        self._ensure_session_table(db)
        action = (payload.action or "").strip().upper()
        if action not in ("OPEN", "CLOSE"):
            raise ValueError("Action harus bernilai 'OPEN' atau 'CLOSE'.")

        session_obj = self._get_attendance_session_record(
            db,
            id_school_information=payload.id_school_information,
            id_class=payload.id_class,
            date_str=payload.date,
            jp=payload.jp,
            subject_name=payload.subject_name,
        )
        parsed_date = datetime.strptime(payload.date, "%Y-%m-%d").date()
        user_id = (user_payload.get("sub") or user_payload.get("user_id")) if user_payload else None

        if not session_obj:
            session_obj = AttendanceSessionModel(
                id_school_information=payload.id_school_information,
                id_class=payload.id_class,
                date=parsed_date,
                jp=str(payload.jp) if payload.jp is not None else None,
                subject_name=payload.subject_name,
                status="BELUM_DIBUKA",
            )
            db.add(session_obj)

        if action == "OPEN":
            session_obj.status = "DIBUKA"
            # Selalu buat token baru agar barcode lama tidak dapat dipakai lagi
            session_obj.session_token = str(uuid.uuid4())
            session_obj.opened_by = user_id
        else:
            session_obj.status = "DITUTUP"

        db.commit()
        db.refresh(session_obj)
        return {
            "status": session_obj.status,
            "session_token": session_obj.session_token if session_obj.status == "DIBUKA" else None,
            "teaching_agenda": session_obj.teaching_agenda or "",
        }

    @staticmethod
    def _strip_agenda_html(raw: Optional[str]) -> str:
        if not raw:
            return "-"
        txt = re.sub(r"<\s*br\s*/?>", "\n", raw, flags=re.IGNORECASE)
        txt = re.sub(r"</\s*(p|div|li|h[1-6])\s*>", "\n", txt, flags=re.IGNORECASE)
        txt = re.sub(r"<[^>]+>", " ", txt)
        txt = html.unescape(txt)
        lines = [re.sub(r"\s+", " ", ln).strip() for ln in txt.splitlines()]
        cleaned = "\n".join(ln for ln in lines if ln)
        return cleaned or "-"

    def export_teaching_agenda_docx(
        self,
        db: Session,
        id_school_information: str,
        id_class: str,
        subject_name: str,
        user_payload: Optional[Dict[str, Any]] = None,
    ) -> Tuple[bytes, str]:
        """Export Buku Agenda Mengajar Guru (Cover FM/03/02/03 + Tabel Agenda Pertemuan)."""
        from docx import Document
        from docx.shared import Inches, Pt
        from docx.enum.text import WD_ALIGN_PARAGRAPH
        from docx.enum.table import WD_TABLE_ALIGNMENT, WD_ALIGN_VERTICAL
        from docx.oxml import OxmlElement
        from docx.oxml.ns import qn
        from domains.major.major_model import MajorModel

        school_info = (
            db.query(SchoolInformationModel)
            .filter(SchoolInformationModel.id == id_school_information)
            .first()
        )
        cls_obj = db.query(ClassModel).filter(ClassModel.id == id_class).first()
        class_name = cls_obj.name if cls_obj else "-"
        periode = school_info.periode if school_info else "-"

        teacher_name = "-"
        if user_payload:
            uid = user_payload.get("sub") or user_payload.get("user_id")
            if uid:
                emp = (
                    db.query(EmployeeModel)
                    .filter(EmployeeModel.user_id == uid, EmployeeModel.deleted_at.is_(None))
                    .first()
                )
                if emp:
                    teacher_name = f"{emp.first_name} {emp.last_name or ''}".strip()
            if teacher_name == "-":
                teacher_name = user_payload.get("full_name") or user_payload.get("name") or "-"

        majors = (
            db.query(MajorModel)
            .filter(MajorModel.deleted_at.is_(None))
            .order_by(MajorModel.name.asc())
            .all()
        )
        major_names = [m.name.upper() for m in majors if m.name] or [
            "AKUNTANSI KEUANGAN LEMBAGA",
            "OTOMATISASI TATA KELOLA PERKANTORAN",
            "TEKNIK KOMPUTER DAN JARINGAN",
        ]

        sessions = (
            db.query(AttendanceSessionModel)
            .filter(
                AttendanceSessionModel.id_school_information == id_school_information,
                AttendanceSessionModel.id_class == id_class,
                AttendanceSessionModel.subject_name == subject_name,
            )
            .order_by(AttendanceSessionModel.date.asc(), AttendanceSessionModel.jp.asc())
            .all()
        )

        att_records = (
            db.query(StudentAttendanceModel, StudentModel)
            .join(StudentModel, StudentModel.id == StudentAttendanceModel.id_student)
            .filter(
                StudentAttendanceModel.id_school_information == id_school_information,
                StudentAttendanceModel.id_class == id_class,
                StudentAttendanceModel.subject_name == subject_name,
            )
            .order_by(StudentAttendanceModel.date.asc(), StudentModel.first_name.asc())
            .all()
        )

        if teacher_name == "-" and att_records:
            for att_rec, _ in att_records:
                if att_rec.teacher_name:
                    teacher_name = att_rec.teacher_name
                    break

        absent_by_key: Dict[Tuple[str, str], List[str]] = {}
        recorded_keys: Set[Tuple[str, str]] = set()
        for att_rec, st in att_records:
            d_iso = att_rec.date.isoformat() if att_rec.date else ""
            jp_key = str(att_rec.jp or "")
            recorded_keys.add((d_iso, jp_key))
            st_code = (att_rec.status or "HADIR").upper()
            if st_code != "HADIR":
                short_code = "S" if st_code == "SAKIT" else ("I" if st_code == "IZIN" else "A")
                st_name = f"{st.first_name} {st.last_name or ''}".strip()
                absent_by_key.setdefault((d_iso, jp_key), []).append(f"{st_name} ({short_code})")

        agenda_rows: List[Dict[str, str]] = []
        seen_keys: Set[Tuple[str, str]] = set()
        months_id = [
            "", "Januari", "Februari", "Maret", "April", "Mei", "Juni",
            "Juli", "Agustus", "September", "Oktober", "November", "Desember",
        ]

        def _fmt_date_block(d_obj: date_type, jp_val: Optional[str]) -> str:
            day_lbl = DAY_NAMES_ID[d_obj.weekday()]
            d_txt = f"{day_lbl}, {d_obj.day} {months_id[d_obj.month]} {d_obj.year}"
            if jp_val:
                return f"{d_txt}\n({jp_val})"
            return d_txt

        for sess in sessions:
            d_iso = sess.date.isoformat() if sess.date else ""
            jp_key = str(sess.jp or "")
            seen_keys.add((d_iso, jp_key))
            abs_list = absent_by_key.get((d_iso, jp_key), [])
            ket_txt = ", ".join(abs_list) if abs_list else ("Nihil" if (d_iso, jp_key) in recorded_keys else "Nihil")
            agenda_rows.append({
                "date_obj": sess.date,
                "jp": jp_key,
                "hari_tgl": _fmt_date_block(sess.date, sess.jp),
                "uraian": self._strip_agenda_html(sess.teaching_agenda),
                "ket": ket_txt,
            })

        for (d_iso, jp_key) in sorted(recorded_keys):
            if (d_iso, jp_key) in seen_keys or not d_iso:
                continue
            d_obj = datetime.strptime(d_iso, "%Y-%m-%d").date()
            abs_list = absent_by_key.get((d_iso, jp_key), [])
            agenda_rows.append({
                "date_obj": d_obj,
                "jp": jp_key,
                "hari_tgl": _fmt_date_block(d_obj, jp_key),
                "uraian": "-",
                "ket": ", ".join(abs_list) if abs_list else "Nihil",
            })

        agenda_rows.sort(key=lambda x: (x["date_obj"], x["jp"]))

        doc = Document()
        sec = doc.sections[0]
        sec.page_width = Inches(8.27)
        sec.page_height = Inches(11.69)
        sec.top_margin = Inches(0.6)
        sec.bottom_margin = Inches(0.6)
        sec.left_margin = Inches(0.65)
        sec.right_margin = Inches(0.65)

        # ── HALAMAN 1: COVER BUKU AGENDA MENGAJAR (FM / 03 / 02 / 03) ──
        code_tbl = doc.add_table(rows=1, cols=2)
        code_tbl.alignment = WD_TABLE_ALIGNMENT.RIGHT
        tblPr = code_tbl._tbl.tblPr
        borders = OxmlElement("w:tblBorders")
        for b_name in ("top", "left", "bottom", "right", "insideH", "insideV"):
            b = OxmlElement(f"w:{b_name}")
            b.set(qn("w:val"), "none")
            borders.append(b)
        tblPr.append(borders)
        code_cell = code_tbl.rows[0].cells[1]
        tcBorders = OxmlElement("w:tcBorders")
        for b_name in ("top", "left", "bottom", "right"):
            b = OxmlElement(f"w:{b_name}")
            b.set(qn("w:val"), "single")
            b.set(qn("w:sz"), "8")
            b.set(qn("w:color"), "000000")
            tcBorders.append(b)
        code_cell._tc.get_or_add_tcPr().append(tcBorders)
        p_code = code_cell.paragraphs[0]
        p_code.alignment = WD_ALIGN_PARAGRAPH.CENTER
        r_code = p_code.add_run("FM / 03 / 02 / 03")
        r_code.bold = True
        r_code.font.size = Pt(9.5)

        doc.add_paragraph().paragraph_format.space_after = Pt(18)
        cover_tbl = doc.add_table(rows=1, cols=1)
        cover_tbl.style = "Table Grid"
        cover_tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
        c_box = cover_tbl.rows[0].cells[0]
        c_box.width = Inches(6.9)
        p_cov = c_box.paragraphs[0]
        p_cov.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p_cov.paragraph_format.space_before = Pt(36)
        p_cov.paragraph_format.space_after = Pt(36)

        r_c1 = p_cov.add_run(
            f"BUKU AGENDA MENGAJAR\n"
            f"SMK XAVERIUS PALEMBANG\n"
            f"TAHUN DIKLAT {periode}\n\n\n\n"
        )
        r_c1.bold = True
        r_c1.font.size = Pt(14)

        r_c2 = p_cov.add_run("PROGRAM KEAHLIAN\n\n")
        r_c2.bold = True
        r_c2.font.size = Pt(11.5)

        r_c3 = p_cov.add_run("\n".join(major_names) + "\n\n\n\n\n")
        r_c3.bold = True
        r_c3.font.size = Pt(10.5)

        r_c4 = p_cov.add_run(f"NAMA GURU :\n\n{teacher_name}\n\n\n\n\n\n")
        r_c4.bold = True
        r_c4.font.size = Pt(11)

        r_c5 = p_cov.add_run(
            "SMK XAVERIUS PALEMBANG\n"
            "Jl. Betawi Raya No. 1707 Telp. (0711) 824264 Kel. Lebong Gajah\n"
            "Kec. Sematang Borang\n"
            "P A L E M B A N G"
        )
        r_c5.bold = True
        r_c5.font.size = Pt(10)

        # ── HALAMAN 2+: TABEL AGENDA MENGAJAR ──
        doc.add_page_break()
        hdr_tbl = doc.add_table(rows=1, cols=2)
        hdr_tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
        tblPr2 = hdr_tbl._tbl.tblPr
        borders2 = OxmlElement("w:tblBorders")
        for b_name in ("top", "left", "bottom", "right", "insideH", "insideV"):
            b = OxmlElement(f"w:{b_name}")
            b.set(qn("w:val"), "none")
            borders2.append(b)
        tblPr2.append(borders2)
        p_subj = hdr_tbl.rows[0].cells[0].paragraphs[0]
        p_subj.alignment = WD_ALIGN_PARAGRAPH.CENTER
        r_subj = p_subj.add_run(subject_name or "-")
        r_subj.bold = True
        r_subj.font.size = Pt(12)

        p_cls = hdr_tbl.rows[0].cells[1].paragraphs[0]
        p_cls.alignment = WD_ALIGN_PARAGRAPH.RIGHT
        r_cls = p_cls.add_run(f"Kelas : {class_name}")
        r_cls.bold = True
        r_cls.font.size = Pt(11)

        ag_tbl = doc.add_table(rows=2, cols=4)
        ag_tbl.style = "Table Grid"
        ag_tbl.alignment = WD_TABLE_ALIGNMENT.CENTER

        headers = ["No", "Hari /\nTanggal", "Uraian / Pokok Bahasan", "Keterangan"]
        widths = [Inches(0.45), Inches(1.55), Inches(3.45), Inches(1.45)]
        for ci, h_txt in enumerate(headers):
            c0 = ag_tbl.rows[0].cells[ci]
            c0.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
            p0 = c0.paragraphs[0]
            p0.alignment = WD_ALIGN_PARAGRAPH.CENTER
            r0 = p0.add_run(h_txt)
            r0.bold = True
            r0.font.size = Pt(9.5)

            c1 = ag_tbl.rows[1].cells[ci]
            c1.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
            p1 = c1.paragraphs[0]
            p1.alignment = WD_ALIGN_PARAGRAPH.CENTER
            r1 = p1.add_run(str(ci + 1))
            r1.bold = True
            r1.font.size = Pt(8.5)

        if not agenda_rows:
            rc = ag_tbl.add_row().cells
            rc[0].paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.CENTER
            rc[0].paragraphs[0].add_run("1").font.size = Pt(9)
            rc[2].paragraphs[0].add_run("Belum ada catatan agenda pertemuan.").font.size = Pt(9)
        else:
            for idx, item in enumerate(agenda_rows, start=1):
                rc = ag_tbl.add_row().cells
                vals = [f"{idx}.", item["hari_tgl"], item["uraian"], item["ket"]]
                for ci, val in enumerate(vals):
                    p = rc[ci].paragraphs[0]
                    p.alignment = WD_ALIGN_PARAGRAPH.CENTER if ci == 0 else WD_ALIGN_PARAGRAPH.LEFT
                    run = p.add_run(val)
                    run.font.size = Pt(9)

        for row_obj in ag_tbl.rows:
            for ci, w in enumerate(widths):
                row_obj.cells[ci].width = w

        buf = io.BytesIO()
        doc.save(buf)
        safe_subj = re.sub(r"[^A-Za-z0-9_-]+", "_", subject_name or "Mapel")
        safe_cls = re.sub(r"[^A-Za-z0-9_-]+", "_", class_name or "Kelas")
        filename = f"Buku_Agenda_Mengajar_{safe_subj}_{safe_cls}.docx"
        return buf.getvalue(), filename
