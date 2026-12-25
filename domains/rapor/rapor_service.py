import json
from typing import Any, Dict, List, Optional
from sqlalchemy.orm import Session, joinedload
from sqlalchemy import or_
from domains.classes.class_model import ClassModel, ClassDetailModel, class_student_association
from domains.student.student_model import StudentModel
from domains.subject.subject_model import SchoolSubjectModel
from domains.categorySubject.category_subject_model import CategorySubjectModel
from domains.learningObjective.learning_objective_model import (
    LearningObjectiveModel,
    StudentAcademicScoreModel,
    RaporSiswaModel,
    RaporDetailMapelModel,
)
from domains.dailyAttendance.daily_attendance_model import DailyStudentAttendanceModel
from domains.extracurricular.extracurricular_model import (
    ExtracurricularModel,
    ExtracurricularParticipantModel,
    ExtracurricularGradeModel,
)
from domains.schoolInformation.school_information_model import SchoolInformationModel
from domains.schedule.schedule_model import SchoolMatrixScheduleModel
from domains.employee.employee_model import EmployeeModel
from domains.rapor.rapor_model import RaporDecisionModel
from domains.rapor.dto.rapor_schema import RaporDecisionSaveDTO


MANAGER_ROLES = {"kurikulum", "waka_kurikulum", "kepala_sekolah", "admin", "superadmin"}


def _clean_tp_phrase(tp_name: str) -> str:
    txt = (tp_name or "").strip().rstrip(".")
    if txt:
        txt = txt[0].lower() + txt[1:]
    return txt


def build_kelebihan_text(tp_name: str, score: float) -> str:
    phrase = _clean_tp_phrase(tp_name)
    if score > 90:
        return f"Menunjukkan pemahaman yang sangat baik dalam {phrase}."
    if score >= 81:
        return f"Menunjukkan pemahaman yang baik dalam {phrase}."
    return f"Menunjukkan pemahaman yang cukup baik dalam {phrase}."


def build_kekurangan_text(tp_name: str, score: float) -> str:
    phrase = _clean_tp_phrase(tp_name)
    if score >= 75:
        return f"Memerlukan pendampingan dalam {phrase}."
    return f"Memerlukan bantuan/intervensi khusus dalam {phrase}."


