from datetime import datetime
from typing import Any, Dict, List, Optional
from sqlalchemy.orm import Session
from domains.extracurricular.extracurricular_model import (
    ExtracurricularModel,
    ExtracurricularCoachModel,
    ExtracurricularParticipantModel,
    ExtracurricularTpModel,
    ExtracurricularGradeModel,
)
from domains.extracurricular.extracurricular_repository import ExtracurricularRepository
from domains.extracurricular.dto.extracurricular_schema import (
    ExtracurricularCreate,
    ExtracurricularUpdate,
    GradeItemInput,
)
from domains.schedule.schedule_model import CategoryExtraModel, ScheduleClassExtraModel
from domains.schoolInformation.school_information_model import SchoolInformationModel
from domains.classes.class_model import ClassModel, class_student_association


PREDIKAT_LABELS = {
    "amat_baik": "amat baik",
    "baik": "baik",
    "cukup_baik": "cukup baik",
}

CURRICULUM_ROLES = {"kurikulum", "waka_kurikulum", "admin", "superadmin"}


def generate_grade_description(tp_text: str, predikat: str) -> str:
    clean_tp = (tp_text or "").strip().rstrip(".")
    if clean_tp:
        clean_tp = clean_tp[0].lower() + clean_tp[1:]
    label = PREDIKAT_LABELS.get(predikat, "baik")
    return f"Peserta didik mampu {clean_tp} dengan {label}."


