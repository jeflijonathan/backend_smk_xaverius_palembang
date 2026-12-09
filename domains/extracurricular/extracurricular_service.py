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