class RaporService:
    def _is_manager(self, payload: Dict[str, Any]) -> bool:
        active = str(payload.get("active_role") or "").lower().strip()
        if active:
            return active in MANAGER_ROLES
        roles = [str(r).lower().strip() for r in (payload.get("roles") or [])]
        return any(r in MANAGER_ROLES for r in roles)

    def _is_student(self, payload: Dict[str, Any]) -> bool:
        active = str(payload.get("active_role") or "").lower().strip()
        if active:
            return active in ("siswa", "student")
        roles = [str(r).lower().strip() for r in (payload.get("roles") or [])]
        return any(r in ("siswa", "student") for r in roles) and not any(
            r in MANAGER_ROLES for r in roles
        )

    def _get_student(self, db: Session, user_payload: Dict[str, Any]) -> Optional[StudentModel]:
        user_id = str(user_payload.get("sub") or user_payload.get("user_id") or "").strip()
        identifier = str(user_payload.get("identifier") or "").strip()
        conds = []
        if user_id:
            conds.append(StudentModel.user_id == user_id)
        if identifier:
            conds.append(StudentModel.nis == identifier)
        if not conds:
            return None
        return (
            db.query(StudentModel)
            .filter(or_(*conds), StudentModel.deleted_at.is_(None))
            .first()
        )

    def _get_employee(self, db: Session, user_id: str) -> Optional[EmployeeModel]:
        return (
            db.query(EmployeeModel)
            .filter(EmployeeModel.user_id == user_id, EmployeeModel.deleted_at.is_(None))
            .first()
        )

    def get_accessible_classes(
        self,
        db: Session,
        user_payload: Dict[str, Any],
        id_school_information: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        q = (
            db.query(ClassModel)
            .options(
                joinedload(ClassModel.class_guardian),
                joinedload(ClassModel.details).joinedload(ClassDetailModel.class_guardian),
                joinedload(ClassModel.students),
            )
            .filter(ClassModel.deleted_at.is_(None))
        )
        if id_school_information:
            q = q.filter(
                or_(
                    ClassModel.id_school_information == id_school_information,
                    ClassModel.details.any(
                        ClassDetailModel.id_school_information == id_school_information
                    ),
                )
            )
        classes = q.order_by(ClassModel.name.asc()).all()

        is_mgr = self._is_manager(user_payload)
        is_stu = self._is_student(user_payload)
        student_self = self._get_student(db, user_payload) if is_stu else None
        if is_stu:
            if not student_self:
                return []
            stu_q = (
                db.query(ClassModel)
                .options(
                    joinedload(ClassModel.class_guardian),
                    joinedload(ClassModel.details).joinedload(ClassDetailModel.class_guardian),
                )
                .join(
                    class_student_association,
                    ClassModel.id == class_student_association.c.id_class,
                )
                .filter(
                    class_student_association.c.id_student == student_self.id,
                    ClassModel.deleted_at.is_(None),
                )
            )
            if id_school_information:
                filtered_classes = stu_q.filter(
                    or_(
                        ClassModel.id_school_information == id_school_information,
                        ClassModel.details.any(
                            ClassDetailModel.id_school_information == id_school_information
                        ),
                    )
                ).order_by(ClassModel.name.asc()).all()
                classes = filtered_classes if filtered_classes else stu_q.order_by(ClassModel.name.asc()).all()
            else:
                classes = stu_q.order_by(ClassModel.name.asc()).all()

        emp = None if (is_mgr or is_stu) else self._get_employee(db, str(user_payload.get("sub") or ""))

        result = []
        for cls in classes:
            detail = None
            if id_school_information:
                detail = next(
                    (d for d in (cls.details or []) if d.id_school_information == id_school_information),
                    None,
                )
            guardian = (detail.class_guardian if detail and detail.class_guardian else None) or cls.class_guardian

            if not is_stu:
                if not guardian:
                    continue
                if not is_mgr:
                    if not emp or guardian.id != emp.id:
                        continue

            guardian_name = (
                (
                    getattr(guardian, "formatted_name", None)
                    or f"{guardian.first_name} {guardian.last_name or ''}".strip()
                )
                if guardian
                else "-"
            )
            students_list = [
                {
                    "id": s.id,
                    "nis": s.nis,
                    "nisn": getattr(s, "nisn", None),
                    "nama": f"{s.first_name} {s.last_name or ''}".strip(),
                }
                for s in (cls.students or [])
                if s.deleted_at is None and (not is_stu or (student_self and s.id == student_self.id))
            ]
            students_list.sort(key=lambda x: x["nama"])
            result.append(
                {
                    "id_class": cls.id_class,
                    "name": cls.name,
                    "kelas": cls.kelas,
                    "wali_kelas_name": guardian_name,
                    "wali_kelas_id": guardian.id if guardian else None,
                    "students": students_list,
                }
            )
        return result

    def get_student_report(
        self,
        db: Session,
        id_school_information: str,
        id_class: str,
        id_student: str,
        semester: str,
        user_payload: Dict[str, Any],
    ) -> Dict[str, Any]:
        sem = "genap" if str(semester).lower().strip() == "genap" else "ganjil"

        accessible = self.get_accessible_classes(db, user_payload, id_school_information)
        cls_info = next((c for c in accessible if c["id_class"] == id_class), None)
        if not cls_info:
            raise PermissionError("Anda tidak memiliki akses ke kelas ini.")

        student = db.query(StudentModel).filter(StudentModel.id == id_student).first()
        if not student:
            raise ValueError("Data siswa tidak ditemukan.")
        if not any(s["id"] == id_student for s in (cls_info.get("students") or [])):
            raise ValueError("Siswa tidak terdaftar pada kelas yang dipilih.")

        school_info = (
            db.query(SchoolInformationModel)
            .filter(SchoolInformationModel.id_school_information == id_school_information)
            .first()
        )
        school_name = (school_info.name_school if school_info else None) or "SMK Xaverius Palembang"
        school_address = (
            getattr(school_info, "address", None)
            or "Jl. Betawi Raya No 1707 Sematang Borang, Kota Palembang"
        )
        periode = (school_info.periode if school_info else None) or "2026/2027"

        cls_obj = db.query(ClassModel).filter(ClassModel.id_class == id_class).first()
        tingkat = str(cls_obj.kelas or "").strip() if cls_obj else ""
        fase = "E" if tingkat in ("10", "X") else ("F" if tingkat in ("11", "XI", "12", "XII") else "-")
        class_student_ids = [s["id"] for s in cls_info["students"]] or [id_student]

        # Collect subjects registered in the schedule matrix for this class & semester
        scheduled_subject_ids = set()
        scheduled_subject_names = set()
        matrix_rec = (
            db.query(SchoolMatrixScheduleModel)
            .filter(SchoolMatrixScheduleModel.id_school_information == id_school_information)
            .first()
        )
        if matrix_rec:
            matrix_rows = []
            if sem == "genap" and matrix_rec.approval_data:
                try:
                    app_data = (
                        json.loads(matrix_rec.approval_data)
                        if isinstance(matrix_rec.approval_data, str)
                        else matrix_rec.approval_data
                    )
                    genap_rows = ((app_data or {}).get("semesterSchedules") or {}).get("Genap")
                    if isinstance(genap_rows, list) and len(genap_rows) > 0:
                        matrix_rows = genap_rows
                except Exception:
                    matrix_rows = []
            if not matrix_rows and matrix_rec.matrix_data:
                try:
                    matrix_rows = (
                        json.loads(matrix_rec.matrix_data)
                        if isinstance(matrix_rec.matrix_data, str)
                        else matrix_rec.matrix_data
                    ) or []
                except Exception:
                    matrix_rows = []

            target_cls_name = cls_info["name"]
            for mrow in matrix_rows:
                if mrow.get("specialActivity"):
                    continue
                cell = (mrow.get("classCells") or {}).get(target_cls_name)
                if not cell or cell.get("teacherCode") is None:
                    continue
                if cell.get("subjectId"):
                    scheduled_subject_ids.add(str(cell["subjectId"]))
                if cell.get("subjectName"):
                    scheduled_subject_names.add(str(cell["subjectName"]).strip().lower())

        all_subjs = (
            db.query(SchoolSubjectModel)
            .options(joinedload(SchoolSubjectModel.category))
            .filter(SchoolSubjectModel.deleted_at.is_(None))
            .order_by(SchoolSubjectModel.name.asc())
            .all()
        )
        subjects = [
            s
            for s in all_subjs
            if s.id_subject in scheduled_subject_ids
            or (s.name or "").strip().lower() in scheduled_subject_names
        ]

        # Preload RaporSiswaModel + RaporDetailMapelModel for all students in class
        rapor_details_by_stu_subj: Dict[tuple, RaporDetailMapelModel] = {}
        rapor_rows = (
            db.query(RaporSiswaModel, RaporDetailMapelModel)
            .join(RaporDetailMapelModel, RaporDetailMapelModel.rapor_id == RaporSiswaModel.id)
            .filter(
                RaporSiswaModel.periode_id == id_school_information,
                RaporSiswaModel.siswa_id.in_(class_student_ids),
                RaporSiswaModel.deleted_at.is_(None),
                RaporDetailMapelModel.deleted_at.is_(None),
            )
            .all()
        )
        for rp, det in rapor_rows:
            rapor_details_by_stu_subj[(rp.siswa_id, det.mapel_id)] = det

        # Preload TPs and scores for this class & school_info
        all_tps = (
            db.query(LearningObjectiveModel)
            .filter(
                LearningObjectiveModel.id_school_information == id_school_information,
                LearningObjectiveModel.deleted_at.is_(None),
                or_(
                    LearningObjectiveModel.id_class == id_class,
                    LearningObjectiveModel.id_class.is_(None),
                ),
            )
            .all()
        )
        tp_by_mapel: Dict[str, List[LearningObjectiveModel]] = {}
        for t in all_tps:
            tp_by_mapel.setdefault(t.id_mapel, []).append(t)

        all_scores = (
            db.query(StudentAcademicScoreModel)
            .filter(
                StudentAcademicScoreModel.id_class == id_class,
                StudentAcademicScoreModel.id_student.in_(class_student_ids),
                StudentAcademicScoreModel.deleted_at.is_(None),
            )
            .all()
        )
        # Map (id_student, id_tp) -> list of numeric scores
        scores_by_stu_tp: Dict[tuple, List[float]] = {}
        for sc in all_scores:
            if sc.score is not None:
                scores_by_stu_tp.setdefault((sc.id_student, sc.id_tp), []).append(float(sc.score))

        def _compute_student_subject_score(stu_id: str, subj_id: str) -> Optional[float]:
            tps_for_subj = tp_by_mapel.get(subj_id, [])
            tp_vals = []
            for t in tps_for_subj:
                vals = scores_by_stu_tp.get((stu_id, t.id), [])
                if vals:
                    tp_vals.append(sum(vals) / len(vals))
            tp_avg = (sum(tp_vals) / len(tp_vals)) if tp_vals else None

            det = rapor_details_by_stu_subj.get((stu_id, subj_id))
            components = []
            if tp_avg is not None:
                components.append(tp_avg)
            if det:
                if det.nilai_uts is not None:
                    components.append(float(det.nilai_uts))
                if sem == "ganjil" and det.semester_ganjil is not None:
                    components.append(float(det.semester_ganjil))
                elif sem == "genap" and det.semester_genap is not None:
                    components.append(float(det.semester_genap))
                if sem == "genap" and getattr(det, "nilai_uas", None) is not None:
                    components.append(float(det.nilai_uas))
            if components:
                return round(sum(components) / len(components))
            if det and det.nilai_akhir_mapel is not None:
                return round(float(det.nilai_akhir_mapel))
            return None

        all_categories = (
            db.query(CategorySubjectModel)
            .filter(CategorySubjectModel.deleted_at.is_(None), CategorySubjectModel.status == True)
            .order_by(CategorySubjectModel.name.asc())
            .all()
        )
        # Urutkan agar UMUM -> KEJURUAN -> PILIHAN -> lainnya
        priority_order = {"umum": 0, "kejuruan": 1, "pilihan": 2}
        all_categories.sort(key=lambda c: (priority_order.get((c.name or "").strip().lower(), 99), (c.name or "").lower()))

        subjects_by_cat: Dict[str, List[Dict[str, Any]]] = {c.id_category_subject: [] for c in all_categories}
        other_subjects: List[Dict[str, Any]] = []
        below_avg_count = 0

        for subj in subjects:
            stu_final = _compute_student_subject_score(id_student, subj.id_subject)
            class_vals = [
                v
                for sid in class_student_ids
                for v in [_compute_student_subject_score(sid, subj.id_subject)]
                if v is not None
            ]
            class_avg = round(sum(class_vals) / len(class_vals), 1) if class_vals else None
            if stu_final is not None and class_avg is not None and stu_final < class_avg:
                below_avg_count += 1

            # TP highest & lowest for Kelebihan & Kekurangan
            tps_for_subj = tp_by_mapel.get(subj.id_subject, [])
            scored_tps: List[tuple] = []
            for t in tps_for_subj:
                vals = scores_by_stu_tp.get((id_student, t.id), [])
                if vals:
                    scored_tps.append((sum(vals) / len(vals), t.name))

            kelebihan = ""
            kekurangan = ""
            if scored_tps:
                scored_tps.sort(key=lambda x: x[0])
                min_score, min_tp = scored_tps[0]
                max_score, max_tp = scored_tps[-1]
                kelebihan = build_kelebihan_text(max_tp, max_score)
                if len(scored_tps) > 1 or min_score < 75:
                    kekurangan = build_kekurangan_text(min_tp, min_score)

            cat_name = (subj.category.name if subj.category else "") or "Umum"
            det = rapor_details_by_stu_subj.get((id_student, subj.id_subject))
            item = {
                "id_subject": subj.id_subject,
                "nama_mapel": subj.name,
                "kategori": cat_name,
                "nilai_uts": float(det.nilai_uts) if det and det.nilai_uts is not None else None,
                "nilai_uas": float(det.nilai_uas) if det and getattr(det, "nilai_uas", None) is not None else None,
                "sumatif_akhir": (
                    float(det.semester_ganjil)
                    if det and sem == "ganjil" and det.semester_ganjil is not None
                    else (float(det.semester_genap) if det and sem == "genap" and det.semester_genap is not None else None)
                ),
                "nilai_akhir": stu_final,
                "rata_rata_kelas": class_avg,
                "di_bawah_rata_rata": bool(stu_final is not None and class_avg is not None and stu_final < class_avg),
                "kelebihan": kelebihan,
                "kekurangan": kekurangan,
            }
            if subj.id_category_subject in subjects_by_cat:
                subjects_by_cat[subj.id_category_subject].append(item)
            else:
                other_subjects.append(item)

        subject_groups: List[Dict[str, Any]] = []
        for idx, cat in enumerate(all_categories):
            letter = chr(65 + idx)
            cat_label = (cat.name or "").strip().capitalize()
            subject_groups.append(
                {
                    "letter": letter,
                    "title": f"{letter}. Kelompok Mata Pelajaran {cat_label}",
                    "category_name": cat.name,
                    "subjects": subjects_by_cat.get(cat.id_category_subject, []),
                }
            )
        if other_subjects:
            letter = chr(65 + len(subject_groups))
            subject_groups.append(
                {
                    "letter": letter,
                    "title": f"{letter}. Kelompok Mata Pelajaran Lainnya",
                    "category_name": "Lainnya",
                    "subjects": other_subjects,
                }
            )

        # Ekstrakurikuler
        ekstra_rows = (
            db.query(ExtracurricularParticipantModel)
            .options(
                joinedload(ExtracurricularParticipantModel.extracurricular),
                joinedload(ExtracurricularParticipantModel.grades),
            )
            .filter(ExtracurricularParticipantModel.id_student == id_student)
            .all()
        )
        ekstras = []
        for p in ekstra_rows:
            ex = p.extracurricular
            if not ex:
                continue
            if ex.id_school_information != id_school_information or ex.semester != sem:
                continue
            grade = p.grades[0] if p.grades else None
            ekstras.append(
                {
                    "nama_ekstra": ex.nama_ekstra,
                    "keterangan": grade.deskripsi if grade else "Aktif mengikuti kegiatan ekstrakurikuler.",
                }
            )

        # Attendance from Buku Induk Kehadiran Harian Siswa (daily_student_attendances)
        att_rows = (
            db.query(DailyStudentAttendanceModel)
            .filter(
                DailyStudentAttendanceModel.id_student == id_student,
                DailyStudentAttendanceModel.id_school_information == id_school_information,
                DailyStudentAttendanceModel.id_class == id_class,
                DailyStudentAttendanceModel.deleted_at.is_(None),
                or_(
                    DailyStudentAttendanceModel.semester.ilike(f"%{sem}%"),
                    DailyStudentAttendanceModel.semester.is_(None),
                    DailyStudentAttendanceModel.semester == "",
                ),
            )
            .all()
        )
        hadir = sum(1 for a in att_rows if str(a.status).upper() == "HADIR")
        sakit = sum(1 for a in att_rows if str(a.status).upper() == "SAKIT")
        izin = sum(1 for a in att_rows if str(a.status).upper() == "IZIN")
        alpa = sum(1 for a in att_rows if str(a.status).upper() in ("ALPA", "ALPHA"))
        total_hari = len(att_rows)
        persen_hadir = round((hadir / total_hari) * 100, 1) if total_hari > 0 else 100.0

        absen_kurang = total_hari > 0 and persen_hadir < 95.0
        mapel_kurang = below_avg_count >= 4
        alasan = []
        if absen_kurang:
            alasan.append(f"Kehadiran di bawah 95% ({persen_hadir}%)")
        if mapel_kurang:
            alasan.append(f"{below_avg_count} mata pelajaran di bawah rata-rata (batas maks 3)")
        rekomendasi = "Tidak Lulus" if (absen_kurang or mapel_kurang) else "Lulus"

        saved_dec = (
            db.query(RaporDecisionModel)
            .filter(
                RaporDecisionModel.id_school_information == id_school_information,
                RaporDecisionModel.id_student == id_student,
                RaporDecisionModel.semester == sem,
            )
            .first()
        )

        return {
            "school_name": school_name,
            "school_address": school_address,
            "periode": periode,
            "semester": sem,
            "class_name": cls_info["name"],
            "fase": fase,
            "wali_kelas_name": cls_info["wali_kelas_name"],
            "student": {
                "id": student.id,
                "nis": student.nis,
                "nisn": getattr(student, "nisn", None),
                "nama": f"{student.first_name} {student.last_name or ''}".strip(),
            },
            "subject_groups": subject_groups,
            "extracurriculars": ekstras,
            "attendance": {
                "hadir": hadir,
                "sakit": sakit,
                "izin": izin,
                "alpa": alpa,
                "total_hari": total_hari,
                "persentase_kehadiran": persen_hadir,
            },
            "decision": {
                "rekomendasi": rekomendasi,
                "absen_kurang": absen_kurang,
                "mapel_bawah_rata_rata": below_avg_count,
                "mapel_kurang": mapel_kurang,
                "alasan": alasan,
                "keputusan_manual": saved_dec.keputusan_manual if saved_dec else None,
                "catatan_wali_kelas": saved_dec.catatan_wali_kelas if saved_dec else None,
                "google_drive_url": saved_dec.google_drive_url if saved_dec else None,
                "drive_notes": saved_dec.drive_notes if saved_dec else None,
                "updated_by": saved_dec.updated_by if saved_dec else None,
                "updated_at": str(saved_dec.updated_at) if saved_dec and saved_dec.updated_at else None,
            },
        }

    def save_decision(
        self,
        db: Session,
        data: RaporDecisionSaveDTO,
        user_payload: Dict[str, Any],
    ) -> Dict[str, Any]:
        rec = (
            db.query(RaporDecisionModel)
            .filter(
                RaporDecisionModel.id_school_information == data.id_school_information,
                RaporDecisionModel.id_student == data.id_student,
                RaporDecisionModel.semester == data.semester,
            )
            .first()
        )
        actor_name = str(user_payload.get("full_name") or user_payload.get("username") or "Wali Kelas")
        if rec:
            if data.id_class is not None:
                rec.id_class = data.id_class
            if data.keputusan_manual is not None:
                rec.keputusan_manual = data.keputusan_manual.strip() or None
            if data.catatan_wali_kelas is not None:
                rec.catatan_wali_kelas = data.catatan_wali_kelas.strip() or None
            if data.google_drive_url is not None:
                rec.google_drive_url = data.google_drive_url.strip() or None
            if data.drive_notes is not None:
                rec.drive_notes = data.drive_notes.strip() or None
            rec.updated_by = actor_name
        else:
            rec = RaporDecisionModel(
                id_school_information=data.id_school_information,
                id_class=data.id_class,
                id_student=data.id_student,
                semester=data.semester,
                keputusan_manual=data.keputusan_manual.strip() if data.keputusan_manual else None,
                catatan_wali_kelas=data.catatan_wali_kelas.strip() if data.catatan_wali_kelas else None,
                google_drive_url=data.google_drive_url.strip() if data.google_drive_url else None,
                drive_notes=data.drive_notes.strip() if data.drive_notes else None,
                updated_by=actor_name,
            )
            db.add(rec)
        db.commit()
        db.refresh(rec)
        return {
            "id": rec.id,
            "keputusan_manual": rec.keputusan_manual,
            "catatan_wali_kelas": rec.catatan_wali_kelas,
            "google_drive_url": rec.google_drive_url,
            "drive_notes": rec.drive_notes,
            "updated_by": rec.updated_by,
            "updated_at": str(rec.updated_at) if rec.updated_at else None,
        }

    def export_rapor_pdf(
        self,
        db: Session,
        id_school_information: str,
        id_class: str,
        id_student: str,
        semester: str,
        user_payload: Dict[str, Any],
    ) -> tuple:
        from domains.rapor.rapor_pdf_exporter import generate_rapor_pdf_bytes

        report = self.get_student_report(
            db, id_school_information, id_class, id_student, semester, user_payload
        )
        pdf_bytes = generate_rapor_pdf_bytes(report)
        safe_name = report["student"]["nama"].replace(" ", "_").replace("/", "-")
        safe_cls = report["class_name"].replace(" ", "_").replace("/", "-")
        filename = f"Rapor_{safe_name}_{safe_cls}_{report['semester']}.pdf"
        return pdf_bytes, filename

    @staticmethod
    def _grade_predicate(score: Optional[float]) -> str:
        if score is None:
            return "-"
        if score >= 90:
            return "A (Sangat Baik)"
        if score >= 80:
            return "B (Baik)"
        if score >= 75:
            return "C (Cukup)"
        return "D (Kurang)"

    def _is_parent(self, payload: Dict[str, Any]) -> bool:
        active = str(payload.get("active_role") or "").lower().strip()
        if active:
            return active in ("orang_tua", "parent")
        roles = [str(r).lower().strip() for r in (payload.get("roles") or [])]
        return any(r in ("orang_tua", "parent") for r in roles)

    def _get_student_class_map(
        self,
        db: Session,
        student_ids: List[str],
    ) -> Dict[str, ClassModel]:
        if not student_ids:
            return {}
        rows = (
            db.query(class_student_association.c.id_student, ClassModel)
            .join(ClassModel, ClassModel.id == class_student_association.c.id_class)
            .options(joinedload(ClassModel.major))
            .filter(
                class_student_association.c.id_student.in_(student_ids),
                ClassModel.deleted_at.is_(None),
            )
            .all()
        )
        cls_map: Dict[str, ClassModel] = {}
        for sid, cls_obj in rows:
            if sid not in cls_map:
                cls_map[sid] = cls_obj
        return cls_map

    def get_transcript_students(
        self,
        db: Session,
        user_payload: Dict[str, Any],
        id_school_information: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        if self._is_student(user_payload):
            st = self._get_student(db, user_payload)
            if not st:
                return []
            cls_map = self._get_student_class_map(db, [st.id])
            cls_obj = cls_map.get(st.id)
            return [{
                "id": st.id,
                "nis": st.nis or "-",
                "nisn": st.nisn or "-",
                "nama": f"{st.first_name} {st.last_name or ''}".strip(),
                "kelas": cls_obj.name if cls_obj else "-",
            }]

        if self._is_parent(user_payload):
            from domains.parent.parent_model import ParentModel

            uid = str(user_payload.get("sub") or user_payload.get("user_id") or "").strip()
            parent = (
                db.query(ParentModel)
                .options(joinedload(ParentModel.students))
                .filter(ParentModel.user_id == uid, ParentModel.deleted_at.is_(None))
                .first()
            )
            if not parent:
                return []
            active_students = [st for st in (parent.students or []) if st.deleted_at is None]
            cls_map = self._get_student_class_map(db, [st.id for st in active_students])
            return [
                {
                    "id": st.id,
                    "nis": st.nis or "-",
                    "nisn": st.nisn or "-",
                    "nama": f"{st.first_name} {st.last_name or ''}".strip(),
                    "kelas": cls_map[st.id].name if st.id in cls_map else "-",
                }
                for st in active_students
            ]

        q = (
            db.query(StudentModel)
            .filter(StudentModel.deleted_at.is_(None))
        )
        if not self._is_manager(user_payload):
            active = str(user_payload.get("active_role") or "").lower().strip()
            if active in ("wali_kelas", "walikelas"):
                uid = str(user_payload.get("sub") or user_payload.get("user_id") or "").strip()
                emp = self._get_employee(db, uid)
                if emp:
                    q = q.join(
                        class_student_association,
                        StudentModel.id == class_student_association.c.id_student,
                    ).join(
                        ClassModel,
                        ClassModel.id == class_student_association.c.id_class,
                    ).filter(
                        or_(
                            ClassModel.id_class_guardian == emp.id,
                            ClassModel.details.any(ClassDetailModel.id_class_guardian == emp.id),
                        )
                    )

        students = q.order_by(StudentModel.first_name.asc()).all()
        unique_students = []
        seen = set()
        for st in students:
            if st.id in seen:
                continue
            seen.add(st.id)
            unique_students.append(st)
        cls_map = self._get_student_class_map(db, [st.id for st in unique_students])
        return [
            {
                "id": st.id,
                "nis": st.nis or "-",
                "nisn": st.nisn or "-",
                "nama": f"{st.first_name} {st.last_name or ''}".strip(),
                "kelas": cls_map[st.id].name if st.id in cls_map else "-",
            }
            for st in unique_students
        ]

    def get_student_transcript(
        self,
        db: Session,
        user_payload: Dict[str, Any],
        id_student: Optional[str] = None,
        id_school_information: Optional[str] = None,
    ) -> Dict[str, Any]:
        from domains.internshipSupervisor.internship_supervisor_model import (
            InternshipGradeModel,
            InternshipRegistrationModel,
        )

        # Resolve target student
        if self._is_student(user_payload):
            st = self._get_student(db, user_payload)
        elif self._is_parent(user_payload):
            allowed = self.get_transcript_students(db, user_payload)
            allowed_ids = {a["id"] for a in allowed}
            target_id = id_student if (id_student and id_student in allowed_ids) else (allowed[0]["id"] if allowed else None)
            st = (
                db.query(StudentModel)
                .filter(StudentModel.id == target_id, StudentModel.deleted_at.is_(None))
                .first()
                if target_id
                else None
            )
        else:
            target_id = id_student
            if not target_id:
                cand = self.get_transcript_students(db, user_payload)
                target_id = cand[0]["id"] if cand else None
            st = (
                db.query(StudentModel)
                .filter(StudentModel.id == target_id, StudentModel.deleted_at.is_(None))
                .first()
                if target_id
                else None
            )

        if not st:
            raise ValueError("Data siswa tidak ditemukan.")

        school_infos = (
            db.query(SchoolInformationModel)
            .filter(SchoolInformationModel.deleted_at.is_(None))
            .order_by(SchoolInformationModel.periode.desc())
            .all()
        )
        si_map = {s.id: s for s in school_infos}
        school_years_list = [
            {
                "id_school_information": s.id,
                "periode": s.periode or s.name_school or "-",
                "name_school": s.name_school or "-",
                "status": bool(s.status),
            }
            for s in school_infos
        ]

        filter_si = (
            id_school_information
            if id_school_information and id_school_information.upper() != "ALL"
            else None
        )

        # 1. Academic scores (StudentAcademicScoreModel + LearningObjectiveModel + SchoolSubjectModel)
        score_q = (
            db.query(StudentAcademicScoreModel, LearningObjectiveModel, SchoolSubjectModel, CategorySubjectModel)
            .join(LearningObjectiveModel, LearningObjectiveModel.id == StudentAcademicScoreModel.id_tp)
            .join(SchoolSubjectModel, SchoolSubjectModel.id == LearningObjectiveModel.id_mapel)
            .outerjoin(CategorySubjectModel, CategorySubjectModel.id == SchoolSubjectModel.id_category_subject)
            .filter(
                StudentAcademicScoreModel.id_student == st.id,
                StudentAcademicScoreModel.deleted_at.is_(None),
                LearningObjectiveModel.deleted_at.is_(None),
            )
        )
        if filter_si:
            score_q = score_q.filter(LearningObjectiveModel.id_school_information == filter_si)
        score_rows = score_q.all()

        # Group scores by (id_school_information, id_subject)
        subj_acc: Dict[str, Dict[str, Dict[str, Any]]] = {}
        for sc, tp, subj, cat in score_rows:
            if sc.score is None:
                continue
            si_id = tp.id_school_information
            per_si = subj_acc.setdefault(si_id, {})
            entry = per_si.setdefault(subj.id, {
                "id_subject": subj.id,
                "kode_mapel": subj.code_subject or "-",
                "nama_mapel": subj.name or "-",
                "kategori": cat.name if cat else "Umum",
                "scores_ganjil": [],
                "scores_genap": [],
                "scores_all": [],
                "tp_scores": {},
                "deskripsi": "",
            })
            val = float(sc.score)
            entry["scores_all"].append(val)
            tp_bucket = entry["tp_scores"].setdefault(tp.id, {"name": tp.name or "", "vals": []})
            tp_bucket["vals"].append(val)
            cat_tp = (tp.category or "").lower()
            if "genap" in cat_tp:
                entry["scores_genap"].append(val)
            else:
                entry["scores_ganjil"].append(val)

        # Also merge RaporSiswaModel + RaporDetailMapelModel if present
        rapor_q = (
            db.query(RaporDetailMapelModel, RaporSiswaModel, SchoolSubjectModel, CategorySubjectModel)
            .join(RaporSiswaModel, RaporSiswaModel.id == RaporDetailMapelModel.rapor_id)
            .join(SchoolSubjectModel, SchoolSubjectModel.id == RaporDetailMapelModel.mapel_id)
            .outerjoin(CategorySubjectModel, CategorySubjectModel.id == SchoolSubjectModel.id_category_subject)
            .filter(
                RaporSiswaModel.siswa_id == st.id,
                RaporSiswaModel.deleted_at.is_(None),
                RaporDetailMapelModel.deleted_at.is_(None),
            )
        )
        if filter_si:
            rapor_q = rapor_q.filter(RaporSiswaModel.periode_id == filter_si)
        for det, rap, subj, cat in rapor_q.all():
            si_id = rap.periode_id
            per_si = subj_acc.setdefault(si_id, {})
            entry = per_si.setdefault(subj.id, {
                "id_subject": subj.id,
                "kode_mapel": subj.code_subject or "-",
                "nama_mapel": subj.name or "-",
                "kategori": cat.name if cat else "Umum",
                "scores_ganjil": [],
                "scores_genap": [],
                "scores_all": [],
                "deskripsi": det.deskripsi_capaian or "",
            })
            if det.semester_ganjil is not None and not entry["scores_ganjil"]:
                entry["scores_ganjil"].append(float(det.semester_ganjil))
            if det.semester_genap is not None and not entry["scores_genap"]:
                entry["scores_genap"].append(float(det.semester_genap))
            if det.nilai_akhir_mapel is not None and not entry["scores_all"]:
                entry["scores_all"].append(float(det.nilai_akhir_mapel))
            if det.deskripsi_capaian:
                entry["deskripsi"] = det.deskripsi_capaian

        # 2. Extracurricular grades per year
        ekstra_q = (
            db.query(ExtracurricularGradeModel, ExtracurricularParticipantModel, ExtracurricularModel)
            .join(ExtracurricularParticipantModel, ExtracurricularParticipantModel.id == ExtracurricularGradeModel.id_participant)
            .join(ExtracurricularModel, ExtracurricularModel.id == ExtracurricularParticipantModel.id_extracurricular)
            .filter(
                ExtracurricularParticipantModel.id_student == st.id,
                ExtracurricularParticipantModel.deleted_at.is_(None),
                ExtracurricularGradeModel.deleted_at.is_(None),
            )
        )
        if filter_si:
            ekstra_q = ekstra_q.filter(ExtracurricularModel.id_school_information == filter_si)
        ekstra_by_si: Dict[str, List[Dict[str, Any]]] = {}
        for grd, part, eks in ekstra_q.all():
            ekstra_by_si.setdefault(eks.id_school_information, []).append({
                "nama_ekstra": eks.nama_ekstra,
                "semester": eks.semester or "-",
                "predikat": grd.predikat or "-",
                "deskripsi": grd.deskripsi or "-",
            })

        # 3. PKL grades per year
        pkl_q = (
            db.query(InternshipRegistrationModel)
            .options(joinedload(InternshipRegistrationModel.supervisor))
            .filter(
                InternshipRegistrationModel.id_student == st.id,
                InternshipRegistrationModel.deleted_at.is_(None),
            )
        )
        if filter_si:
            pkl_q = pkl_q.filter(InternshipRegistrationModel.id_school_information == filter_si)
        pkl_by_si: Dict[str, List[Dict[str, Any]]] = {}
        for reg in pkl_q.all():
            grd = (
                db.query(InternshipGradeModel)
                .filter(
                    InternshipGradeModel.id_registration == reg.id,
                    InternshipGradeModel.deleted_at.is_(None),
                )
                .first()
            )
            avg_pkl = None
            if grd and grd.items_json:
                try:
                    items = json.loads(grd.items_json)
                    vals = []
                    for tp in items:
                        if tp.get("score") is not None:
                            vals.append(float(tp["score"]))
                        else:
                            sub_vals = [float(s["score"]) for s in (tp.get("sub_items") or []) if s.get("score") is not None]
                            if sub_vals:
                                vals.append(sum(sub_vals) / len(sub_vals))
                    if vals:
                        avg_pkl = round(sum(vals) / len(vals), 2)
                except Exception:
                    pass
            pkl_by_si.setdefault(reg.id_school_information, []).append({
                "tempat_pkl": reg.supervisor.nama_iduka if reg.supervisor else "-",
                "start_date": str(reg.start_date) if reg.start_date else "-",
                "end_date": str(reg.end_date) if reg.end_date else "-",
                "nilai_akhir": avg_pkl,
                "predikat": self._grade_predicate(avg_pkl),
                "catatan": grd.notes if grd and grd.notes else "-",
            })

        # Determine which school years to include
        year_ids = set(subj_acc.keys()) | set(ekstra_by_si.keys()) | set(pkl_by_si.keys())
        if filter_si:
            year_ids = {filter_si}
        elif not year_ids and school_infos:
            year_ids = {school_infos[0].id}

        ordered_year_ids = [s.id for s in school_infos if s.id in year_ids]
        for yid in year_ids:
            if yid not in ordered_year_ids:
                ordered_year_ids.append(yid)

        transcript_by_year = []
        all_subject_averages = []
        total_mk_count = 0

        for yid in ordered_year_ids:
            si_obj = si_map.get(yid)
            raw_subjs = list((subj_acc.get(yid) or {}).values())
            raw_subjs.sort(key=lambda x: (x["kategori"], x["nama_mapel"]))

            subjects_out = []
            year_scores = []
            for idx, item in enumerate(raw_subjs, start=1):
                g_avg = round(sum(item["scores_ganjil"]) / len(item["scores_ganjil"]), 2) if item["scores_ganjil"] else None
                gn_avg = round(sum(item["scores_genap"]) / len(item["scores_genap"]), 2) if item["scores_genap"] else None
                akhir = round(sum(item["scores_all"]) / len(item["scores_all"]), 2) if item["scores_all"] else None
                if akhir is not None:
                    year_scores.append(akhir)
                    all_subject_averages.append(akhir)
                desc_text = (item.get("deskripsi") or "").strip()
                if not desc_text:
                    tp_avgs = []
                    for tb in (item.get("tp_scores") or {}).values():
                        if tb["vals"] and tb["name"]:
                            tp_avgs.append((tb["name"], sum(tb["vals"]) / len(tb["vals"])))
                    if tp_avgs:
                        tp_avgs.sort(key=lambda x: x[1], reverse=True)
                        best_name, best_sc = tp_avgs[0]
                        low_name, low_sc = tp_avgs[-1]
                        lines = []
                        if len(tp_avgs) == 1:
                            if best_sc >= 75:
                                lines.append(build_kelebihan_text(best_name, best_sc))
                            else:
                                lines.append(build_kekurangan_text(best_name, best_sc))
                        else:
                            lines.append(build_kelebihan_text(best_name, best_sc))
                            lines.append(build_kekurangan_text(low_name, low_sc))
                        desc_text = "\n".join(lines)
                subjects_out.append({
                    "no": idx,
                    "kode_mapel": item["kode_mapel"],
                    "nama_mapel": item["nama_mapel"],
                    "kategori": item["kategori"],
                    "nilai_ganjil": g_avg,
                    "nilai_genap": gn_avg,
                    "nilai_akhir": akhir,
                    "predikat": self._grade_predicate(akhir),
                    "deskripsi": desc_text or "-",
                })
            total_mk_count += len(subjects_out)
            year_avg = round(sum(year_scores) / len(year_scores), 2) if year_scores else None

            transcript_by_year.append({
                "id_school_information": yid,
                "periode": si_obj.periode if si_obj and si_obj.periode else "-",
                "name_school": si_obj.name_school if si_obj and si_obj.name_school else "SMK Xaverius Palembang",
                "subjects": subjects_out,
                "extracurriculars": ekstra_by_si.get(yid, []),
                "pkl": pkl_by_si.get(yid, []),
                "summary": {
                    "total_mk": len(subjects_out),
                    "rata_rata_mk": year_avg,
                    "predikat_rata_rata": self._grade_predicate(year_avg),
                },
            })

        cls_map = self._get_student_class_map(db, [st.id])
        cls_obj = cls_map.get(st.id)
        overall_avg = round(sum(all_subject_averages) / len(all_subject_averages), 2) if all_subject_averages else None

        return {
            "student": {
                "id": st.id,
                "nama": f"{st.first_name} {st.last_name or ''}".strip(),
                "nis": st.nis or "-",
                "nisn": st.nisn or "-",
                "kelas": cls_obj.name if cls_obj else "-",
                "jurusan": cls_obj.major.name if cls_obj and getattr(cls_obj, "major", None) else "-",
            },
            "school_years": school_years_list,
            "selected_school_information": filter_si or "ALL",
            "transcript_by_year": transcript_by_year,
            "overall_summary": {
                "total_tahun_ajaran": len(transcript_by_year),
                "total_mk": total_mk_count,
                "rata_rata_keseluruhan": overall_avg,
                "predikat_keseluruhan": self._grade_predicate(overall_avg),
            },
        }