class ExtracurricularService:
    def __init__(self):
        self.repo = ExtracurricularRepository()

    def _is_curriculum(self, user_payload: Dict[str, Any]) -> bool:
        active_role = str(user_payload.get("active_role") or "").lower().strip()
        if active_role:
            return active_role in CURRICULUM_ROLES
        roles = [str(r).lower().strip() for r in (user_payload.get("roles") or [])]
        return any(r in CURRICULUM_ROLES for r in roles)

    def _is_teacher(self, user_payload: Dict[str, Any]) -> bool:
        active_role = str(user_payload.get("active_role") or "").lower().strip()
        if active_role:
            return active_role in {"guru", "teacher"}
        roles = [str(r).lower().strip() for r in (user_payload.get("roles") or [])]
        return any(r in {"guru", "teacher"} for r in roles)

    def _is_student(self, user_payload: Dict[str, Any]) -> bool:
        active_role = str(user_payload.get("active_role") or "").lower().strip()
        if active_role:
            return active_role in {"siswa", "student"}
        roles = [str(r).lower().strip() for r in (user_payload.get("roles") or [])]
        return any(r in {"siswa", "student"} for r in roles)

    def _get_schedule_label(
        self,
        db: Session,
        id_school_information: str,
        id_category_extra: str,
        category_name: str,
    ) -> str:
        rows = (
            db.query(ScheduleClassExtraModel)
            .filter(
                ScheduleClassExtraModel.id_school_information == id_school_information,
                (ScheduleClassExtraModel.id_category_extra == id_category_extra)
                | (ScheduleClassExtraModel.extra_name.ilike(category_name)),
            )
            .all()
        )
        if not rows:
            return "Menyesuaikan Jadwal Ekstra"
        seen = []
        for r in rows:
            slot = f"{r.day} ({r.time_range or '-'})"
            if slot not in seen:
                seen.append(slot)
        return ", ".join(seen[:3])

    def _serialize_extra(
        self,
        db: Session,
        extra: ExtracurricularModel,
        student_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        active_count = self.repo.count_active_participants(db, extra.id_extracurricular)
        sisa_kuota = (
            max(0, extra.kuota - active_count) if extra.kuota is not None else None
        )
        cat_name = extra.category_extra.name if extra.category_extra else "-"
        schedule_label = self._get_schedule_label(
            db,
            extra.id_school_information,
            extra.id_category_extra,
            cat_name,
        )
        coaches_list = []
        for c in extra.coaches or []:
            emp = c.employee
            if emp:
                coaches_list.append(
                    {
                        "id_employee": emp.id,
                        "name": emp.formatted_name
                        or f"{emp.first_name} {emp.last_name or ''}".strip(),
                        "niy": emp.niy,
                    }
                )

        is_registered = False
        my_status = None
        if student_id:
            part = self.repo.find_participant_record(
                db, extra.id_extracurricular, student_id
            )
            if part:
                my_status = part.status
                is_registered = part.status == "aktif"

        return {
            "id_extracurricular": extra.id_extracurricular,
            "nama_ekstra": extra.nama_ekstra,
            "id_category_extra": extra.id_category_extra,
            "category_extra_name": cat_name,
            "id_school_information": extra.id_school_information,
            "periode": extra.school_information.periode if extra.school_information else "-",
            "semester": extra.semester,
            "kuota": extra.kuota,
            "jumlah_peserta": active_count,
            "sisa_kuota": sisa_kuota,
            "deskripsi": extra.deskripsi,
            "status": extra.status,
            "jadwal": schedule_label,
            "coaches": coaches_list,
            "is_registered": is_registered,
            "my_status": my_status,
            "created_at": str(extra.created_at) if extra.created_at else None,
            "updated_at": str(extra.updated_at) if extra.updated_at else None,
        }

    def _get_student_allowed_categories_by_school_info(
        self,
        db: Session,
        student_id: str,
        school_info_ids: set,
    ) -> Dict[str, Optional[tuple]]:
        """
        Return mapping id_school_information -> (allowed_cat_ids, allowed_cat_names)
        berdasarkan jadwal ekstra kelas siswa pada tabel `schedule_class_extras`.
        Jika suatu periode belum memiliki konfigurasi `schedule_class_extras` sama sekali,
        nilainya None (tidak dibatasi).
        """
        if not school_info_ids:
            return {}

        student_classes = (
            db.query(ClassModel)
            .join(
                class_student_association,
                class_student_association.c.id_class == ClassModel.id_class,
            )
            .filter(class_student_association.c.id_student == student_id)
            .all()
        )

        allowed_map: Dict[str, Optional[tuple]] = {}
        for si_id in school_info_ids:
            if not si_id:
                continue
            all_si_rows = (
                db.query(ScheduleClassExtraModel)
                .filter(
                    ScheduleClassExtraModel.id_school_information == si_id,
                    ScheduleClassExtraModel.status == True,
                )
                .all()
            )
            if not all_si_rows:
                allowed_map[si_id] = None
                continue

            if not student_classes:
                allowed_map[si_id] = (set(), set())
                continue

            si_classes = [
                c for c in student_classes if c.id_school_information == si_id
            ]
            target_classes = si_classes if si_classes else student_classes

            target_class_ids = {c.id_class for c in target_classes if c.id_class}
            target_class_names = {
                (c.name or "").strip().upper()
                for c in target_classes
                if (c.name or "").strip()
            }

            allowed_cat_ids = set()
            allowed_cat_names = set()
            for row in all_si_rows:
                row_cname = (row.class_name or "").strip().upper()
                if (row.id_class and row.id_class in target_class_ids) or (
                    row_cname and row_cname in target_class_names
                ):
                    if row.id_category_extra:
                        allowed_cat_ids.add(row.id_category_extra)
                    if row.extra_name and row.extra_name.strip():
                        allowed_cat_names.add(row.extra_name.strip().upper())

            allowed_map[si_id] = (allowed_cat_ids, allowed_cat_names)

        return allowed_map

    def _is_extra_allowed_for_student(
        self,
        extra: ExtracurricularModel,
        allowed_map: Dict[str, Optional[tuple]],
    ) -> bool:
        allowed = allowed_map.get(extra.id_school_information)
        if allowed is None:
            return True
        allowed_cat_ids, allowed_cat_names = allowed
        if extra.id_category_extra and extra.id_category_extra in allowed_cat_ids:
            return True
        cat_name = (
            extra.category_extra.name if extra.category_extra else ""
        ).strip().upper()
        if cat_name and cat_name in allowed_cat_names:
            return True
        return False

    def list_extracurriculars(
        self,
        db: Session,
        user_payload: Dict[str, Any],
        id_school_information: Optional[str] = None,
        semester: Optional[str] = None,
        status: Optional[str] = None,
        search: Optional[str] = None,
        for_registration: bool = False,
    ) -> List[Dict[str, Any]]:
        user_id = str(user_payload.get("sub") or "")
        coach_emp_id = None
        student_id = None

        if self._is_student(user_payload) or for_registration:
            stu = self.repo.find_student_by_user_id(db, user_id)
            student_id = stu.id if stu else None
            status = "aktif"
        elif self._is_teacher(user_payload) and not self._is_curriculum(user_payload):
            emp = self.repo.find_employee_by_user_id(db, user_id)
            if not emp:
                return []
            coach_emp_id = emp.id

        records = self.repo.find_all(
            db,
            id_school_information=id_school_information,
            semester=semester,
            status=status,
            coach_employee_id=coach_emp_id,
            search=search,
        )

        if student_id and (self._is_student(user_payload) or for_registration):
            si_ids = {
                r.id_school_information for r in records if r.id_school_information
            }
            allowed_map = self._get_student_allowed_categories_by_school_info(
                db, student_id, si_ids
            )
            filtered_records = []
            for r in records:
                part = self.repo.find_participant_record(
                    db, r.id_extracurricular, student_id
                )
                is_already_active = bool(part and part.status == "aktif")
                if is_already_active or self._is_extra_allowed_for_student(
                    r, allowed_map
                ):
                    filtered_records.append(r)
            records = filtered_records

        return [self._serialize_extra(db, r, student_id=student_id) for r in records]

    def create_extracurricular(
        self, db: Session, data: ExtracurricularCreate
    ) -> Dict[str, Any]:
        cat = (
            db.query(CategoryExtraModel)
            .filter(CategoryExtraModel.id_category_extra == data.id_category_extra)
            .first()
        )
        if not cat:
            raise ValueError("Jenis ekstra tidak ditemukan.")
        si = (
            db.query(SchoolInformationModel)
            .filter(
                SchoolInformationModel.id_school_information
                == data.id_school_information
            )
            .first()
        )
        if not si:
            raise ValueError("Tahun ajaran / periode tidak ditemukan.")

        extra = ExtracurricularModel(
            nama_ekstra=data.nama_ekstra.strip(),
            id_category_extra=data.id_category_extra,
            id_school_information=data.id_school_information,
            semester=data.semester,
            kuota=data.kuota,
            deskripsi=data.deskripsi,
            status=data.status,
        )
        db.add(extra)
        db.flush()

        for emp_id in set(data.coach_ids or []):
            db.add(
                ExtracurricularCoachModel(
                    id_extracurricular=extra.id_extracurricular, id_employee=emp_id
                )
            )
        db.commit()
        created = self.repo.find_by_id(db, extra.id_extracurricular)
        return self._serialize_extra(db, created)

    def update_extracurricular(
        self, db: Session, id_extracurricular: str, data: ExtracurricularUpdate
    ) -> Dict[str, Any]:
        extra = self.repo.find_by_id(db, id_extracurricular)
        if not extra:
            raise ValueError("Data ekstrakurikuler tidak ditemukan.")

        if data.nama_ekstra is not None:
            extra.nama_ekstra = data.nama_ekstra.strip()
        if data.id_category_extra is not None:
            extra.id_category_extra = data.id_category_extra
        if data.id_school_information is not None:
            extra.id_school_information = data.id_school_information
        if data.semester is not None:
            extra.semester = data.semester
        if data.clear_kuota:
            extra.kuota = None
        elif data.kuota is not None:
            extra.kuota = data.kuota
        if data.deskripsi is not None:
            extra.deskripsi = data.deskripsi
        if data.status is not None:
            extra.status = data.status

        if data.coach_ids is not None:
            db.query(ExtracurricularCoachModel).filter(
                ExtracurricularCoachModel.id_extracurricular == id_extracurricular
            ).delete(synchronize_session=False)
            for emp_id in set(data.coach_ids):
                db.add(
                    ExtracurricularCoachModel(
                        id_extracurricular=id_extracurricular, id_employee=emp_id
                    )
                )

        db.commit()
        updated = self.repo.find_by_id(db, id_extracurricular)
        return self._serialize_extra(db, updated)

    def delete_extracurricular(self, db: Session, id_extracurricular: str) -> None:
        extra = self.repo.find_by_id(db, id_extracurricular)
        if not extra:
            raise ValueError("Data ekstrakurikuler tidak ditemukan.")
        db.delete(extra)
        db.commit()

    def _assert_coach_or_curriculum(
        self, db: Session, id_extracurricular: str, user_payload: Dict[str, Any]
    ) -> Optional[str]:
        """Returns employee_id if teacher/curriculum has an employee record; raises PermissionError otherwise."""
        user_id = str(user_payload.get("sub") or "")
        emp = self.repo.find_employee_by_user_id(db, user_id)
        if self._is_curriculum(user_payload):
            return emp.id if emp else None
        if self._is_teacher(user_payload):
            if not emp or not self.repo.is_coach(db, id_extracurricular, emp.id):
                raise PermissionError(
                    "Anda bukan pembina pada ekstrakurikuler ini."
                )
            return emp.id
        raise PermissionError("Anda tidak memiliki akses untuk aksi ini.")

    def register_student_self(
        self, db: Session, id_extracurricular: str, user_payload: Dict[str, Any]
    ) -> Dict[str, Any]:
        user_id = str(user_payload.get("sub") or "")
        student = self.repo.find_student_by_user_id(db, user_id)
        if not student:
            raise ValueError("Profil siswa tidak ditemukan.")

        try:
            extra = self.repo.find_by_id(db, id_extracurricular, for_update=True)
            if not extra:
                raise ValueError("Ekstrakurikuler tidak ditemukan.")
            if extra.status != "aktif":
                raise ValueError(
                    "Pendaftaran ditolak: ekstrakurikuler sedang tidak aktif."
                )

            allowed_map = self._get_student_allowed_categories_by_school_info(
                db, student.id, {extra.id_school_information}
            )
            if not self._is_extra_allowed_for_student(extra, allowed_map):
                raise ValueError(
                    "Pendaftaran ditolak: jenis ekstrakurikuler ini tidak dijadwalkan untuk kelas Anda."
                )

            existing = self.repo.find_participant_record(
                db, id_extracurricular, student.id
            )
            if existing and existing.status == "aktif":
                raise ValueError(
                    "Anda sudah terdaftar pada ekstrakurikuler ini."
                )

            if extra.kuota is not None:
                active_cnt = self.repo.count_active_participants(
                    db, id_extracurricular
                )
                if active_cnt >= extra.kuota:
                    raise ValueError("Kuota ekstrakurikuler sudah penuh.")

            if existing:
                existing.status = "aktif"
                existing.didaftarkan_oleh = "siswa"
                existing.tanggal_daftar = datetime.utcnow()
                existing.tanggal_keluar = None
            else:
                db.add(
                    ExtracurricularParticipantModel(
                        id_extracurricular=id_extracurricular,
                        id_student=student.id,
                        didaftarkan_oleh="siswa",
                        status="aktif",
                        tanggal_daftar=datetime.utcnow(),
                    )
                )
            db.commit()
        except Exception:
            db.rollback()
            raise

        refreshed = self.repo.find_by_id(db, id_extracurricular)
        return self._serialize_extra(db, refreshed, student_id=student.id)

    def get_my_extracurriculars(
        self, db: Session, user_payload: Dict[str, Any]
    ) -> List[Dict[str, Any]]:
        user_id = str(user_payload.get("sub") or "")
        student = self.repo.find_student_by_user_id(db, user_id)
        if not student:
            raise ValueError("Profil siswa tidak ditemukan.")
        parts = self.repo.find_student_participations(db, student.id)
        result = []
        for p in parts:
            extra = p.extracurricular
            if not extra:
                continue
            grade = p.grades[0] if p.grades else None
            cat_name = extra.category_extra.name if extra.category_extra else "-"
            coaches_names = [
                c.employee.formatted_name
                or f"{c.employee.first_name} {c.employee.last_name or ''}".strip()
                for c in (extra.coaches or [])
                if c.employee
            ]
            result.append(
                {
                    "id_participant": p.id,
                    "id_extracurricular": extra.id_extracurricular,
                    "nama_ekstra": extra.nama_ekstra,
                    "category_extra_name": cat_name,
                    "periode": extra.school_information.periode
                    if extra.school_information
                    else "-",
                    "semester": extra.semester,
                    "jadwal": self._get_schedule_label(
                        db,
                        extra.id_school_information,
                        extra.id_category_extra,
                        cat_name,
                    ),
                    "coaches": coaches_names,
                    "status_peserta": p.status,
                    "tanggal_daftar": str(p.tanggal_daftar) if p.tanggal_daftar else None,
                    "grade": {
                        "predikat": grade.predikat,
                        "predikat_label": PREDIKAT_LABELS.get(grade.predikat, grade.predikat),
                        "deskripsi": grade.deskripsi,
                        "deskripsi_tp": grade.tp.deskripsi_tp if grade.tp else None,
                    }
                    if grade
                    else None,
                }
            )
        return result

    def list_participants(
        self, db: Session, id_extracurricular: str, user_payload: Dict[str, Any]
    ) -> List[Dict[str, Any]]:
        self._assert_coach_or_curriculum(db, id_extracurricular, user_payload)
        parts = self.repo.find_participants(db, id_extracurricular)
        res = []
        for p in parts:
            stu = p.student
            grade = p.grades[0] if p.grades else None
            stu_name = (
                f"{stu.first_name} {stu.last_name or ''}".strip() if stu else "-"
            )
            class_name = "-"
            if stu and getattr(stu, "classes", None):
                class_name = stu.classes[0].name if stu.classes else "-"
            res.append(
                {
                    "id_participant": p.id,
                    "id_student": p.id_student,
                    "nis": stu.nis if stu else "-",
                    "nama_siswa": stu_name,
                    "kelas": class_name,
                    "didaftarkan_oleh": p.didaftarkan_oleh,
                    "status": p.status,
                    "tanggal_daftar": str(p.tanggal_daftar) if p.tanggal_daftar else None,
                    "tanggal_keluar": str(p.tanggal_keluar) if p.tanggal_keluar else None,
                    "grade": {
                        "id_grade": grade.id,
                        "id_tp": grade.id_tp,
                        "deskripsi_tp": grade.tp.deskripsi_tp if grade.tp else "",
                        "predikat": grade.predikat,
                        "deskripsi": grade.deskripsi,
                    }
                    if grade
                    else None,
                }
            )
        return res

    def add_participants(
        self,
        db: Session,
        id_extracurricular: str,
        student_ids: List[str],
        user_payload: Dict[str, Any],
    ) -> Dict[str, Any]:
        self._assert_coach_or_curriculum(db, id_extracurricular, user_payload)
        actor = "waka_kurikulum" if self._is_curriculum(user_payload) else "guru"

        try:
            extra = self.repo.find_by_id(db, id_extracurricular, for_update=True)
            if not extra:
                raise ValueError("Data ekstrakurikuler tidak ditemukan.")

            added = 0
            for sid in set(student_ids):
                existing = self.repo.find_participant_record(
                    db, id_extracurricular, sid
                )
                if existing and existing.status == "aktif":
                    continue
                if extra.kuota is not None:
                    active_cnt = self.repo.count_active_participants(
                        db, id_extracurricular
                    )
                    if active_cnt >= extra.kuota:
                        raise ValueError("Kuota ekstrakurikuler sudah penuh.")
                if existing:
                    existing.status = "aktif"
                    existing.didaftarkan_oleh = actor
                    existing.tanggal_daftar = datetime.utcnow()
                    existing.tanggal_keluar = None
                else:
                    db.add(
                        ExtracurricularParticipantModel(
                            id_extracurricular=id_extracurricular,
                            id_student=sid,
                            didaftarkan_oleh=actor,
                            status="aktif",
                            tanggal_daftar=datetime.utcnow(),
                        )
                    )
                db.flush()
                added += 1
            db.commit()
            return {"added": added}
        except Exception:
            db.rollback()
            raise

    def remove_participant(
        self,
        db: Session,
        id_extracurricular: str,
        id_participant: str,
        user_payload: Dict[str, Any],
    ) -> None:
        self._assert_coach_or_curriculum(db, id_extracurricular, user_payload)
        part = self.repo.find_participant_by_id(db, id_participant)
        if not part or part.id_extracurricular != id_extracurricular:
            raise ValueError("Peserta ekstrakurikuler tidak ditemukan.")
        part.status = "keluar"
        part.tanggal_keluar = datetime.utcnow()
        db.commit()

    def list_tps(
        self, db: Session, id_extracurricular: str, user_payload: Dict[str, Any]
    ) -> List[Dict[str, Any]]:
        self._assert_coach_or_curriculum(db, id_extracurricular, user_payload)
        tps = self.repo.find_tps(db, id_extracurricular)
        return [
            {
                "id_tp": t.id,
                "id_extracurricular": t.id_extracurricular,
                "deskripsi_tp": t.deskripsi_tp,
                "created_at": str(t.created_at) if t.created_at else None,
            }
            for t in tps
        ]

    def create_tp(
        self,
        db: Session,
        id_extracurricular: str,
        deskripsi_tp: str,
        user_payload: Dict[str, Any],
    ) -> Dict[str, Any]:
        if not self._is_teacher(user_payload):
            raise PermissionError(
                "Hanya Guru Pembina yang dapat menambah Tujuan Pembelajaran."
            )
        self._assert_coach_or_curriculum(db, id_extracurricular, user_payload)
        tp = ExtracurricularTpModel(
            id_extracurricular=id_extracurricular, deskripsi_tp=deskripsi_tp.strip()
        )
        db.add(tp)
        db.commit()
        db.refresh(tp)
        return {
            "id_tp": tp.id,
            "id_extracurricular": tp.id_extracurricular,
            "deskripsi_tp": tp.deskripsi_tp,
        }

    def update_tp(
        self,
        db: Session,
        id_extracurricular: str,
        id_tp: str,
        deskripsi_tp: str,
        user_payload: Dict[str, Any],
    ) -> Dict[str, Any]:
        if not self._is_teacher(user_payload):
            raise PermissionError(
                "Hanya Guru Pembina yang dapat mengubah Tujuan Pembelajaran."
            )
        self._assert_coach_or_curriculum(db, id_extracurricular, user_payload)
        tp = self.repo.find_tp_by_id(db, id_tp)
        if not tp or tp.id_extracurricular != id_extracurricular:
            raise ValueError("Tujuan pembelajaran tidak ditemukan.")
        tp.deskripsi_tp = deskripsi_tp.strip()
        db.commit()
        db.refresh(tp)
        return {
            "id_tp": tp.id,
            "id_extracurricular": tp.id_extracurricular,
            "deskripsi_tp": tp.deskripsi_tp,
        }

    def delete_tp(
        self,
        db: Session,
        id_extracurricular: str,
        id_tp: str,
        user_payload: Dict[str, Any],
    ) -> None:
        if not self._is_teacher(user_payload):
            raise PermissionError(
                "Hanya Guru Pembina yang dapat menghapus Tujuan Pembelajaran."
            )
        self._assert_coach_or_curriculum(db, id_extracurricular, user_payload)
        tp = self.repo.find_tp_by_id(db, id_tp)
        if not tp or tp.id_extracurricular != id_extracurricular:
            raise ValueError("Tujuan pembelajaran tidak ditemukan.")
        db.delete(tp)
        db.commit()

    def save_bulk_grades(
        self,
        db: Session,
        id_extracurricular: str,
        grades_input: List[GradeItemInput],
        user_payload: Dict[str, Any],
    ) -> Dict[str, Any]:
        if not self._is_teacher(user_payload):
            raise PermissionError(
                "Hanya Guru Pembina yang dapat menginput atau mengubah nilai."
            )
        emp_id = self._assert_coach_or_curriculum(db, id_extracurricular, user_payload)

        saved_count = 0
        for item in grades_input:
            part = self.repo.find_participant_by_id(db, item.id_participant)
            if not part or part.id_extracurricular != id_extracurricular:
                raise ValueError("Peserta tidak valid untuk ekstrakurikuler ini.")
            if part.status != "aktif":
                raise ValueError(
                    "Nilai hanya dapat diinput untuk peserta berstatus aktif."
                )

            tp = self.repo.find_tp_by_id(db, item.id_tp)
            if not tp or tp.id_extracurricular != id_extracurricular:
                raise ValueError("Tujuan pembelajaran tidak sesuai ekstrakurikuler.")

            desc_text = generate_grade_description(tp.deskripsi_tp, item.predikat)
            existing_grade = self.repo.find_grade_by_participant(db, part.id)
            if existing_grade:
                existing_grade.id_tp = tp.id
                existing_grade.predikat = item.predikat
                existing_grade.deskripsi = desc_text
                existing_grade.diinput_oleh = emp_id
            else:
                db.add(
                    ExtracurricularGradeModel(
                        id_participant=part.id,
                        id_tp=tp.id,
                        predikat=item.predikat,
                        deskripsi=desc_text,
                        diinput_oleh=emp_id,
                    )
                )
            saved_count += 1

        db.commit()
        return {"saved": saved_count}


    def get_attendance_meetings(
        self,
        db: Session,
        id_extracurricular: str,
        user_payload: Dict[str, Any],
    ) -> Dict[str, Any]:
        """Generate daftar pertemuan ekstrakurikuler berdasarkan jadwal kategori ekstra & kalender akademik."""
        self._assert_coach_or_curriculum(db, id_extracurricular, user_payload)
        extra = self.repo.find_by_id(db, id_extracurricular)
        if not extra:
            raise ValueError("Ekstrakurikuler tidak ditemukan.")
        return self._build_meetings_for_extra(db, extra)

    def _build_meetings_for_extra(
        self,
        db: Session,
        extra: Any,
    ) -> Dict[str, Any]:
        from domains.academicCalendar.academic_calendar_model import AcademicCalendarModel
        from domains.extracurricular.extracurricular_model import ExtracurricularAttendanceModel

        id_extracurricular = extra.id_extracurricular

        cat_name = extra.category_extra.name if extra.category_extra else ""
        sched_rows = (
            db.query(ScheduleClassExtraModel)
            .filter(
                ScheduleClassExtraModel.id_school_information == extra.id_school_information,
                (ScheduleClassExtraModel.id_category_extra == extra.id_category_extra)
                | (ScheduleClassExtraModel.extra_name.ilike(cat_name)),
            )
            .all()
        )

        # Map hari jadwal -> info slot (time_range, jp)
        day_slot_map: Dict[str, Dict[str, Any]] = {}
        schedule_slots: List[Dict[str, Any]] = []
        seen_slot_keys = set()
        for r in sched_rows:
            d_key = (r.day or "").strip().lower()
            if not d_key:
                continue
            slot_key = f"{d_key}|{r.time_range or ''}|{r.jp or ''}"
            if slot_key not in seen_slot_keys:
                seen_slot_keys.add(slot_key)
                schedule_slots.append(
                    {
                        "day": r.day,
                        "time_range": r.time_range or "-",
                        "jp": r.jp or "-",
                    }
                )
            if d_key not in day_slot_map:
                day_slot_map[d_key] = {
                    "day": r.day,
                    "time_range": r.time_range or "-",
                    "jp": r.jp or "-",
                }

        # Ambil hari efektif dari kalender akademik (JSON calendar_data)
        import json as _json
        import re as _re
        from datetime import date as _date
        from domains.schoolInformation.school_information_model import SchoolInformationModel

        DAY_NAMES_ID = ["Senin", "Selasa", "Rabu", "Kamis", "Jumat", "Sabtu", "Minggu"]
        cal_record = (
            db.query(AcademicCalendarModel)
            .filter(AcademicCalendarModel.id_school_information == extra.id_school_information)
            .first()
        )
        if not cal_record:
            si = (
                db.query(SchoolInformationModel)
                .filter(SchoolInformationModel.id_school_information == extra.id_school_information)
                .first()
            )
            if si and si.periode:
                m = _re.search(r"(\d{4}[/-]\d{4})", si.periode)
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

        cal_days: List[Dict[str, str]] = []
        target_sem = (extra.semester or "").strip().upper()
        if cal_record and cal_record.calendar_data:
            try:
                cal_json = (
                    _json.loads(cal_record.calendar_data)
                    if isinstance(cal_record.calendar_data, str)
                    else cal_record.calendar_data
                )
                for sem in cal_json.get("semesters", []):
                    sem_name = str(sem.get("name") or sem.get("semester") or "").strip().upper()
                    if target_sem and sem_name and target_sem not in sem_name:
                        continue
                    for month in sem.get("months", []):
                        yr = int(month.get("year") or 0)
                        mo = int(month.get("month_number") or 0)
                        if not yr or not mo:
                            continue
                        for day_key, cell in (month.get("cells") or {}).items():
                            if not isinstance(cell, dict) or not cell.get("valid"):
                                continue
                            if not cell.get("is_effective", True):
                                continue
                            try:
                                d_obj = _date(yr, mo, int(day_key))
                            except Exception:
                                continue
                            day_name = DAY_NAMES_ID[d_obj.weekday()]
                            cal_days.append(
                                {
                                    "date": d_obj.isoformat(),
                                    "day": day_name,
                                    "semester": sem_name or target_sem or "GANJIL",
                                }
                            )
            except Exception:
                pass

        cal_days.sort(key=lambda x: x["date"])

        from domains.extracurricular.extracurricular_model import (
            ExtracurricularAttendanceModel,
            ExtracurricularAttendanceSessionModel,
        )

        # Hitung total peserta aktif & rekap pertemuan yang sudah dicatat
        active_participants = [p for p in (extra.participants or []) if p.status == "aktif"]
        total_participants = len(active_participants)

        att_rows = (
            db.query(ExtracurricularAttendanceModel)
            .filter(ExtracurricularAttendanceModel.id_extracurricular == id_extracurricular)
            .all()
        )
        att_by_date: Dict[str, List[ExtracurricularAttendanceModel]] = {}
        for a in att_rows:
            d_str = a.meeting_date.isoformat() if a.meeting_date else ""
            att_by_date.setdefault(d_str, []).append(a)

        session_rows = (
            db.query(ExtracurricularAttendanceSessionModel)
            .filter(ExtracurricularAttendanceSessionModel.id_extracurricular == id_extracurricular)
            .all()
        )
        session_by_date = {
            (s.meeting_date.isoformat() if s.meeting_date else ""): s for s in session_rows
        }

        meetings: List[Dict[str, Any]] = []
        pertemuan_ke = 1
        for cday in cal_days:
            c_day_lower = (cday["day"] or "").strip().lower()
            if day_slot_map and c_day_lower not in day_slot_map:
                continue
            slot_info = day_slot_map.get(c_day_lower, {"day": cday["day"], "time_range": "-", "jp": "-"})
            d_str = cday["date"]
            recs = att_by_date.get(d_str, [])
            hadir_cnt = sum(1 for r in recs if r.status == "HADIR")
            ses_row = session_by_date.get(d_str)
            ses_eval = self._evaluate_session_open(ses_row)
            meetings.append(
                {
                    "pertemuan_ke": pertemuan_ke,
                    "date": d_str,
                    "day": cday["day"] or slot_info["day"],
                    "time_range": slot_info["time_range"],
                    "jp": slot_info["jp"],
                    "semester": cday["semester"],
                    "is_recorded": len(recs) > 0,
                    "recorded_count": len(recs),
                    "hadir_count": hadir_cnt,
                    "total_participants": total_participants,
                    "is_open": ses_eval["is_open"],
                    "raw_is_open": ses_eval["raw_is_open"],
                    "close_at": ses_eval["close_at"],
                    "closed_reason": ses_eval["closed_reason"],
                    "agenda": ses_row.agenda if ses_row else None,
                }
            )
            pertemuan_ke += 1

        return {
            "id_extracurricular": extra.id_extracurricular,
            "nama_ekstra": extra.nama_ekstra,
            "category_name": cat_name,
            "semester": extra.semester,
            "has_schedule_slots": len(schedule_slots) > 0,
            "schedule_slots": schedule_slots,
            "total_participants": total_participants,
            "meetings": meetings,
        }

    def get_attendance_sheet(
        self,
        db: Session,
        id_extracurricular: str,
        meeting_date: str,
        user_payload: Dict[str, Any],
    ) -> Dict[str, Any]:
        """Ambil daftar peserta aktif beserta status kehadirannya pada tanggal pertemuan."""
        from datetime import datetime as dt_cls
        from domains.extracurricular.extracurricular_model import (
            ExtracurricularAttendanceModel,
            ExtracurricularAttendanceSessionModel,
        )

        self._assert_coach_or_curriculum(db, id_extracurricular, user_payload)
        extra = self.repo.find_by_id(db, id_extracurricular)
        if not extra:
            raise ValueError("Ekstrakurikuler tidak ditemukan.")

        try:
            target_date = dt_cls.strptime(meeting_date, "%Y-%m-%d").date()
        except ValueError:
            raise ValueError("Format tanggal tidak valid (gunakan YYYY-MM-DD).")

        session_row = (
            db.query(ExtracurricularAttendanceSessionModel)
            .filter(
                ExtracurricularAttendanceSessionModel.id_extracurricular == id_extracurricular,
                ExtracurricularAttendanceSessionModel.meeting_date == target_date,
            )
            .first()
        )
        ses_eval = self._evaluate_session_open(session_row)

        participants = [p for p in (extra.participants or []) if p.status == "aktif"]
        existing_rows = (
            db.query(ExtracurricularAttendanceModel)
            .filter(
                ExtracurricularAttendanceModel.id_extracurricular == id_extracurricular,
                ExtracurricularAttendanceModel.meeting_date == target_date,
            )
            .all()
        )
        att_map = {r.id_student: r for r in existing_rows}

        items: List[Dict[str, Any]] = []
        for idx, p in enumerate(participants, start=1):
            st = p.student
            if not st:
                continue
            full_name = f"{st.first_name} {st.last_name or ''}".strip()
            rec = att_map.get(st.id)
            cls_name = "-"
            if hasattr(st, "classes") and st.classes:
                cls_name = st.classes[0].name or st.classes[0].kelas or "-"
            items.append(
                {
                    "no": idx,
                    "id_participant": p.id,
                    "id_student": st.id,
                    "nis": st.nis,
                    "nisn": st.nisn,
                    "name": full_name,
                    "class_name": cls_name,
                    "profile_url": st.profile_url,
                    "status": rec.status if rec else "BELUM_DICATAT",
                    "notes": rec.notes if rec else "",
                    "verification_method": rec.verification_method if rec else None,
                }
            )

        return {
            "id_extracurricular": id_extracurricular,
            "meeting_date": meeting_date,
            "total_participants": len(items),
            "is_open": ses_eval["is_open"],
            "raw_is_open": ses_eval["raw_is_open"],
            "close_at": ses_eval["close_at"],
            "closed_reason": ses_eval["closed_reason"],
            "agenda": session_row.agenda if session_row else None,
            "students": items,
        }

    @staticmethod
    def _evaluate_session_open(session_row: Any) -> Dict[str, Any]:
        from datetime import datetime as dt_cls

        if not session_row:
            return {
                "is_open": False,
                "raw_is_open": False,
                "close_at": None,
                "closed_reason": "Form kehadiran pertemuan ini belum dibuka oleh pembina.",
            }
        raw_open = bool(session_row.is_open)
        close_at_dt = session_row.close_at
        close_at_iso = close_at_dt.strftime("%Y-%m-%dT%H:%M") if close_at_dt else None

        if not raw_open:
            return {
                "is_open": False,
                "raw_is_open": False,
                "close_at": close_at_iso,
                "closed_reason": "Form kehadiran pertemuan ini sedang ditutup oleh pembina.",
            }
        if close_at_dt and dt_cls.now() > close_at_dt:
            return {
                "is_open": False,
                "raw_is_open": raw_open,
                "close_at": close_at_iso,
                "closed_reason": f"Form kehadiran sudah melewati batas waktu tutup ({close_at_dt.strftime('%d-%m-%Y %H:%M')}).",
            }
        return {
            "is_open": True,
            "raw_is_open": raw_open,
            "close_at": close_at_iso,
            "closed_reason": None,
        }

    def update_attendance_session_status(
        self,
        db: Session,
        id_extracurricular: str,
        data: Any,
        user_payload: Dict[str, Any],
    ) -> Dict[str, Any]:
        """Buka / tutup form kehadiran pertemuan beserta tanggal & jam tutupnya."""
        from datetime import datetime as dt_cls
        from domains.extracurricular.extracurricular_model import ExtracurricularAttendanceSessionModel

        self._assert_coach_or_curriculum(db, id_extracurricular, user_payload)
        extra = self.repo.find_by_id(db, id_extracurricular)
        if not extra:
            raise ValueError("Ekstrakurikuler tidak ditemukan.")

        try:
            target_date = dt_cls.strptime(data.meeting_date, "%Y-%m-%d").date()
        except ValueError:
            raise ValueError("Format tanggal pertemuan tidak valid (gunakan YYYY-MM-DD).")

        close_at_dt = None
        if data.close_at:
            raw_ca = str(data.close_at).strip()
            for fmt in ("%Y-%m-%dT%H:%M", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%d"):
                try:
                    parsed = dt_cls.strptime(raw_ca, fmt)
                    if fmt == "%Y-%m-%d":
                        parsed = parsed.replace(hour=23, minute=59, second=59)
                    close_at_dt = parsed
                    break
                except ValueError:
                    continue
            if close_at_dt is None:
                raise ValueError("Format tanggal tutup form tidak valid.")

        actor_id = (user_payload.get("sub") or user_payload.get("user_id")) if user_payload else None
        row = (
            db.query(ExtracurricularAttendanceSessionModel)
            .filter(
                ExtracurricularAttendanceSessionModel.id_extracurricular == id_extracurricular,
                ExtracurricularAttendanceSessionModel.meeting_date == target_date,
            )
            .first()
        )
        if row:
            row.is_open = bool(data.is_open)
            row.close_at = close_at_dt
            row.meeting_number = data.meeting_number
            row.updated_by = actor_id
        else:
            row = ExtracurricularAttendanceSessionModel(
                id_extracurricular=id_extracurricular,
                meeting_date=target_date,
                meeting_number=data.meeting_number,
                is_open=bool(data.is_open),
                close_at=close_at_dt,
                updated_by=actor_id,
            )
            db.add(row)
        db.commit()
        db.refresh(row)
        eval_res = self._evaluate_session_open(row)
        return {
            "id_extracurricular": id_extracurricular,
            "meeting_date": data.meeting_date,
            **eval_res,
        }

    def save_attendance_batch(
        self,
        db: Session,
        id_extracurricular: str,
        data: Any,
        user_payload: Dict[str, Any],
    ) -> Dict[str, Any]:
        """Simpan atau perbarui kehadiran peserta ekstrakurikuler secara batch."""
        from datetime import datetime as dt_cls
        from domains.extracurricular.extracurricular_model import (
            ExtracurricularAttendanceModel,
            ExtracurricularAttendanceSessionModel,
        )

        self._assert_coach_or_curriculum(db, id_extracurricular, user_payload)
        extra = self.repo.find_by_id(db, id_extracurricular)
        if not extra:
            raise ValueError("Ekstrakurikuler tidak ditemukan.")

        target_date = dt_cls.strptime(data.meeting_date, "%Y-%m-%d").date()
        actor_id = (user_payload.get("sub") or user_payload.get("user_id")) if user_payload else None

        ses_row = (
            db.query(ExtracurricularAttendanceSessionModel)
            .filter(
                ExtracurricularAttendanceSessionModel.id_extracurricular == id_extracurricular,
                ExtracurricularAttendanceSessionModel.meeting_date == target_date,
            )
            .first()
        )
        ses_eval = self._evaluate_session_open(ses_row)
        if not ses_eval["is_open"]:
            raise ValueError(
                ses_eval["closed_reason"]
                or "Form kehadiran pertemuan ini sedang ditutup. Buka form terlebih dahulu untuk mencatat kehadiran."
            )

        if getattr(data, "agenda", None) is not None and ses_row:
            ses_row.agenda = data.agenda
            ses_row.meeting_number = data.meeting_number
            ses_row.updated_by = actor_id

        saved = 0
        for item in data.attendances:
            st_norm = (item.status or "HADIR").strip().upper()
            if st_norm not in ("HADIR", "SAKIT", "IZIN", "ALPA"):
                st_norm = "HADIR"
            existing = (
                db.query(ExtracurricularAttendanceModel)
                .filter(
                    ExtracurricularAttendanceModel.id_extracurricular == id_extracurricular,
                    ExtracurricularAttendanceModel.id_student == item.id_student,
                    ExtracurricularAttendanceModel.meeting_date == target_date,
                )
                .first()
            )
            if existing:
                existing.status = st_norm
                existing.notes = item.notes
                existing.meeting_number = data.meeting_number
                if data.day:
                    existing.day = data.day
                if data.time_range:
                    existing.time_range = data.time_range
                existing.verified_by = actor_id
            else:
                db.add(
                    ExtracurricularAttendanceModel(
                        id_extracurricular=id_extracurricular,
                        id_student=item.id_student,
                        id_school_information=extra.id_school_information,
                        meeting_number=data.meeting_number,
                        meeting_date=target_date,
                        day=data.day,
                        time_range=data.time_range,
                        status=st_norm,
                        notes=item.notes,
                        verification_method="MANUAL",
                        verified_by=actor_id,
                    )
                )
            saved += 1

        db.commit()
        return {"saved": saved, "meeting_date": data.meeting_date}

    def scan_attendance(
        self,
        db: Session,
        id_extracurricular: str,
        data: Any,
        user_payload: Dict[str, Any],
    ) -> Dict[str, Any]:
        """Catat kehadiran peserta ekstrakurikuler via Barcode, Anti-Fake Face, dan Lokasi GPS."""
        import json as _json
        import base64
        import tempfile
        import os
        from datetime import datetime as dt_cls
        from domains.extracurricular.extracurricular_model import (
            ExtracurricularAttendanceModel,
            ExtracurricularAttendanceSessionModel,
        )
        from domains.attendance.attendance_service import AttendanceService
        from domains.student.student_model import StudentModel

        is_student = self._is_student(user_payload)
        if not is_student:
            self._assert_coach_or_curriculum(db, id_extracurricular, user_payload)

        extra = self.repo.find_by_id(db, id_extracurricular)
        if not extra:
            raise ValueError("Ekstrakurikuler tidak ditemukan.")

        target_date = dt_cls.strptime(data.meeting_date, "%Y-%m-%d").date()

        session_row = (
            db.query(ExtracurricularAttendanceSessionModel)
            .filter(
                ExtracurricularAttendanceSessionModel.id_extracurricular == id_extracurricular,
                ExtracurricularAttendanceSessionModel.meeting_date == target_date,
            )
            .first()
        )
        ses_eval = self._evaluate_session_open(session_row)
        if not ses_eval["is_open"]:
            raise ValueError(ses_eval["closed_reason"] or "Form kehadiran pertemuan ini sedang ditutup.")
        att_svc = AttendanceService()
        settings = att_svc.get_user_settings(db, user_payload)

        use_face = (
            data.use_face_verification
            if data.use_face_verification is not None
            else bool(settings.get("use_face_verification"))
        )
        use_geo = (
            data.use_geolocation
            if data.use_geolocation is not None
            else bool(settings.get("use_geolocation"))
        )

        # 1. Validasi Lokasi GPS jika aktif
        if use_geo:
            if data.latitude is None or data.longitude is None:
                raise ValueError("Lokasi GPS wajib diaktifkan untuk verifikasi kehadiran.")
            s_lat = settings.get("school_latitude")
            s_lng = settings.get("school_longitude")
            max_rad = float(settings.get("max_radius_meters") or 200)
            if s_lat is not None and s_lng is not None:
                dist = att_svc._haversine_meters(float(s_lat), float(s_lng), float(data.latitude), float(data.longitude))
                if dist > max_rad:
                    raise ValueError(
                        f"Lokasi berada di luar radius yang diizinkan ({int(dist)}m > {int(max_rad)}m)."
                    )

        # 2. Cari siswa peserta (self-scan siswa vs scan NIS/NISN oleh pembina)
        active_parts = [p for p in (extra.participants or []) if p.status == "aktif" and p.student]
        matched_student = None

        if is_student:
            uid = (user_payload.get("sub") or user_payload.get("user_id")) if user_payload else None
            if not uid:
                raise PermissionError("Akun siswa tidak teridentifikasi.")
            student_row = db.query(StudentModel).filter(StudentModel.user_id == uid).first()
            if not student_row:
                raise ValueError("Profil siswa tidak ditemukan untuk akun ini.")

            raw_code = (data.barcode or "").strip()
            if raw_code.startswith("{"):
                try:
                    obj = _json.loads(raw_code)
                    qr_extra_id = obj.get("id_extracurricular")
                    if qr_extra_id and str(qr_extra_id) != str(id_extracurricular):
                        raise ValueError("QR Code bukan untuk ekstrakurikuler yang dipilih.")
                except ValueError:
                    raise
                except Exception:
                    pass

            for p in active_parts:
                if p.student and str(p.student.id) == str(student_row.id):
                    matched_student = p.student
                    break
            if not matched_student:
                raise ValueError("Anda tidak terdaftar sebagai peserta aktif ekstrakurikuler ini.")
        else:
            raw_code = (data.barcode or "").strip()
            if not raw_code:
                raise ValueError("Kode barcode / NIS / NISN wajib diisi.")
            parsed_code = raw_code
            if raw_code.startswith("{"):
                try:
                    obj = _json.loads(raw_code)
                    parsed_code = str(obj.get("nis") or obj.get("nisn") or obj.get("id_student") or raw_code).strip()
                except Exception:
                    pass

            for p in active_parts:
                st = p.student
                if parsed_code in (str(st.nis or ""), str(st.nisn or ""), str(st.id or "")):
                    matched_student = st
                    break

            if not matched_student:
                raise ValueError(f"Siswa dengan kode '{parsed_code}' tidak terdaftar sebagai peserta aktif ekstrakurikuler ini.")

        # 3. Verifikasi Wajah Asli (Anti-Spoofing) jika aktif
        method_parts = ["BARCODE"]
        if use_face:
            if not data.face_image_base64:
                raise ValueError("Foto wajah wajib diambil untuk verifikasi anti-spoofing.")
            try:
                from deepface import DeepFace
                b64_data = data.face_image_base64.split(",")[-1]
                img_bytes = base64.b64decode(b64_data)
                with tempfile.NamedTemporaryFile(suffix=".jpg", delete=False) as tmp:
                    tmp.write(img_bytes)
                    tmp_path = tmp.name
                try:
                    face_check = att_svc._extract_main_face_with_spoof(DeepFace, tmp_path)
                    if not face_check:
                        raise ValueError("Wajah tidak terdeteksi pada kamera. Pastikan wajah terlihat jelas.")
                    if face_check.get("is_real") is False:
                        raise ValueError("Deteksi muka palsu: Wajah terindikasi bukan wajah asli (foto/layar).")
                    if att_svc._detect_screen_bezel_spoof(tmp_path, face_check.get("facial_area") or {}):
                        raise ValueError("Deteksi muka palsu: Terindikasi wajah berasal dari layar perangkat.")
                finally:
                    if os.path.exists(tmp_path):
                        os.remove(tmp_path)
            except ValueError:
                raise
            except Exception as ex:
                raise ValueError(f"Gagal memverifikasi wajah: {str(ex)}")
            method_parts.append("FACE")

        if use_geo:
            method_parts.append("GPS")

        verification_method = "_".join(method_parts)
        actor_id = (user_payload.get("sub") or user_payload.get("user_id")) if user_payload else None
        full_name = f"{matched_student.first_name} {matched_student.last_name or ''}".strip()

        existing = (
            db.query(ExtracurricularAttendanceModel)
            .filter(
                ExtracurricularAttendanceModel.id_extracurricular == id_extracurricular,
                ExtracurricularAttendanceModel.id_student == matched_student.id,
                ExtracurricularAttendanceModel.meeting_date == target_date,
            )
            .first()
        )
        if existing:
            existing.status = "HADIR"
            existing.verification_method = verification_method
            existing.verified_by = actor_id
        else:
            db.add(
                ExtracurricularAttendanceModel(
                    id_extracurricular=id_extracurricular,
                    id_student=matched_student.id,
                    id_school_information=extra.id_school_information,
                    meeting_number=data.meeting_number,
                    meeting_date=target_date,
                    day=data.day,
                    time_range=data.time_range,
                    status="HADIR",
                    notes=f"Scan {verification_method}",
                    verification_method=verification_method,
                    verified_by=actor_id,
                )
            )
        db.commit()

        return {
            "id_student": matched_student.id,
            "student_name": full_name,
            "nis": matched_student.nis,
            "status": "HADIR",
            "verification_method": verification_method,
            "message": f"{full_name} ({matched_student.nis}) berhasil dicatat HADIR ({verification_method}).",
        }

    def get_my_attendance(
        self,
        db: Session,
        user_payload: Dict[str, Any],
    ) -> Dict[str, Any]:
        """Matriks & daftar kehadiran ekstrakurikuler per pertemuan untuk siswa yang login."""
        from domains.extracurricular.extracurricular_model import (
            ExtracurricularAttendanceModel,
            ExtracurricularAttendanceSessionModel,
            ExtracurricularModel,
            ExtracurricularParticipantModel,
        )
        from domains.student.student_model import StudentModel

        uid = (user_payload.get("sub") or user_payload.get("user_id")) if user_payload else None
        if not uid:
            raise PermissionError("Akun siswa tidak teridentifikasi.")
        student_row = db.query(StudentModel).filter(StudentModel.user_id == uid).first()
        if not student_row:
            return {"matrix": [], "records": []}

        # Semua ekstrakurikuler aktif yang diikuti siswa
        parts = (
            db.query(ExtracurricularParticipantModel)
            .filter(
                ExtracurricularParticipantModel.id_student == student_row.id,
                ExtracurricularParticipantModel.status == "aktif",
            )
            .all()
        )
        enrolled_ids = [p.id_extracurricular for p in parts]

        rows = (
            db.query(ExtracurricularAttendanceModel)
            .filter(ExtracurricularAttendanceModel.id_student == student_row.id)
            .order_by(ExtracurricularAttendanceModel.meeting_date.desc())
            .all()
        )

        ekstra_ids = list(set(enrolled_ids) | {r.id_extracurricular for r in rows})
        if not ekstra_ids:
            return {"matrix": [], "records": []}

        ekstras = (
            db.query(ExtracurricularModel)
            .filter(ExtracurricularModel.id_extracurricular.in_(ekstra_ids))
            .all()
        )
        ekstra_map = {e.id_extracurricular: e for e in ekstras}

        sessions = (
            db.query(ExtracurricularAttendanceSessionModel)
            .filter(ExtracurricularAttendanceSessionModel.id_extracurricular.in_(ekstra_ids))
            .all()
        )
        ses_map = {
            (s.id_extracurricular, s.meeting_date.isoformat() if s.meeting_date else ""): s
            for s in sessions
        }

        att_by_extra_date: Dict[tuple, ExtracurricularAttendanceModel] = {}
        for r in rows:
            d_str = r.meeting_date.isoformat() if r.meeting_date else ""
            att_by_extra_date[(r.id_extracurricular, d_str)] = r

        matrix: List[Dict[str, Any]] = []
        for ex_id in ekstra_ids:
            ex = ekstra_map.get(ex_id)
            if not ex:
                continue
            meetings_info = self._build_meetings_for_extra(db, ex)
            raw_meetings = meetings_info.get("meetings", [])
            slots = meetings_info.get("schedule_slots", [])
            jp_val = ", ".join(sorted({str(s.get("jp")) for s in slots if s.get("jp") and s.get("jp") != "-"})) or "-"

            coach_names = []
            for c in (ex.coaches or []):
                emp = getattr(c, "employee", None)
                if emp:
                    nm = f"{emp.first_name or ''} {emp.last_name or ''}".strip()
                    if nm:
                        coach_names.append(nm)

            meeting_cells: List[Dict[str, Any]] = []
            hadir_cnt = 0
            recorded_cnt = 0
            tidak_hadir_cnt = 0

            for m in raw_meetings:
                d_str = m.get("date", "")
                att = att_by_extra_date.get((ex_id, d_str))
                st = att.status if att else None
                if st:
                    recorded_cnt += 1
                    if st == "HADIR":
                        hadir_cnt += 1
                    else:
                        tidak_hadir_cnt += 1
                meeting_cells.append(
                    {
                        "pertemuan_ke": m.get("pertemuan_ke"),
                        "date": d_str,
                        "day": m.get("day"),
                        "time_range": m.get("time_range"),
                        "status": st,
                        "agenda": m.get("agenda") or "-",
                        "notes": att.notes if att else "",
                        "verification_method": att.verification_method if att else None,
                        "is_open": m.get("is_open", False),
                    }
                )

            pct = round((hadir_cnt / recorded_cnt) * 100, 1) if recorded_cnt > 0 else 0.0
            matrix.append(
                {
                    "id_extracurricular": ex_id,
                    "nama_ekstra": ex.nama_ekstra,
                    "coaches": ", ".join(coach_names) if coach_names else "-",
                    "jp": jp_val,
                    "total_meetings": len(meeting_cells),
                    "recorded_count": recorded_cnt,
                    "hadir_count": hadir_cnt,
                    "tidak_hadir_count": tidak_hadir_cnt,
                    "attendance_percentage": pct,
                    "meetings": meeting_cells,
                }
            )

        records: List[Dict[str, Any]] = []
        for r in rows:
            d_str = r.meeting_date.isoformat() if r.meeting_date else ""
            ex = ekstra_map.get(r.id_extracurricular)
            ses = ses_map.get((r.id_extracurricular, d_str))
            si = ex.school_information if ex and hasattr(ex, "school_information") else None
            records.append(
                {
                    "id_attendance": r.id_attendance,
                    "id_extracurricular": r.id_extracurricular,
                    "nama_ekstra": ex.nama_ekstra if ex else "-",
                    "periode": si.periode if si else "-",
                    "semester": ex.semester if ex else "-",
                    "meeting_number": r.meeting_number,
                    "meeting_date": d_str,
                    "day": r.day or "-",
                    "time_range": r.time_range or "-",
                    "status": r.status,
                    "notes": r.notes or "",
                    "verification_method": r.verification_method or "MANUAL",
                    "agenda": ses.agenda if ses and ses.agenda else "-",
                }
            )
        return {"matrix": matrix, "records": records}

    def export_buku_kemajuan_excel(
        self,
        db: Session,
        id_extracurricular: str,
        user_payload: Dict[str, Any],
    ):
        """Export Buku Kemajuan Ekstra dalam format Excel (.xlsx) sesuai format resmi sekolah."""
        from io import BytesIO
        from openpyxl import Workbook
        from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
        from openpyxl.utils import get_column_letter
        from domains.extracurricular.extracurricular_model import ExtracurricularAttendanceModel

        self._assert_coach_or_curriculum(db, id_extracurricular, user_payload)
        extra = self.repo.find_by_id(db, id_extracurricular)
        if not extra:
            raise ValueError("Ekstrakurikuler tidak ditemukan.")

        meetings_payload = self.get_attendance_meetings(db, id_extracurricular, user_payload)
        all_meetings = meetings_payload.get("meetings", [])

        att_rows = (
            db.query(ExtracurricularAttendanceModel)
            .filter(ExtracurricularAttendanceModel.id_extracurricular == id_extracurricular)
            .all()
        )
        att_by_date: Dict[str, List[ExtracurricularAttendanceModel]] = {}
        for a in att_rows:
            d_str = a.meeting_date.isoformat() if a.meeting_date else ""
            att_by_date.setdefault(d_str, []).append(a)

        active_parts = [p for p in (extra.participants or []) if p.status == "aktif" and p.student]
        class_set = set()
        for p in active_parts:
            st = p.student
            if hasattr(st, "classes") and st.classes:
                cls_obj = st.classes[0]
                c_name = (
                    getattr(cls_obj, "name", None)
                    or getattr(cls_obj, "nama_kelas", None)
                    or getattr(cls_obj, "kelas", None)
                )
                if c_name:
                    class_set.add(str(c_name))
        kelas_label = ", ".join(sorted(class_set)) if class_set else "-"

        coach_names = []
        for c in (extra.coaches or []):
            emp = getattr(c, "employee", None)
            if emp:
                nm = f"{emp.first_name or ''} {emp.last_name or ''}".strip()
                if nm:
                    coach_names.append(nm)
        pembina_label = ", ".join(coach_names) if coach_names else "-"

        si = getattr(extra, "school_information", None)
        periode_label = si.periode if si and getattr(si, "periode", None) else "-"

        # Pilih pertemuan yang sudah dicatat atau punya agenda; jika belum ada, tampilkan 5 pertemuan awal sebagai template
        export_meetings = [m for m in all_meetings if m.get("is_recorded") or m.get("agenda")]
        if not export_meetings:
            export_meetings = all_meetings[:5]

        wb = Workbook()
        ws = wb.active
        ws.title = "Buku Kemajuan Ekstra"

        thin = Side(border_style="thin", color="000000")
        border_all = Border(left=thin, right=thin, top=thin, bottom=thin)
        center_align = Alignment(horizontal="center", vertical="center", wrap_text=True)
        left_align = Alignment(horizontal="left", vertical="center", wrap_text=True)
        header_fill = PatternFill(start_color="E8EEF5", end_color="E8EEF5", fill_type="solid")

        # Title Header
        titles = [
            "BUKU KEMAJUAN EKSTRA",
            "KEGIATAN EKSTRAKULIKULER",
            "SMK XAVERIUS PALEMBANG",
            f"TAHUN PELAJARAN {periode_label} • {extra.nama_ekstra.upper()}",
        ]
        for idx, t in enumerate(titles, start=1):
            ws.merge_cells(start_row=idx, start_column=1, end_row=idx, end_column=10)
            cell = ws.cell(row=idx, column=1, value=t)
            cell.font = Font(bold=True, size=12 if idx <= 3 else 11)
            cell.alignment = center_align

        # Table Header (Rows 6 & 7)
        r_top, r_sub = 6, 7
        headers_single = [
            (1, "No"),
            (2, "Hari/Tanggal"),
            (3, "Materi Yang Diberikan"),
            (4, "Kelas"),
            (7, "Nama Siswa Yang Tidak Hadir"),
            (8, "Nama Pembina"),
            (9, "Tanda Tangan Pembina"),
            (10, "Petugas Piket"),
        ]
        for col_idx, label in headers_single:
            ws.merge_cells(start_row=r_top, start_column=col_idx, end_row=r_sub, end_column=col_idx)
            c = ws.cell(row=r_top, column=col_idx, value=label)
            c.font = Font(bold=True, size=10)
            c.alignment = center_align
            c.fill = header_fill

        ws.merge_cells(start_row=r_top, start_column=5, end_row=r_top, end_column=6)
        c_js = ws.cell(row=r_top, column=5, value="Jumlah Siswa")
        c_js.font = Font(bold=True, size=10)
        c_js.alignment = center_align
        c_js.fill = header_fill

        for sub_col, sub_lbl in [(5, "Hadir"), (6, "Tidak Hadir")]:
            cs = ws.cell(row=r_sub, column=sub_col, value=sub_lbl)
            cs.font = Font(bold=True, size=10)
            cs.alignment = center_align
            cs.fill = header_fill

        for rr in (r_top, r_sub):
            for cc in range(1, 11):
                ws.cell(row=rr, column=cc).border = border_all

        ws.row_dimensions[r_top].height = 22
        ws.row_dimensions[r_sub].height = 20

        # Data rows
        curr_row = 8
        for idx, m in enumerate(export_meetings, start=1):
            d_str = m.get("date", "")
            recs = att_by_date.get(d_str, [])
            hadir_cnt = sum(1 for r in recs if r.status == "HADIR")
            absent_recs = [r for r in recs if r.status in ("SAKIT", "IZIN", "ALPA")]
            tidak_hadir_cnt = len(absent_recs)

            absent_names = []
            for r in absent_recs:
                st = getattr(r, "student", None)
                st_name = f"{st.first_name} {st.last_name or ''}".strip() if st else r.id_student
                absent_names.append(f"{st_name} ({r.status[0]})")

            row_vals = [
                idx,
                f"{m.get('day', '')}, {d_str}",
                m.get("agenda") or "-",
                kelas_label,
                hadir_cnt if recs else "",
                tidak_hadir_cnt if recs else "",
                ", ".join(absent_names) if absent_names else ("-" if recs else ""),
                pembina_label,
                "",
                "",
            ]
            for col_i, val in enumerate(row_vals, start=1):
                cell = ws.cell(row=curr_row, column=col_i, value=val)
                cell.border = border_all
                cell.font = Font(size=10)
                cell.alignment = center_align if col_i in (1, 4, 5, 6) else left_align
            ws.row_dimensions[curr_row].height = 30
            curr_row += 1

        # Signature footer
        sig_row = curr_row + 2
        ws.merge_cells(start_row=sig_row, start_column=8, end_row=sig_row, end_column=10)
        ws.cell(row=sig_row, column=8, value="Palembang, .........................").alignment = left_align
        ws.merge_cells(start_row=sig_row + 1, start_column=8, end_row=sig_row + 1, end_column=10)
        ws.cell(row=sig_row + 1, column=8, value="Pendamping/Pembina").alignment = left_align
        ws.merge_cells(start_row=sig_row + 4, start_column=8, end_row=sig_row + 4, end_column=10)
        ws.cell(row=sig_row + 4, column=8, value=pembina_label if pembina_label != "-" else "_________________________").alignment = left_align

        col_widths = [5, 18, 30, 14, 9, 12, 28, 22, 20, 16]
        for idx, w in enumerate(col_widths, start=1):
            ws.column_dimensions[get_column_letter(idx)].width = w

        buf = BytesIO()
        wb.save(buf)
        buf.seek(0)
        safe_name = "".join(ch if ch.isalnum() or ch in ("-", "_") else "_" for ch in extra.nama_ekstra)
        return buf, f"Buku_Kemajuan_Ekstra_{safe_name}.xlsx"

    def export_grades_excel(
        self,
        db: Session,
        id_extracurricular: str,
        user_payload: Dict[str, Any],
    ):
        """Export Daftar Nilai Ekstrakurikuler dalam format Excel (.xlsx)."""
        from io import BytesIO
        from datetime import date as _date
        from openpyxl import Workbook
        from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
        from openpyxl.utils import get_column_letter

        self._assert_coach_or_curriculum(db, id_extracurricular, user_payload)
        extra = self.repo.find_by_id(db, id_extracurricular)
        if not extra:
            raise ValueError("Ekstrakurikuler tidak ditemukan.")

        parts = self.repo.find_participants(db, id_extracurricular)
        active_parts = [p for p in parts if p.status == "aktif" and p.student]

        # Ambil nama kelas tiap siswa via class_student_association
        student_ids = [p.id_student for p in active_parts]
        student_class_map: Dict[str, str] = {}
        if student_ids:
            cls_rows = (
                db.query(
                    class_student_association.c.id_student,
                    ClassModel.name,
                    ClassModel.kelas,
                    ClassModel.id_school_information,
                )
                .join(
                    ClassModel,
                    ClassModel.id_class == class_student_association.c.id_class,
                )
                .filter(class_student_association.c.id_student.in_(student_ids))
                .all()
            )
            # Prioritaskan kelas pada tahun ajaran yang sama dengan ekstra
            for sid, cname, ckelas, c_si in cls_rows:
                label = (cname or ckelas or "").strip()
                if not label:
                    continue
                if c_si == extra.id_school_information or sid not in student_class_map:
                    student_class_map[sid] = label

        # Urutkan berdasarkan kelas lalu nama siswa
        active_parts.sort(
            key=lambda p: (
                student_class_map.get(p.id_student, "").upper(),
                f"{p.student.first_name or ''} {p.student.last_name or ''}".strip().upper(),
            )
        )

        # Nama Guru Pendamping / Pembina
        coach_names = []
        for c in (extra.coaches or []):
            emp = getattr(c, "employee", None)
            if emp:
                nm = (
                    getattr(emp, "formatted_name", None)
                    or f"{emp.first_name or ''} {emp.last_name or ''}".strip()
                )
                if nm:
                    coach_names.append(nm)
        pembina_label = ", ".join(coach_names) if coach_names else "_________________________"

        BULAN_ID = [
            "",
            "Januari",
            "Februari",
            "Maret",
            "April",
            "Mei",
            "Juni",
            "Juli",
            "Agustus",
            "September",
            "Oktober",
            "November",
            "Desember",
        ]
        today = _date.today()
        tanggal_str = f"{today.day} {BULAN_ID[today.month]} {today.year}"

        wb = Workbook()
        ws = wb.active
        ws.title = "Daftar Nilai Ekstrakurikuler"

        thin = Side(border_style="thin", color="000000")
        border_all = Border(left=thin, right=thin, top=thin, bottom=thin)

        cyan_fill = PatternFill(start_color="00FFFF", end_color="00FFFF", fill_type="solid")
        gray_fill = PatternFill(start_color="C0C0C0", end_color="C0C0C0", fill_type="solid")
        yellow_fill = PatternFill(start_color="FFFF00", end_color="FFFF00", fill_type="solid")

        title_font = Font(name="Arial", bold=True, size=14)
        header_font = Font(name="Times New Roman", bold=True, size=11)
        num_font = Font(name="Times New Roman", italic=True, size=10)
        data_font = Font(name="Times New Roman", size=11)
        sig_font = Font(name="Arial", bold=True, size=11)

        center_align = Alignment(horizontal="center", vertical="center", wrap_text=True)
        left_align = Alignment(horizontal="left", vertical="center", wrap_text=True)

        # Row 1: Judul
        ws.merge_cells("A1:E1")
        title_cell = ws["A1"]
        title_cell.value = "DAFTAR NILAI EKSTRAKURIKULER"
        title_cell.font = title_font
        title_cell.alignment = Alignment(horizontal="center", vertical="center")
        ws.row_dimensions[1].height = 24
        ws.row_dimensions[2].height = 14

        # Rows 3-5: Header kolom (Cyan)
        headers = [
            (1, "NO"),
            (2, "NAMA SISWA"),
            (3, "KELAS"),
            (4, "NAMA EKSTRAKURIKULER"),
            (5, "Deskripsi Nilai Ekstrakurikuler"),
        ]
        for col_idx, label in headers:
            ws.merge_cells(start_row=3, start_column=col_idx, end_row=5, end_column=col_idx)
            c = ws.cell(row=3, column=col_idx, value=label)
            c.font = header_font
            c.alignment = center_align
            c.fill = cyan_fill
            for rr in range(3, 6):
                ws.cell(row=rr, column=col_idx).border = border_all
                ws.cell(row=rr, column=col_idx).fill = cyan_fill

        ws.row_dimensions[3].height = 16
        ws.row_dimensions[4].height = 16
        ws.row_dimensions[5].height = 16

        # Row 6: Nomor kolom 1..5 (Abu-abu, italic)
        for col_idx in range(1, 6):
            c = ws.cell(row=6, column=col_idx, value=col_idx)
            c.font = num_font
            c.alignment = center_align
            c.fill = gray_fill
            c.border = border_all
        ws.row_dimensions[6].height = 18

        # Row 7+: Data siswa (Kuning)
        curr_row = 7
        for idx, p in enumerate(active_parts, start=1):
            st = p.student
            stu_name = f"{st.first_name or ''} {st.last_name or ''}".strip() or "-"
            kelas_name = student_class_map.get(p.id_student, "-")
            grade = p.grades[0] if p.grades else None
            deskripsi = (grade.deskripsi if grade and grade.deskripsi else "-")

            row_vals = [
                idx,
                stu_name,
                kelas_name,
                extra.nama_ekstra,
                deskripsi,
            ]
            for col_i, val in enumerate(row_vals, start=1):
                cell = ws.cell(row=curr_row, column=col_i, value=val)
                cell.font = data_font
                cell.fill = yellow_fill
                cell.border = border_all
                cell.alignment = center_align if col_i in (1, 3, 4) else left_align

            est_lines = max(2, (len(deskripsi) // 58) + 1)
            ws.row_dimensions[curr_row].height = max(36, est_lines * 16)
            curr_row += 1

        if not active_parts:
            ws.merge_cells(start_row=curr_row, start_column=1, end_row=curr_row, end_column=5)
            empty_cell = ws.cell(row=curr_row, column=1, value="Belum ada data peserta aktif.")
            empty_cell.font = data_font
            empty_cell.alignment = center_align
            for cc in range(1, 6):
                ws.cell(row=curr_row, column=cc).border = border_all
            ws.row_dimensions[curr_row].height = 24
            curr_row += 1

        # Footer tanda tangan di kolom E
        sig_row = curr_row + 2
        c_date = ws.cell(row=sig_row, column=5, value=f"Palembang, {tanggal_str}")
        c_date.font = sig_font
        c_date.alignment = Alignment(horizontal="left", vertical="center")

        c_role = ws.cell(row=sig_row + 1, column=5, value="Guru Pendamping,")
        c_role.font = sig_font
        c_role.alignment = Alignment(horizontal="left", vertical="center")

        c_name = ws.cell(row=sig_row + 5, column=5, value=pembina_label)
        c_name.font = sig_font
        c_name.alignment = Alignment(horizontal="left", vertical="center")

        # Lebar kolom
        col_widths = [6, 28, 14, 26, 68]
        for idx, w in enumerate(col_widths, start=1):
            ws.column_dimensions[get_column_letter(idx)].width = w

        buf = BytesIO()
        wb.save(buf)
        buf.seek(0)
        safe_name = "".join(ch if ch.isalnum() or ch in ("-", "_") else "_" for ch in extra.nama_ekstra)
        return buf, f"Daftar_Nilai_Ekstrakurikuler_{safe_name}.xlsx"

    def _get_student_class_map(
        self,
        db: Session,
        student_ids: List[str],
        preferred_school_info_id: Optional[str] = None,
    ) -> Dict[str, str]:
        result: Dict[str, str] = {}
        if not student_ids:
            return result
        cls_rows = (
            db.query(
                class_student_association.c.id_student,
                ClassModel.name,
                ClassModel.kelas,
                ClassModel.id_school_information,
            )
            .join(
                ClassModel,
                ClassModel.id_class == class_student_association.c.id_class,
            )
            .filter(class_student_association.c.id_student.in_(student_ids))
            .all()
        )
        for sid, cname, ckelas, c_si in cls_rows:
            label = (cname or ckelas or "").strip()
            if not label:
                continue
            if (preferred_school_info_id and c_si == preferred_school_info_id) or sid not in result:
                result[sid] = label
        return result

    def export_buku_kemajuan_pdf(
        self,
        db: Session,
        id_extracurricular: str,
        user_payload: Dict[str, Any],
    ):
        """Export Buku Kemajuan Ekstra dalam format PDF A4 Landscape."""
        from io import BytesIO
        from domains.extracurricular.extracurricular_model import ExtracurricularAttendanceModel
        from domains.extracurricular.extracurricular_pdf_exporter import (
            generate_buku_kemajuan_pdf_bytes,
        )

        self._assert_coach_or_curriculum(db, id_extracurricular, user_payload)
        extra = self.repo.find_by_id(db, id_extracurricular)
        if not extra:
            raise ValueError("Ekstrakurikuler tidak ditemukan.")

        meetings_payload = self.get_attendance_meetings(db, id_extracurricular, user_payload)
        all_meetings = meetings_payload.get("meetings", [])

        att_rows = (
            db.query(ExtracurricularAttendanceModel)
            .filter(ExtracurricularAttendanceModel.id_extracurricular == id_extracurricular)
            .all()
        )
        att_by_date: Dict[str, List[ExtracurricularAttendanceModel]] = {}
        for a in att_rows:
            d_str = a.meeting_date.isoformat() if a.meeting_date else ""
            att_by_date.setdefault(d_str, []).append(a)

        active_parts = [p for p in (extra.participants or []) if p.status == "aktif" and p.student]
        class_map = self._get_student_class_map(
            db, [p.id_student for p in active_parts], extra.id_school_information
        )
        kelas_label = ", ".join(sorted(set(class_map.values()))) if class_map else "-"

        coach_names = []
        for c in (extra.coaches or []):
            emp = getattr(c, "employee", None)
            if emp:
                nm = (
                    getattr(emp, "formatted_name", None)
                    or f"{emp.first_name or ''} {emp.last_name or ''}".strip()
                )
                if nm:
                    coach_names.append(nm)
        pembina_label = ", ".join(coach_names) if coach_names else "-"

        si = getattr(extra, "school_information", None)
        periode_label = si.periode if si and getattr(si, "periode", None) else "-"

        export_meetings = [m for m in all_meetings if m.get("is_recorded") or m.get("agenda")]
        pdf_rows: List[Dict[str, Any]] = []
        for idx, m in enumerate(export_meetings, start=1):
            d_str = m.get("date", "")
            recs = att_by_date.get(d_str, [])
            hadir_cnt = sum(1 for r in recs if r.status == "HADIR")
            absent_recs = [r for r in recs if r.status in ("SAKIT", "IZIN", "ALPA")]
            tidak_hadir_cnt = len(absent_recs)

            absent_names = []
            for r in absent_recs:
                st = getattr(r, "student", None)
                st_name = f"{st.first_name} {st.last_name or ''}".strip() if st else r.id_student
                absent_names.append(f"{st_name} ({r.status[0]})")

            pdf_rows.append(
                {
                    "no": idx,
                    "hari_tanggal": f"{m.get('day', '')}, {d_str}".strip(", "),
                    "materi": m.get("agenda") or "-",
                    "kelas": kelas_label,
                    "hadir": str(hadir_cnt) if recs else "",
                    "tidak_hadir": str(tidak_hadir_cnt) if recs else "",
                    "siswa_tidak_hadir": ", ".join(absent_names) if absent_names else ("-" if recs else ""),
                    "pembina": pembina_label,
                }
            )

        pdf_bytes = generate_buku_kemajuan_pdf_bytes(
            nama_ekstra=extra.nama_ekstra,
            periode=periode_label,
            pembina_label=pembina_label,
            rows=pdf_rows,
        )
        safe_name = "".join(ch if ch.isalnum() or ch in ("-", "_") else "_" for ch in extra.nama_ekstra)
        return BytesIO(pdf_bytes), f"Buku_Kemajuan_Ekstra_{safe_name}.pdf"

    def export_kehadiran_pdf(
        self,
        db: Session,
        id_extracurricular: str,
        user_payload: Dict[str, Any],
    ):
        """Export Daftar Kehadiran Ekstrakurikuler dalam format PDF A4 Landscape."""
        from io import BytesIO
        from datetime import datetime as _dt
        from domains.extracurricular.extracurricular_model import ExtracurricularAttendanceModel
        from domains.extracurricular.extracurricular_pdf_exporter import (
            generate_kehadiran_ekstra_pdf_bytes,
        )

        self._assert_coach_or_curriculum(db, id_extracurricular, user_payload)
        extra = self.repo.find_by_id(db, id_extracurricular)
        if not extra:
            raise ValueError("Ekstrakurikuler tidak ditemukan.")

        meetings_payload = self.get_attendance_meetings(db, id_extracurricular, user_payload)
        all_meetings = meetings_payload.get("meetings", [])

        att_rows = (
            db.query(ExtracurricularAttendanceModel)
            .filter(ExtracurricularAttendanceModel.id_extracurricular == id_extracurricular)
            .all()
        )
        # Map (id_student, date_str) -> kode status (H/S/I/A)
        status_code_map = {"HADIR": "H", "SAKIT": "S", "IZIN": "I", "ALPA": "A"}
        att_map: Dict[str, Dict[str, str]] = {}
        recorded_dates = set()
        for a in att_rows:
            d_str = a.meeting_date.isoformat() if a.meeting_date else ""
            if not d_str:
                continue
            recorded_dates.add(d_str)
            att_map.setdefault(a.id_student, {})[d_str] = status_code_map.get(
                (a.status or "").upper(), (a.status or "")[:1].upper()
            )

        # Kumpulkan kolom tanggal: semua pertemuan terjadwal (atau tanggal tercatat)
        meeting_dates: List[str] = []
        seen_d = set()
        for m in all_meetings:
            d_str = m.get("date", "")
            if d_str and d_str not in seen_d:
                seen_d.add(d_str)
                meeting_dates.append(d_str)
        for d_str in sorted(recorded_dates):
            if d_str not in seen_d:
                seen_d.add(d_str)
                meeting_dates.append(d_str)
        meeting_dates.sort()

        date_columns: List[Dict[str, str]] = []
        for d_str in meeting_dates:
            try:
                dt_obj = _dt.strptime(d_str, "%Y-%m-%d")
                lbl = dt_obj.strftime("%d/%m")
            except Exception:
                lbl = d_str
            date_columns.append({"date": d_str, "label": lbl})

        parts = self.repo.find_participants(db, id_extracurricular)
        active_parts = [p for p in parts if p.status == "aktif" and p.student]
        class_map = self._get_student_class_map(
            db, [p.id_student for p in active_parts], extra.id_school_information
        )
        active_parts.sort(
            key=lambda p: (
                class_map.get(p.id_student, "").upper(),
                f"{p.student.first_name or ''} {p.student.last_name or ''}".strip().upper(),
            )
        )

        students_rows: List[Dict[str, Any]] = []
        for idx, p in enumerate(active_parts, start=1):
            st = p.student
            stu_name = f"{st.first_name or ''} {st.last_name or ''}".strip() or "-"
            students_rows.append(
                {
                    "no": idx,
                    "name": stu_name,
                    "kelas": class_map.get(p.id_student, "-"),
                    "attendance": att_map.get(p.id_student, {}),
                }
            )

        coach_names = []
        for c in (extra.coaches or []):
            emp = getattr(c, "employee", None)
            if emp:
                nm = (
                    getattr(emp, "formatted_name", None)
                    or f"{emp.first_name or ''} {emp.last_name or ''}".strip()
                )
                if nm:
                    coach_names.append(nm)
        pembina_label = ", ".join(coach_names) if coach_names else "-"

        si = getattr(extra, "school_information", None)
        periode_label = si.periode if si and getattr(si, "periode", None) else "-"

        pdf_bytes = generate_kehadiran_ekstra_pdf_bytes(
            nama_ekstra=extra.nama_ekstra,
            periode=periode_label,
            semester=extra.semester or "",
            pembina_label=pembina_label,
            date_columns=date_columns,
            students=students_rows,
        )
        safe_name = "".join(ch if ch.isalnum() or ch in ("-", "_") else "_" for ch in extra.nama_ekstra)
        return BytesIO(pdf_bytes), f"Kehadiran_Ekstrakurikuler_{safe_name}.pdf"
