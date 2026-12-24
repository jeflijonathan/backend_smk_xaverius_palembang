from typing import List, Optional, Dict, Any
import json
from sqlalchemy.orm import Session
from domains.schedule.schedule_repository import (
    CategoryScheduleTimeRepository,
    ScheduleTimeRepository,
    ScheduleRepository,
    SchoolRosterRepository,
    SchoolMatrixScheduleRepository,
    TeacherScheduleRequestRepository,
    ScheduleClassExtraRepository,
)
from domains.schedule.dto.schedule_dto import (
    CategoryScheduleTimeCreate,
    CategoryScheduleTimeUpdate,
    ScheduleTimeCreate,
    ScheduleTimeUpdate,
    ScheduleCreate,
    ScheduleUpdate,
    TeacherScheduleRequestCreate,
    TeacherScheduleRequestUpdate,
    ScheduleClassExtraCreate,
    ScheduleClassExtraBatchSave,
)


class ScheduleService:
    def __init__(self):
        self.category_time_repo = CategoryScheduleTimeRepository()
        self.schedule_time_repo = ScheduleTimeRepository()
        self.schedule_repo = ScheduleRepository()
        self.school_roster_repo = SchoolRosterRepository()
        self.school_matrix_repo = SchoolMatrixScheduleRepository()
        self.request_repo = TeacherScheduleRequestRepository()
        self.class_extra_repo = ScheduleClassExtraRepository()

    # CategoryScheduleTime methods
    def get_all_category_times(self, db: Session) -> List:
        return self.category_time_repo.find_all(db)

    def get_category_time_by_id(self, db: Session, id_category: str) -> Optional[object]:
        return self.category_time_repo.find_by_id(db, id_category)

    def create_category_time(self, db: Session, data: CategoryScheduleTimeCreate):
        return self.category_time_repo.create(db, data.dict())

    def update_category_time(self, db: Session, id_category: str, data: CategoryScheduleTimeUpdate):
        return self.category_time_repo.update(
            db, {"id_category_schendule_time": id_category}, data.dict(exclude_unset=True)
        )

    def delete_category_time(self, db: Session, id_category: str):
        return self.category_time_repo.delete(db, {"id_category_schendule_time": id_category})

    # ScheduleTime methods
    def get_all_schedule_times(self, db: Session) -> List:
        return self.schedule_time_repo.find_all(db)

    def get_schedule_time_by_id(self, db: Session, id_time: str) -> Optional[object]:
        return self.schedule_time_repo.find_by_id(db, id_time)

    def create_schedule_time(self, db: Session, data: ScheduleTimeCreate):
        return self.schedule_time_repo.create(db, data.dict())

    def update_schedule_time(self, db: Session, id_time: str, data: ScheduleTimeUpdate):
        return self.schedule_time_repo.update(
            db, {"id_schendule_time": id_time}, data.dict(exclude_unset=True)
        )

    def delete_schedule_time(self, db: Session, id_time: str):
        return self.schedule_time_repo.delete(db, {"id_schendule_time": id_time})

    # Schedule methods
    def get_all_schedules(self, db: Session) -> List:
        return self.schedule_repo.find_all(db)

    def get_schedule_by_id(self, db: Session, id_schendule: str) -> Optional[object]:
        return self.schedule_repo.find_by_id(db, id_schendule)

    def create_schedule(self, db: Session, data: ScheduleCreate):
        return self.schedule_repo.create(db, data.dict())

    def update_schedule(self, db: Session, id_schendule: str, data: ScheduleUpdate):
        return self.schedule_repo.update(
            db, {"id_schendule": id_schendule}, data.dict(exclude_unset=True)
        )

    def delete_schedule(self, db: Session, id_schendule: str):
        return self.schedule_repo.delete(db, {"id_schendule": id_schendule})

    # School Roster methods per id_school_information
    def get_roster_by_school_info(self, db: Session, id_school_information: str) -> Optional[Dict[str, Any]]:
        record = self.school_roster_repo.find_by_school_information(db, id_school_information)
        if not record:
            return None
        return {
            "id_school_roster": record.id_school_roster,
            "id_school_information": record.id_school_information,
            "schedules": json.loads(record.schedules) if record.schedules else {},
            "is_synced": bool(record.is_synced),
            "created_at": str(record.created_at) if record.created_at else None,
            "updated_at": str(record.updated_at) if record.updated_at else None,
        }

    def save_roster_by_school_info(
        self, db: Session, id_school_information: str, schedules: Dict[str, Any], is_synced: bool = True
    ) -> Dict[str, Any]:
        record = self.school_roster_repo.find_by_school_information(db, id_school_information)
        schedules_str = json.dumps(schedules)
        if record:
            self.school_roster_repo.update(
                db,
                {"id_school_information": id_school_information},
                {"schedules": schedules_str, "is_synced": is_synced},
            )
        else:
            self.school_roster_repo.create(
                db,
                {
                    "id_school_information": id_school_information,
                    "schedules": schedules_str,
                    "is_synced": is_synced,
                },
            )
        return self.get_roster_by_school_info(db, id_school_information)

    def get_matrix_by_school_info(self, db: Session, id_school_information: str) -> Optional[Dict[str, Any]]:
        record = self.school_matrix_repo.find_by_school_information(db, id_school_information)
        if not record:
            return None
        
        matrix_parsed = json.loads(record.matrix_data) if isinstance(record.matrix_data, str) else record.matrix_data
        teachers_parsed = json.loads(record.teachers_data) if record.teachers_data and isinstance(record.teachers_data, str) else (record.teachers_data or [])
        guru_piket_parsed = json.loads(record.guru_piket_data) if record.guru_piket_data and isinstance(record.guru_piket_data, str) else (record.guru_piket_data or [])
        classes_parsed = json.loads(record.classes_data) if record.classes_data and isinstance(record.classes_data, str) else (record.classes_data or [])
        approval_parsed = json.loads(record.approval_data) if getattr(record, "approval_data", None) and isinstance(record.approval_data, str) else (getattr(record, "approval_data", None) or None)

        # Sinkronkan nama guru dari tabel EmployeeModel berdasarkan teacherId / NIY
        try:
            from domains.employee.employee_model import EmployeeModel
            employees = (
                db.query(EmployeeModel)
                .filter(EmployeeModel.deleted_at.is_(None))
                .all()
            )
            emp_by_id = {str(e.id): e for e in employees if e.id}
            emp_by_niy = {str(e.niy).strip(): e for e in employees if getattr(e, "niy", None)}

            def _live_emp_name(emp_obj: EmployeeModel) -> str:
                return (
                    getattr(emp_obj, "formatted_name", None)
                    or f"{getattr(emp_obj, 'first_name', '') or ''} {getattr(emp_obj, 'last_name', '') or ''}".strip()
                ).strip()

            teacher_by_code = {}
            if isinstance(teachers_parsed, list):
                for t in teachers_parsed:
                    if not isinstance(t, dict):
                        continue
                    tid = str(t.get("teacherId") or "").strip()
                    niy = str(t.get("niy") or "").strip()
                    emp_obj = emp_by_id.get(tid) or (emp_by_niy.get(niy) if niy else None)
                    if emp_obj:
                        live_name = _live_emp_name(emp_obj)
                        if live_name:
                            t["name"] = live_name
                        t["teacherId"] = str(emp_obj.id)
                        if getattr(emp_obj, "niy", None):
                            t["niy"] = emp_obj.niy
                    if t.get("code") is not None:
                        teacher_by_code[t.get("code")] = t

            def _sync_piket_list(piket_list: Any) -> None:
                if not isinstance(piket_list, list):
                    return
                for p in piket_list:
                    if not isinstance(p, dict):
                        continue
                    tid = str(p.get("teacherId") or "").strip()
                    emp_obj = emp_by_id.get(tid) if tid else None
                    if not emp_obj and p.get("teacherCode") in teacher_by_code:
                        t_match = teacher_by_code[p.get("teacherCode")]
                        t_tid = str(t_match.get("teacherId") or "").strip()
                        if t_tid:
                            emp_obj = emp_by_id.get(t_tid)
                    if emp_obj:
                        live_name = _live_emp_name(emp_obj)
                        if live_name:
                            p["name"] = live_name
                        p["teacherId"] = str(emp_obj.id)
                    elif p.get("teacherCode") in teacher_by_code and teacher_by_code[p.get("teacherCode")].get("name"):
                        p["name"] = teacher_by_code[p.get("teacherCode")]["name"]

            _sync_piket_list(guru_piket_parsed)
            if isinstance(approval_parsed, dict) and isinstance(approval_parsed.get("semesterGuruPiket"), dict):
                for sem_list in approval_parsed["semesterGuruPiket"].values():
                    _sync_piket_list(sem_list)
        except Exception as err:
            print(f"[Warning Sync Employee Names in Schedule]: {err}")

        # Merge data dari tabel khusus schedule_class_extras ke dalam matrix_parsed
        try:
            extras_from_table = self.get_class_extras_by_school_info(db, id_school_information)
            if extras_from_table and isinstance(matrix_parsed, list):
                extras_by_row = {}
                for ex in extras_from_table:
                    rid = ex.get("row_id")
                    cname = ex.get("class_name")
                    ename = ex.get("extra_name")
                    if rid and cname and ename:
                        if rid not in extras_by_row:
                            extras_by_row[rid] = {}
                        extras_by_row[rid][cname] = ename

                for row in matrix_parsed:
                    rid = str(row.get("id"))
                    if rid in extras_by_row:
                        if not row.get("classExtraActivities"):
                            row["classExtraActivities"] = {}
                        row["classExtraActivities"].update(extras_by_row[rid])
        except Exception as err:
            print(f"[Warning Load Schedule Class Extras]: {err}")

        return {
            "id_matrix_schedule": record.id_matrix_schedule,
            "id_school_information": record.id_school_information,
            "matrix_data": matrix_parsed,
            "teachers_data": teachers_parsed,
            "guru_piket_data": guru_piket_parsed,
            "classes_data": classes_parsed,
            "approval_data": approval_parsed,
            "is_synced": record.is_synced,
            "status": record.status,
            "updated_at": str(record.updated_at) if hasattr(record, "updated_at") and record.updated_at else None,
        }

    def _resolve_rows_for_semester(self, matrix: Optional[Dict[str, Any]], semester_label: Optional[str]) -> list:
        if not matrix:
            return []
        sem_lower = (semester_label or "").lower()
        approval = matrix.get("approval_data") or {}
        if isinstance(approval, str):
            try:
                approval = json.loads(approval)
            except Exception:
                approval = {}
        sem_schedules = (approval.get("semesterSchedules") if isinstance(approval, dict) else None) or {}
        if "genap" in sem_lower:
            genap_rows = sem_schedules.get("Genap")
            if isinstance(genap_rows, list) and len(genap_rows) > 0:
                return genap_rows
        return matrix.get("matrix_data") or []

    def export_matrix_pdf(self, db: Session, id_school_information: str, semester_label: Optional[str] = None) -> tuple:
        from domains.schoolInformation.school_information_model import SchoolInformationModel
        from domains.employee.employee_model import EmployeeModel
        from domains.users.user_model import UserModel
        from domains.auth.role_model import RoleModel
        from domains.classes.class_model import ClassModel, ClassDetailModel
        from sqlalchemy import or_
        from domains.schedule.schedule_pdf_exporter import generate_schedule_pdf_bytes

        school_info = (
            db.query(SchoolInformationModel)
            .filter(SchoolInformationModel.id_school_information == id_school_information)
            .first()
        )
        school_name = (school_info.name_school if school_info else None) or "SMK XAVERIUS PALEMBANG"
        periode = (school_info.periode if school_info else None) or "2026/2027"
        sem_lbl = (semester_label or getattr(school_info, "semester", None) or "GANJIL").strip().upper()

        matrix = self.get_matrix_by_school_info(db, id_school_information)
        rows = self._resolve_rows_for_semester(matrix, sem_lbl)
        if not rows:
            raise ValueError("Jadwal pelajaran untuk periode yang dipilih belum diinput atau disimpan.")

        classes = (matrix.get("classes_data") if matrix else None) or []
        if not classes:
            cls_objs = (
                db.query(ClassModel)
                .filter(
                    ClassModel.deleted_at.is_(None),
                    ClassModel.details.any(ClassDetailModel.id_school_information == id_school_information),
                )
                .all()
            )
            classes = [{"id": c.id_class, "name": c.name, "grade": c.kelas} for c in cls_objs]

        teachers = (matrix.get("teachers_data") if matrix else None) or []

        # Cari nama Kepala Sekolah aktif (tanpa cap/tanda tangan)
        headmaster_name = ""
        try:
            hm = (
                db.query(EmployeeModel)
                .join(UserModel, EmployeeModel.user_id == UserModel.id)
                .join(UserModel.roles)
                .filter(RoleModel.name.ilike("kepala_sekolah"), EmployeeModel.deleted_at.is_(None))
                .first()
            )
            if hm:
                headmaster_name = hm.formatted_name or f"{hm.first_name} {hm.last_name or ''}".strip()
        except Exception:
            headmaster_name = ""

        pdf_bytes = generate_schedule_pdf_bytes(
            school_name=school_name,
            periode=periode,
            semester_label=sem_lbl,
            rows=rows,
            classes=classes,
            teachers=teachers,
            headmaster_name=headmaster_name,
        )
        safe_periode = periode.replace("/", "-").replace(" ", "_")
        filename = f"Jadwal_Pelajaran_{safe_periode}.pdf"
        return pdf_bytes, filename

    def export_teacher_schedule_pdf(
        self,
        db: Session,
        id_school_information: str,
        teacher_code: int,
        semester_label: Optional[str] = None,
    ) -> tuple:
        from domains.schoolInformation.school_information_model import SchoolInformationModel
        from domains.employee.employee_model import EmployeeModel
        from domains.users.user_model import UserModel
        from domains.auth.role_model import RoleModel
        from domains.schedule.schedule_pdf_exporter import generate_teacher_schedule_pdf_bytes

        school_info = (
            db.query(SchoolInformationModel)
            .filter(SchoolInformationModel.id_school_information == id_school_information)
            .first()
        )
        school_name = (school_info.name_school if school_info else None) or "SMK XAVERIUS PALEMBANG"
        school_address = (
            getattr(school_info, "address", None)
            or "Jalan Betawi Raya No 1707 Sematang Borang Palembang"
        )
        periode = (school_info.periode if school_info else None) or "2026/2027"
        sem_lbl = semester_label or getattr(school_info, "semester", None) or "1 (Ganjil)"

        matrix = self.get_matrix_by_school_info(db, id_school_information)
        rows = self._resolve_rows_for_semester(matrix, sem_lbl)
        teachers = (matrix.get("teachers_data") if matrix else None) or []
        if not rows:
            raise ValueError("Jadwal pelajaran untuk periode yang dipilih belum diinput atau disimpan.")

        teacher_obj = next(
            (t for t in teachers if t.get("code") is not None and int(t.get("code")) == int(teacher_code)),
            None,
        )
        teacher_name = (teacher_obj.get("name") if teacher_obj else None) or f"Guru #{teacher_code}"

        headmaster_name = ""
        try:
            hm = (
                db.query(EmployeeModel)
                .join(UserModel, EmployeeModel.user_id == UserModel.id)
                .join(UserModel.roles)
                .filter(RoleModel.name.ilike("kepala_sekolah"), EmployeeModel.deleted_at.is_(None))
                .first()
            )
            if hm:
                headmaster_name = hm.formatted_name or f"{hm.first_name} {hm.last_name or ''}".strip()
        except Exception:
            headmaster_name = ""

        pdf_bytes = generate_teacher_schedule_pdf_bytes(
            school_name=school_name,
            school_address=school_address,
            periode=periode,
            semester_label=sem_lbl,
            teacher_name=teacher_name,
            teacher_code=teacher_code,
            rows=rows,
            headmaster_name=headmaster_name,
        )
        safe_name = teacher_name.replace(" ", "_").replace("/", "-")
        safe_periode = periode.replace("/", "-").replace(" ", "_")
        filename = f"Jadwal_Mengajar_{safe_name}_{safe_periode}.pdf"
        return pdf_bytes, filename

    def export_homeroom_schedule_pdf(
        self,
        db: Session,
        id_school_information: str,
        class_name: str,
        semester_label: Optional[str] = None,
    ) -> tuple:
        from domains.schoolInformation.school_information_model import SchoolInformationModel
        from domains.employee.employee_model import EmployeeModel
        from domains.users.user_model import UserModel
        from domains.auth.role_model import RoleModel
        from domains.classes.class_model import ClassModel, ClassDetailModel
        from domains.schedule.schedule_pdf_exporter import generate_homeroom_schedule_pdf_bytes
        from sqlalchemy import or_

        school_info = (
            db.query(SchoolInformationModel)
            .filter(SchoolInformationModel.id_school_information == id_school_information)
            .first()
        )
        school_name = (school_info.name_school if school_info else None) or "SMK XAVERIUS PALEMBANG"
        school_address = (
            getattr(school_info, "address", None)
            or "Jalan Betawi Raya No 1707 Sematang Borang Palembang"
        )
        periode = (school_info.periode if school_info else None) or "2026/2027"
        sem_lbl = semester_label or getattr(school_info, "semester", None) or "1 (Ganjil)"

        matrix = self.get_matrix_by_school_info(db, id_school_information)
        rows = self._resolve_rows_for_semester(matrix, sem_lbl)
        teachers = (matrix.get("teachers_data") if matrix else None) or []
        if not rows:
            raise ValueError("Jadwal pelajaran untuk periode yang dipilih belum diinput atau disimpan.")

        # Cari nama Wali Kelas untuk kelas & periode ini
        homeroom_teacher_name = "-"
        try:
            cls_obj = (
                db.query(ClassModel)
                .filter(
                    ClassModel.deleted_at.is_(None),
                    ClassModel.name == class_name,
                    or_(
                        ClassModel.id_school_information == id_school_information,
                        ClassModel.details.any(ClassDetailModel.id_school_information == id_school_information),
                    ),
                )
                .first()
            )
            if not cls_obj:
                cls_obj = (
                    db.query(ClassModel)
                    .filter(ClassModel.deleted_at.is_(None), ClassModel.name == class_name)
                    .first()
                )
            if cls_obj:
                guardian = None
                for det in (cls_obj.details or []):
                    if det.id_school_information == id_school_information and det.class_guardian:
                        guardian = det.class_guardian
                        break
                if not guardian:
                    guardian = cls_obj.class_guardian
                if guardian:
                    homeroom_teacher_name = (
                        getattr(guardian, "formatted_name", None)
                        or f"{guardian.first_name} {guardian.last_name or ''}".strip()
                    )
        except Exception:
            homeroom_teacher_name = "-"

        headmaster_name = ""
        try:
            hm = (
                db.query(EmployeeModel)
                .join(UserModel, EmployeeModel.user_id == UserModel.id)
                .join(UserModel.roles)
                .filter(RoleModel.name.ilike("kepala_sekolah"), EmployeeModel.deleted_at.is_(None))
                .first()
            )
            if hm:
                headmaster_name = hm.formatted_name or f"{hm.first_name} {hm.last_name or ''}".strip()
        except Exception:
            headmaster_name = ""

        pdf_bytes = generate_homeroom_schedule_pdf_bytes(
            school_name=school_name,
            school_address=school_address,
            periode=periode,
            semester_label=sem_lbl,
            class_name=class_name,
            homeroom_teacher_name=homeroom_teacher_name,
            rows=rows,
            teachers=teachers,
            headmaster_name=headmaster_name,
        )
        safe_cls = class_name.replace(" ", "_").replace("/", "-")
        safe_periode = periode.replace("/", "-").replace(" ", "_")
        filename = f"Jadwal_Wali_Kelas_{safe_cls}_{safe_periode}.pdf"
        return pdf_bytes, filename

    def save_matrix_by_school_info(
        self,
        db: Session,
        id_school_information: str,
        matrix_data: Any,
        teachers_data: Any = None,
        guru_piket_data: Any = None,
        classes_data: Any = None,
        approval_data: Any = None,
        is_synced: bool = True,
    ) -> Dict[str, Any]:
        matrix_str = json.dumps(matrix_data) if not isinstance(matrix_data, str) else matrix_data
        teachers_str = json.dumps(teachers_data) if teachers_data is not None and not isinstance(teachers_data, str) else teachers_data
        guru_piket_str = json.dumps(guru_piket_data) if guru_piket_data is not None and not isinstance(guru_piket_data, str) else guru_piket_data
        classes_str = json.dumps(classes_data) if classes_data is not None and not isinstance(classes_data, str) else classes_data
        approval_str = json.dumps(approval_data) if approval_data is not None and not isinstance(approval_data, str) else approval_data

        record = self.school_matrix_repo.find_by_school_information(db, id_school_information)
        if record:
            self.school_matrix_repo.update(
                db,
                {"id_school_information": id_school_information},
                {
                    "matrix_data": matrix_str,
                    "teachers_data": teachers_str,
                    "guru_piket_data": guru_piket_str,
                    "classes_data": classes_str,
                    "approval_data": approval_str,
                    "is_synced": is_synced,
                },
            )
        else:
            self.school_matrix_repo.create(
                db,
                {
                    "id_school_information": id_school_information,
                    "matrix_data": matrix_str,
                    "teachers_data": teachers_str,
                    "guru_piket_data": guru_piket_str,
                    "classes_data": classes_str,
                    "approval_data": approval_str,
                    "is_synced": is_synced,
                    "status": True,
                },
            )

        # Sinkronkan ke tabel relasional schedules & schedule_times
        try:
            self.sync_relational_schedules(
                db,
                id_school_information=id_school_information,
                matrix_data=matrix_data,
                teachers_data=teachers_data,
                classes_data=classes_data,
            )
        except Exception as e:
            print(f"[Warning Sync Relational Schedules]: {e}")

        # Sinkronkan ke tabel khusus schedule_class_extras (data ekstra per kelas)
        try:
            self.sync_schedule_class_extras(
                db,
                id_school_information=id_school_information,
                matrix_data=matrix_data,
            )
        except Exception as e:
            print(f"[Warning Sync Schedule Class Extras]: {e}")

        return self.get_matrix_by_school_info(db, id_school_information)

    def sync_relational_schedules(
        self,
        db: Session,
        id_school_information: str,
        matrix_data: Any,
        teachers_data: Any = None,
        classes_data: Any = None,
    ) -> Dict[str, Any]:
        from domains.schedule.schedule_model import CategoryScheduleTimeModel, ScheduleTimeModel, ScheduleModel
        from domains.classes.class_model import ClassModel
        from domains.employee.employee_model import EmployeeModel
        from domains.categorySubject.category_subject_model import CategorySubjectModel
        from domains.teacherSubject.teacher_subject_model import TeacherSubjectModel

        if isinstance(matrix_data, str):
            matrix_data = json.loads(matrix_data)
        if isinstance(teachers_data, str):
            teachers_data = json.loads(teachers_data)
        if isinstance(classes_data, str):
            classes_data = json.loads(classes_data)

        if not isinstance(matrix_data, list):
            return {"synced_count": 0}

        # 1. Pastikan Kategori Waktu ada di tabel category_schedule_times
        categories = {c.name: c.id_category_schendule_time for c in db.query(CategoryScheduleTimeModel).all()}
        if "KBM" not in categories:
            kbm_cat = CategoryScheduleTimeModel(name="KBM", status=True)
            db.add(kbm_cat)
            db.flush()
            categories["KBM"] = kbm_cat.id_category_schendule_time
        if "Khusus" not in categories:
            khusus_cat = CategoryScheduleTimeModel(name="Khusus", status=True)
            db.add(khusus_cat)
            db.flush()
            categories["Khusus"] = khusus_cat.id_category_schendule_time

        # 2. Map Kelas (nama kelas -> id_class)
        class_map = {}
        db_classes = db.query(ClassModel).all()
        for c in db_classes:
            if c.name:
                class_map[c.name.strip().upper()] = c.id_class
            class_map[c.id_class] = c.id_class

        # 3. Map Guru Pengajar & Kategori Mapel
        teacher_map = {}
        default_emp = db.query(EmployeeModel).first()
        default_cs = db.query(CategorySubjectModel).first()

        ts_list = db.query(TeacherSubjectModel).all()
        ts_by_teacher_id = {}
        for ts in ts_list:
            if ts.id_teacher:
                ts_by_teacher_id[ts.id_teacher] = ts

        if teachers_data and isinstance(teachers_data, list):
            for t in teachers_data:
                code = t.get("code")
                teacher_id = t.get("teacherId") or (default_emp.id if default_emp else None)
                cat_id = None
                if teacher_id and teacher_id in ts_by_teacher_id:
                    cat_id = ts_by_teacher_id[teacher_id].id_category_subject
                if not cat_id and default_cs:
                    cat_id = default_cs.id_category_subject

                teacher_map[code] = {
                    "id_duty_teacher": teacher_id,
                    "id_category_subject": cat_id,
                }

        # 4. Kumpulkan ID kelas yang terlibat dan bersihkan jadwal lama
        involved_class_ids = set()
        for row in matrix_data:
            class_cells = row.get("classCells", {})
            for cname in class_cells.keys():
                cid = class_map.get(cname.strip().upper())
                if cid:
                    involved_class_ids.add(cid)

        if involved_class_ids:
            db.query(ScheduleModel).filter(
                ScheduleModel.id_class.in_(list(involved_class_ids))
            ).delete(synchronize_session=False)

        synced_count = 0
        # 5. Insert jadwal terisi ke relasi schedule_times dan schedules
        for row in matrix_data:
            hari = row.get("day", "Senin")
            time_range = row.get("timeRange", "07:00 - 07:45")
            parts = time_range.split("-")
            jam_awal = parts[0].strip() if len(parts) > 0 else "07:00"
            jam_akhir = parts[1].strip() if len(parts) > 1 else "07:45"

            st_obj = db.query(ScheduleTimeModel).filter(
                ScheduleTimeModel.hari == hari,
                ScheduleTimeModel.jam_awal == jam_awal,
                ScheduleTimeModel.jam_akhir == jam_akhir,
            ).first()

            if not st_obj:
                is_special = row.get("specialActivity") is not None
                cat_id = categories.get("Khusus") if is_special else categories.get("KBM")
                st_obj = ScheduleTimeModel(
                    hari=hari,
                    jam_awal=jam_awal,
                    jam_akhir=jam_akhir,
                    id_category_schendule_time=cat_id,
                )
                db.add(st_obj)
                db.flush()

            class_cells = row.get("classCells", {})
            for cname, cell in class_cells.items():
                tcode = cell.get("teacherCode")
                if tcode is not None:
                    cid = class_map.get(cname.strip().upper())
                    tinfo = teacher_map.get(tcode)
                    if cid and tinfo and tinfo.get("id_duty_teacher") and tinfo.get("id_category_subject"):
                        sched = ScheduleModel(
                            id_class=cid,
                            id_duty_teacher=tinfo["id_duty_teacher"],
                            id_category_subject=tinfo["id_category_subject"],
                            id_schendule_time=st_obj.id_schendule_time,
                            status=True,
                        )
                        db.add(sched)
                        synced_count += 1

        db.commit()
        return {"synced_count": synced_count, "classes_count": len(involved_class_ids)}

    def get_relational_schedules(self, db: Session, id_school_information: str) -> Dict[str, Any]:
        from domains.schedule.schedule_model import ScheduleModel
        from sqlalchemy.orm import joinedload

        matrix_res = self.get_matrix_by_school_info(db, id_school_information)
        schedules = (
            db.query(ScheduleModel)
            .options(
                joinedload(ScheduleModel.class_),
                joinedload(ScheduleModel.duty_teacher),
                joinedload(ScheduleModel.category_subject),
                joinedload(ScheduleModel.schedule_time),
            )
            .filter(ScheduleModel.deleted_at.is_(None))
            .all()
        )

        schedules_data = []
        for s in schedules:
            schedules_data.append({
                "id_schedule": s.id_schendule,
                "id_class": s.id_class,
                "class_name": s.class_.name if s.class_ else None,
                "id_duty_teacher": s.id_duty_teacher,
                "teacher_name": f"{s.duty_teacher.first_name or ''} {s.duty_teacher.last_name or ''}".strip() if s.duty_teacher else None,
                "id_category_subject": s.id_category_subject,
                "category_name": s.category_subject.name if s.category_subject else None,
                "id_schedule_time": s.id_schendule_time,
                "hari": s.schedule_time.hari if s.schedule_time else None,
                "jam_awal": s.schedule_time.jam_awal if s.schedule_time else None,
                "jam_akhir": s.schedule_time.jam_akhir if s.schedule_time else None,
                "status": s.status,
            })

        return {
            "matrix": matrix_res,
            "schedules": schedules_data,
            "total_schedules": len(schedules_data),
        }

    # Teacher Schedule Request methods
    def get_all_schedule_requests(self, db: Session, id_school_information: Optional[str] = None) -> List[Dict[str, Any]]:
        self.seed_initial_requests_if_empty(db)
        if id_school_information:
            records = self.request_repo.find_by_school_information(db, id_school_information)
        else:
            records = self.request_repo.find_all(db)

        results = []
        for r in records:
            slots_parsed = json.loads(r.preferred_slots) if isinstance(r.preferred_slots, str) else r.preferred_slots
            results.append({
                "id_schedule_request": r.id_schedule_request,
                "id": r.id_schedule_request,
                "id_school_information": r.id_school_information,
                "teacher_code": r.teacher_code,
                "teacher_name": r.teacher_name,
                "subject_name": r.subject_name,
                "preferred_slots": slots_parsed,
                "status": r.status,
                "status_text": r.status_text,
                "conflict_reason": r.conflict_reason,
                "notes": r.notes,
                "created_at": str(r.created_at) if hasattr(r, "created_at") and r.created_at else None,
                "updated_at": str(r.updated_at) if hasattr(r, "updated_at") and r.updated_at else None,
            })
        return results

    def create_schedule_request(self, db: Session, data: TeacherScheduleRequestCreate) -> Dict[str, Any]:
        slots_str = json.dumps(data.preferred_slots) if not isinstance(data.preferred_slots, str) else data.preferred_slots
        create_data = data.dict(exclude={"preferred_slots"})
        create_data["preferred_slots"] = slots_str
        record = self.request_repo.create(db, create_data)
        slots_parsed = json.loads(record.preferred_slots) if isinstance(record.preferred_slots, str) else record.preferred_slots
        return {
            "id_schedule_request": record.id_schedule_request,
            "id": record.id_schedule_request,
            "id_school_information": record.id_school_information,
            "teacher_code": record.teacher_code,
            "teacher_name": record.teacher_name,
            "subject_name": record.subject_name,
            "preferred_slots": slots_parsed,
            "status": record.status,
            "status_text": record.status_text,
            "conflict_reason": record.conflict_reason,
            "notes": record.notes,
            "created_at": str(record.created_at) if hasattr(record, "created_at") and record.created_at else None,
            "updated_at": str(record.updated_at) if hasattr(record, "updated_at") and record.updated_at else None,
        }

    def update_schedule_request(self, db: Session, id_schedule_request: str, data: TeacherScheduleRequestUpdate) -> Optional[Dict[str, Any]]:
        update_dict = data.dict(exclude_unset=True)
        if "preferred_slots" in update_dict:
            update_dict["preferred_slots"] = json.dumps(update_dict["preferred_slots"]) if not isinstance(update_dict["preferred_slots"], str) else update_dict["preferred_slots"]

        record = self.request_repo.update(db, {"id_schedule_request": id_schedule_request}, update_dict)
        if not record:
            return None
        slots_parsed = json.loads(record.preferred_slots) if isinstance(record.preferred_slots, str) else record.preferred_slots
        return {
            "id_schedule_request": record.id_schedule_request,
            "id": record.id_schedule_request,
            "id_school_information": record.id_school_information,
            "teacher_code": record.teacher_code,
            "teacher_name": record.teacher_name,
            "subject_name": record.subject_name,
            "preferred_slots": slots_parsed,
            "status": record.status,
            "status_text": record.status_text,
            "conflict_reason": record.conflict_reason,
            "notes": record.notes,
        }

    def delete_schedule_request(self, db: Session, id_schedule_request: str) -> bool:
        return self.request_repo.delete(db, {"id_schedule_request": id_schedule_request})

    def seed_initial_requests_if_empty(self, db: Session):
        # Do not seed dummy mock teachers
        pass

    def get_all_category_extras(self, db: Session):
        from domains.schedule.schedule_model import CategoryExtraModel
        self.seed_default_category_extras_if_empty(db)
        records = db.query(CategoryExtraModel).filter(CategoryExtraModel.deleted_at.is_(None)).order_by(CategoryExtraModel.name.asc()).all()
        return [
            {
                "id_category_extra": r.id_category_extra,
                "id": r.id_category_extra,
                "name": r.name,
                "description": r.description,
                "status": r.status,
                "created_at": r.created_at.isoformat() if r.created_at else None,
                "updated_at": r.updated_at.isoformat() if r.updated_at else None,
            }
            for r in records
        ]

    def create_category_extra(self, db: Session, name: str, description: Optional[str] = None, status: bool = True):
        from domains.schedule.schedule_model import CategoryExtraModel
        extra = CategoryExtraModel(name=name, description=description, status=status)
        db.add(extra)
        db.commit()
        db.refresh(extra)
        return {
            "id_category_extra": extra.id_category_extra,
            "id": extra.id_category_extra,
            "name": extra.name,
            "description": extra.description,
            "status": extra.status,
            "created_at": extra.created_at.isoformat() if extra.created_at else None,
            "updated_at": extra.updated_at.isoformat() if extra.updated_at else None,
        }

    def update_category_extra(
        self,
        db: Session,
        id_category_extra: str,
        name: Optional[str] = None,
        description: Optional[str] = None,
        status: Optional[bool] = None,
    ):
        from domains.schedule.schedule_model import CategoryExtraModel
        record = db.query(CategoryExtraModel).filter(
            CategoryExtraModel.id_category_extra == id_category_extra,
            CategoryExtraModel.deleted_at.is_(None)
        ).first()
        if not record:
            return None
        if name is not None:
            record.name = name
        if description is not None:
            record.description = description
        if status is not None:
            record.status = status
        db.commit()
        db.refresh(record)
        return {
            "id_category_extra": record.id_category_extra,
            "id": record.id_category_extra,
            "name": record.name,
            "description": record.description,
            "status": record.status,
            "created_at": record.created_at.isoformat() if record.created_at else None,
            "updated_at": record.updated_at.isoformat() if record.updated_at else None,
        }

    def delete_category_extra(self, db: Session, id_category_extra: str):
        from domains.schedule.schedule_model import CategoryExtraModel
        record = db.query(CategoryExtraModel).filter(CategoryExtraModel.id_category_extra == id_category_extra).first()
        if record:
            db.delete(record)
            db.commit()
            return True
        return False

    def seed_default_category_extras_if_empty(self, db: Session):
        from domains.schedule.schedule_model import CategoryExtraModel
        try:
            count = db.query(CategoryExtraModel).filter(CategoryExtraModel.deleted_at.is_(None)).count()
            if count == 0:
                defaults = [
                    {"name": "Pramuka", "description": "Ekstrakurikuler Wajib Kepramukaan"},
                    {"name": "PMR", "description": "Palang Merah Remaja"},
                    {"name": "Paskibra", "description": "Pasukan Pengibar Bendera"},
                    {"name": "Futsal / Olahraga", "description": "Pengembangan Bakat Olahraga"},
                    {"name": "Seni Tari & Musik", "description": "Pengembangan Bakat Seni Budaya"},
                    {"name": "Rohani / Katolik", "description": "Pembinaan Rohani Siswa"},
                    {"name": "English Club", "description": "Klub Bahasa Inggris"},
                    {"name": "IT & Robotika", "description": "Pengembangan Keterampilan Komputer & Teknologi"},
                ]
                for d in defaults:
                    db.add(CategoryExtraModel(name=d["name"], description=d["description"], status=True))
                db.commit()
        except Exception:
            db.rollback()

    # ScheduleClassExtra methods (Tabel Khusus Data Ekstra Per Kelas)
    def get_class_extras_by_school_info(self, db: Session, id_school_information: str) -> List[Dict[str, Any]]:
        from domains.schedule.schedule_model import ScheduleClassExtraModel
        records = db.query(ScheduleClassExtraModel).filter(
            ScheduleClassExtraModel.id_school_information == id_school_information
        ).all()
        return [
            {
                "id_schedule_class_extra": r.id_schedule_class_extra,
                "id_school_information": r.id_school_information,
                "row_id": r.row_id,
                "day": r.day,
                "jp": r.jp,
                "time_range": r.time_range,
                "class_name": r.class_name,
                "id_class": r.id_class,
                "extra_name": r.extra_name,
                "id_category_extra": r.id_category_extra,
                "status": r.status,
                "created_at": r.created_at.isoformat() if r.created_at else None,
                "updated_at": r.updated_at.isoformat() if r.updated_at else None,
            }
            for r in records
        ]

    def sync_schedule_class_extras(
        self,
        db: Session,
        id_school_information: str,
        matrix_data: Any,
    ) -> Dict[str, Any]:
        from domains.schedule.schedule_model import ScheduleClassExtraModel, CategoryExtraModel
        from domains.classes.class_model import ClassModel

        if isinstance(matrix_data, str):
            try:
                matrix_data = json.loads(matrix_data)
            except Exception:
                matrix_data = []

        if not isinstance(matrix_data, list):
            return {"synced_count": 0}

        # Map kelas (nama kelas -> id_class)
        class_map = {}
        for c in db.query(ClassModel).all():
            if c.name:
                class_map[c.name.strip().upper()] = c.id_class

        # Map kategori ekstra (nama -> id_category_extra)
        cat_extra_map = {}
        for cat in db.query(CategoryExtraModel).all():
            if cat.name:
                cat_extra_map[cat.name.strip().upper()] = cat.id_category_extra

        # Hapus data ekstra lama pada periode ini agar sinkron bersih
        db.query(ScheduleClassExtraModel).filter(
            ScheduleClassExtraModel.id_school_information == id_school_information
        ).delete(synchronize_session=False)

        synced_count = 0
        for row in matrix_data:
            special = row.get("specialActivity")
            is_ekstra = False
            if special:
                atype = str(special.get("activityType", "")).upper()
                title = str(special.get("title", "")).upper()
                if "EKSTRA" in atype or "PRAMUKA" in atype or "EKSTRA" in title:
                    is_ekstra = True

            # HANYA sinkronkan data untuk baris yang merupakan kegiatan EKSTRA
            if not is_ekstra:
                continue

            class_extras = row.get("classExtraActivities") or {}
            if class_extras:
                row_id = str(row.get("id") or f"row-{row.get('day')}-{row.get('jp')}")
                day = str(row.get("day", "Senin"))
                jp = str(row.get("jp", "-"))
                time_range = str(row.get("timeRange", ""))

                for cname, extra_name in class_extras.items():
                    if not extra_name:
                        continue
                    clean_cname = str(cname).strip()
                    clean_extra = str(extra_name).strip()
                    cid = class_map.get(clean_cname.upper())
                    cat_id = cat_extra_map.get(clean_extra.upper())

                    record = ScheduleClassExtraModel(
                        id_school_information=id_school_information,
                        row_id=row_id,
                        day=day,
                        jp=jp,
                        time_range=time_range,
                        class_name=clean_cname,
                        id_class=cid,
                        extra_name=clean_extra,
                        id_category_extra=cat_id,
                        status=True,
                    )
                    db.add(record)
                    synced_count += 1

        db.commit()
        return {"synced_count": synced_count}

    def save_class_extras_batch(
        self,
        db: Session,
        id_school_information: str,
        items: List[Any],
    ) -> List[Dict[str, Any]]:
        from domains.schedule.schedule_model import ScheduleClassExtraModel, CategoryExtraModel
        from domains.classes.class_model import ClassModel

        class_map = {}
        for c in db.query(ClassModel).all():
            if c.name:
                class_map[c.name.strip().upper()] = c.id_class

        cat_extra_map = {}
        for cat in db.query(CategoryExtraModel).all():
            if cat.name:
                cat_extra_map[cat.name.strip().upper()] = cat.id_category_extra

        # Hapus data sebelumnya untuk periode ini
        db.query(ScheduleClassExtraModel).filter(
            ScheduleClassExtraModel.id_school_information == id_school_information
        ).delete(synchronize_session=False)

        for item in items:
            item_dict = item if isinstance(item, dict) else item.dict()
            cname = str(item_dict.get("class_name", "")).strip()
            extra_name = str(item_dict.get("extra_name", "")).strip()
            cid = item_dict.get("id_class") or class_map.get(cname.upper())
            cat_id = item_dict.get("id_category_extra") or cat_extra_map.get(extra_name.upper())

            record = ScheduleClassExtraModel(
                id_school_information=id_school_information,
                row_id=str(item_dict.get("row_id", "")),
                day=str(item_dict.get("day", "Senin")),
                jp=str(item_dict.get("jp", "-")),
                time_range=str(item_dict.get("time_range", "")),
                class_name=cname,
                id_class=cid,
                extra_name=extra_name,
                id_category_extra=cat_id,
                status=bool(item_dict.get("status", True)),
            )
            db.add(record)

        db.commit()
        return self.get_class_extras_by_school_info(db, id_school_information)





