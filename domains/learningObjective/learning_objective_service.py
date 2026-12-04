import json
from datetime import datetime
from typing import Dict, Any, List, Optional
from sqlalchemy.orm import Session, joinedload
from sqlalchemy import or_, func
from domains.learningObjective.learning_objective_model import (
    LearningObjectiveModel,
    SubLearningObjectiveModel,
    StudentAcademicScoreModel,
    RaporSiswaModel,
    RaporDetailMapelModel,
)
from domains.learningObjective.learning_objective_repository import LearningObjectiveRepository
from domains.learningObjective.dto.learning_objective_dto import (
    LearningObjectiveCreateDTO,
    LearningObjectiveUpdateDTO,
    BatchStudentScoreSaveDTO,
)
from domains.employee.employee_model import EmployeeModel
from domains.teacherSubject.teacher_subject_model import TeacherSubjectModel
from domains.classes.class_model import ClassModel, class_student_association
from domains.student.student_model import StudentModel
from domains.subject.subject_model import SchoolSubjectModel
from domains.schoolInformation.school_information_model import SchoolInformationModel
from domains.schedule.schedule_model import SchoolMatrixScheduleModel


class LearningObjectiveService:
    def __init__(self):
        self.repository = LearningObjectiveRepository()

    def _resolve_guru(self, db: Session, user_payload: Dict[str, Any]) -> EmployeeModel:
        user_id = user_payload.get("sub") or user_payload.get("user_id")
        identifier = user_payload.get("identifier")
        emp = (
            db.query(EmployeeModel)
            .filter(
                or_(EmployeeModel.user_id == user_id, EmployeeModel.niy == identifier),
                EmployeeModel.deleted_at.is_(None),
            )
            .first()
        )
        if not emp:
            raise ValueError("Data profil guru tidak ditemukan untuk akun ini.")
        return emp

    def get_teaching_context(
        self,
        db: Session,
        user_payload: Dict[str, Any],
        id_school_information: Optional[str] = None,
    ) -> Dict[str, Any]:
        guru = self._resolve_guru(db, user_payload)

        # Ambil semua periode sekolah yang aktif / tersedia
        all_school_infos = (
            db.query(SchoolInformationModel)
            .filter(SchoolInformationModel.deleted_at.is_(None))
            .order_by(SchoolInformationModel.status.desc(), SchoolInformationModel.periode.desc())
            .all()
        )
        school_info_by_id = {s.id_school_information: s for s in all_school_infos}

        # Map semua kelas & mapel untuk lookup cepat (prioritaskan kelas pada id_school_information yang sama)
        all_classes = db.query(ClassModel).filter(ClassModel.deleted_at.is_(None)).all()
        class_by_si_and_name = {
            (c.id_school_information, c.name.strip().upper()): c
            for c in all_classes
            if c.name and c.id_school_information
        }
        class_by_name = {
            c.name.strip().upper(): c for c in all_classes if c.name
        }
        class_by_id = {c.id_class: c for c in all_classes}

        all_subjects = db.query(SchoolSubjectModel).filter(SchoolSubjectModel.deleted_at.is_(None)).all()
        subject_by_id = {s.id_subject: s for s in all_subjects}
        subject_by_name = {s.name.strip().upper(): s for s in all_subjects if s.name}
        subject_by_code = {
            s.code_subject.strip().upper(): s for s in all_subjects if getattr(s, "code_subject", None)
        }

        # Lookup TeacherSubject milik guru untuk fallback subject jika di teachers_data hanya ada teacherId
        ts_list = (
            db.query(TeacherSubjectModel)
            .options(joinedload(TeacherSubjectModel.subject))
            .filter(
                TeacherSubjectModel.id_teacher == guru.id,
                TeacherSubjectModel.deleted_at.is_(None),
            )
            .all()
        )
        guru_subjects_fallback = [
            ts.subject for ts in ts_list if ts.subject and ts.subject.deleted_at is None
        ]

        # Scan jadwal matriks (school_matrix_schedules) untuk mencari periode, mapel, dan kelas yang benar-benar diampu di jadwal
        matrix_records = (
            db.query(SchoolMatrixScheduleModel)
            .filter(SchoolMatrixScheduleModel.deleted_at.is_(None))
            .all()
        )

        scheduled_periods: List[SchoolInformationModel] = []
        period_details: Dict[str, Dict[str, Any]] = {}

        for rec in matrix_records:
            si = school_info_by_id.get(rec.id_school_information)
            if not si:
                continue

            # Hanya gunakan jadwal yang sudah disahkan (approval_data.isApproved == True)
            try:
                approval_parsed = (
                    json.loads(rec.approval_data)
                    if isinstance(getattr(rec, "approval_data", None), str) and rec.approval_data
                    else (getattr(rec, "approval_data", None) or {})
                )
            except Exception:
                approval_parsed = {}
            if not isinstance(approval_parsed, dict) or approval_parsed.get("isApproved") is not True:
                continue

            try:
                teachers_data = (
                    json.loads(rec.teachers_data)
                    if isinstance(rec.teachers_data, str) and rec.teachers_data
                    else (rec.teachers_data or [])
                )
                matrix_data = (
                    json.loads(rec.matrix_data)
                    if isinstance(rec.matrix_data, str) and rec.matrix_data
                    else (rec.matrix_data or [])
                )
            except Exception:
                continue

            if not isinstance(teachers_data, list) or not isinstance(matrix_data, list):
                continue

            # Cari kode guru pada teachers_data untuk guru ini (cocokkan teacherId atau niy)
            guru_entries = [
                t for t in teachers_data
                if str(t.get("teacherId") or "") == str(guru.id)
                or (guru.niy and str(t.get("niy") or "") == str(guru.niy))
            ]
            if not guru_entries:
                continue

            # Map code -> list of {subject, assignedClassNames}
            code_to_entries: Dict[str, List[Dict[str, Any]]] = {}
            for t in guru_entries:
                code_str = str(t.get("code") or "").strip()
                if not code_str:
                    continue

                entry_list: List[Dict[str, Any]] = []
                raw_subjs = t.get("subjects")
                if isinstance(raw_subjs, list) and len(raw_subjs) > 0:
                    for sub_item in raw_subjs:
                        subj = None
                        sid = sub_item.get("idSubject") or sub_item.get("id_subject")
                        sname = sub_item.get("subjectName") or sub_item.get("name")
                        scode = sub_item.get("subjectCode") or sub_item.get("code_subject")
                        if sid and sid in subject_by_id:
                            subj = subject_by_id[sid]
                        elif scode and str(scode).strip().upper() in subject_by_code:
                            subj = subject_by_code[str(scode).strip().upper()]
                        elif sname and str(sname).strip().upper() in subject_by_name:
                            subj = subject_by_name[str(sname).strip().upper()]
                        if subj:
                            assigned = {
                                str(c).strip().upper()
                                for c in (sub_item.get("assignedClassNames") or [])
                                if c
                            }
                            entry_list.append({"subject": subj, "assigned": assigned})
                else:
                    subj = None
                    sid = t.get("subjectId") or t.get("idSubject")
                    sname = t.get("subjectName")
                    scode = t.get("subjectCode")
                    if sid and sid in subject_by_id:
                        subj = subject_by_id[sid]
                    elif scode and str(scode).strip().upper() in subject_by_code:
                        subj = subject_by_code[str(scode).strip().upper()]
                    elif sname and str(sname).strip().upper() in subject_by_name:
                        subj = subject_by_name[str(sname).strip().upper()]
                    elif guru_subjects_fallback:
                        subj = guru_subjects_fallback[0]
                    if subj:
                        assigned = {
                            str(c).strip().upper()
                            for c in (t.get("assignedClassNames") or [])
                            if c
                        }
                        entry_list.append({"subject": subj, "assigned": assigned})

                if entry_list:
                    code_to_entries[code_str] = entry_list

            if not code_to_entries:
                continue

            # Scan matrix_data untuk menemukan kelas mana saja yang benar-benar dijadwalkan untuk guru ini
            subjects_map: Dict[str, Dict[str, Any]] = {}
            classes_map: Dict[str, Dict[str, Any]] = {}
            links_set = set()
            subject_class_links: List[Dict[str, str]] = []

            for row in matrix_data:
                class_cells = row.get("classCells") or {}
                if not isinstance(class_cells, dict):
                    continue
                for cname, cell_val in class_cells.items():
                    if cell_val is None or cell_val == "":
                        continue

                    if isinstance(cell_val, dict):
                        raw_code = cell_val.get("teacherCode")
                        cell_subj_id = cell_val.get("subjectId") or cell_val.get("idSubject")
                        cell_subj_code = cell_val.get("subjectCode") or cell_val.get("code_subject")
                        cell_subj_name = cell_val.get("subjectName") or cell_val.get("name")
                    else:
                        raw_code = cell_val
                        cell_subj_id = None
                        cell_subj_code = None
                        cell_subj_name = None

                    if raw_code is None or str(raw_code).strip() == "":
                        continue
                    cell_code = str(raw_code).strip()
                    if cell_code not in code_to_entries:
                        continue

                    cls_obj = (
                        class_by_si_and_name.get((rec.id_school_information, str(cname).strip().upper()))
                        or class_by_name.get(str(cname).strip().upper())
                        or class_by_id.get(str(cname))
                    )
                    if not cls_obj:
                        continue

                    cname_upper = str(cname).strip().upper()
                    entries = code_to_entries[cell_code]

                    # Pilih subject yang sesuai cell (id/code/name) terlebih dahulu; jika tidak ada baru fallback ke assignedClassNames
                    matched_subjects: List[SchoolSubjectModel] = []
                    if cell_subj_id and cell_subj_id in subject_by_id:
                        matched_subjects = [subject_by_id[cell_subj_id]]
                    elif cell_subj_code and str(cell_subj_code).strip().upper() in subject_by_code:
                        matched_subjects = [subject_by_code[str(cell_subj_code).strip().upper()]]
                    elif cell_subj_name and str(cell_subj_name).strip().upper() in subject_by_name:
                        matched_subjects = [subject_by_name[str(cell_subj_name).strip().upper()]]
                    else:
                        by_assigned = [
                            e["subject"] for e in entries if e["assigned"] and cname_upper in e["assigned"]
                        ]
                        matched_subjects = by_assigned if by_assigned else [e["subject"] for e in entries]

                    classes_map[cls_obj.id_class] = {
                        "id_class": cls_obj.id_class,
                        "name": cls_obj.name,
                        "kelas": cls_obj.kelas,
                        "id_school_information": cls_obj.id_school_information,
                    }

                    for subj_obj in matched_subjects:
                        subjects_map[subj_obj.id_subject] = {
                            "id_subject": subj_obj.id_subject,
                            "name": subj_obj.name,
                            "code_subject": subj_obj.code_subject,
                        }
                        link_key = (subj_obj.id_subject, cls_obj.id_class)
                        if link_key not in links_set:
                            links_set.add(link_key)
                            subject_class_links.append({
                                "id_mapel": subj_obj.id_subject,
                                "id_subject": subj_obj.id_subject,
                                "id_class": cls_obj.id_class,
                            })

            if subjects_map and classes_map:
                scheduled_periods.append(si)
                period_details[si.id_school_information] = {
                    "subjects": list(subjects_map.values()),
                    "classes": sorted(classes_map.values(), key=lambda c: c.get("name") or ""),
                    "subject_class_links": subject_class_links,
                }

        # Urutkan periode (yang aktif status=True di atas, lalu periode terbaru)
        scheduled_periods.sort(key=lambda s: (not bool(s.status), s.periode or ""), reverse=False)

        target_period = None
        if id_school_information and id_school_information in period_details:
            target_period = id_school_information
        elif scheduled_periods:
            active_sched = next((s for s in scheduled_periods if s.status), None)
            target_period = (active_sched or scheduled_periods[0]).id_school_information

        active_ctx = period_details.get(
            target_period or "",
            {"subjects": [], "classes": [], "subject_class_links": []},
        )

        return {
            "guru": {
                "id": guru.id,
                "name": guru.formatted_name or f"{guru.first_name} {guru.last_name or ''}".strip(),
                "niy": guru.niy,
            },
            "school_informations": [
                {
                    "id_school_information": s.id_school_information,
                    "name_school": s.name_school,
                    "periode": s.periode,
                    "status": s.status,
                }
                for s in scheduled_periods
            ],
            "active_school_information_id": target_period or "",
            "subjects": active_ctx["subjects"],
            "classes": active_ctx["classes"],
            "subject_class_links": active_ctx["subject_class_links"],
        }

    def _assert_guru_scheduled(
        self,
        db: Session,
        user_payload: Dict[str, Any],
        id_school_information: str,
        id_mapel: str,
        id_class: Optional[str] = None,
    ) -> None:
        ctx = self.get_teaching_context(
            db, user_payload=user_payload, id_school_information=id_school_information
        )
        links = ctx.get("subject_class_links") or []
        if id_class:
            allowed = any(
                l.get("id_subject") == id_mapel and l.get("id_class") == id_class
                for l in links
            )
            if not allowed:
                raise ValueError(
                    "Akses ditolak: Anda tidak terjadwal mengajar mata pelajaran ini di kelas tersebut."
                )
        else:
            allowed = any(l.get("id_subject") == id_mapel for l in links)
            if not allowed:
                raise ValueError(
                    "Akses ditolak: Anda tidak terjadwal mengajar mata pelajaran ini pada periode tersebut."
                )

    def get_all(
        self,
        db: Session,
        user_payload: Dict[str, Any],
        where: Optional[Dict[str, Any]] = None,
        paginator: Optional[Dict[str, Any]] = None,
    ) -> List[LearningObjectiveModel]:
        guru = self._resolve_guru(db, user_payload)
        return self.repository.get_all(db, id_guru=guru.id, where=where, paginator=paginator)

    def count_all(
        self,
        db: Session,
        user_payload: Dict[str, Any],
        where: Optional[Dict[str, Any]] = None,
        search: Optional[str] = None,
    ) -> int:
        guru = self._resolve_guru(db, user_payload)
        return self.repository.count_all(db, id_guru=guru.id, where=where, search=search)

    def get_by_id(
        self, db: Session, tp_id: str, user_payload: Dict[str, Any]
    ) -> Optional[LearningObjectiveModel]:
        guru = self._resolve_guru(db, user_payload)
        tp = self.repository.get_by_id(db, tp_id)
        if tp and tp.id_guru != guru.id:
            raise ValueError("Akses ditolak: Anda hanya dapat mengakses TP milik Anda sendiri.")
        return tp

    def create(
        self, db: Session, data: LearningObjectiveCreateDTO, user_payload: Dict[str, Any]
    ) -> LearningObjectiveModel:
        guru = self._resolve_guru(db, user_payload)
        self._assert_guru_scheduled(
            db,
            user_payload=user_payload,
            id_school_information=data.id_school_information,
            id_mapel=data.id_mapel,
            id_class=data.id_class or None,
        )
        subs_clean = [s for s in (data.sub_objectives or []) if s.name and s.name.strip()]
        has_sub = bool(data.has_sub_assessment or len(subs_clean) > 0)

        next_order = data.sort_order
        if next_order is None:
            max_order = (
                db.query(func.max(LearningObjectiveModel.sort_order))
                .filter(
                    LearningObjectiveModel.id_guru == guru.id,
                    LearningObjectiveModel.deleted_at.is_(None),
                )
                .scalar()
            )
            next_order = (max_order or 0) + 1

        tp = LearningObjectiveModel(
            name=data.name.strip(),
            category=(data.category or "FORMATIF").upper(),
            lingkup_materi=data.lingkup_materi.strip() if data.lingkup_materi else None,
            id_mapel=data.id_mapel,
            id_class=data.id_class or None,
            id_guru=guru.id,
            id_school_information=data.id_school_information,
            has_sub_assessment=has_sub,
            is_optional=bool(data.is_optional) if data.is_optional is not None else False,
            sort_order=next_order,
            status=data.status if data.status is not None else True,
        )
        db.add(tp)
        db.flush()

        for idx, sub in enumerate(subs_clean):
            db.add(
                SubLearningObjectiveModel(
                    id_tp=tp.id,
                    parent_sub_id=sub.parent_sub_id,
                    sort_order=sub.sort_order if sub.sort_order is not None else idx,
                    name=sub.name.strip(),
                    is_optional=bool(sub.is_optional) if sub.is_optional is not None else False,
                    status=sub.status if sub.status is not None else True,
                )
            )

        db.commit()
        return self.repository.get_by_id(db, tp.id)

    def update(
        self,
        db: Session,
        tp_id: str,
        data: LearningObjectiveUpdateDTO,
        user_payload: Dict[str, Any],
    ) -> Optional[LearningObjectiveModel]:
        guru = self._resolve_guru(db, user_payload)
        tp = self.repository.get_by_id(db, tp_id)
        if not tp:
            return None
        if tp.id_guru != guru.id:
            raise ValueError("Akses ditolak: Anda hanya dapat mengubah TP milik Anda sendiri.")

        if data.name is not None:
            tp.name = data.name.strip()
        if data.category is not None:
            tp.category = data.category.upper()
        if data.lingkup_materi is not None:
            tp.lingkup_materi = data.lingkup_materi.strip() or None
        if data.id_mapel is not None:
            tp.id_mapel = data.id_mapel
        if data.id_class is not None:
            tp.id_class = data.id_class or None
        if data.id_school_information is not None:
            tp.id_school_information = data.id_school_information
        if data.is_optional is not None:
            tp.is_optional = data.is_optional
        if data.sort_order is not None:
            tp.sort_order = data.sort_order
        if data.status is not None:
            tp.status = data.status

        if data.sub_objectives is not None:
            subs_clean = [s for s in data.sub_objectives if s.name and s.name.strip()]
            keep_ids = {s.id for s in subs_clean if s.id}
            for existing_sub in list(tp.sub_objectives):
                if existing_sub.id not in keep_ids:
                    db.delete(existing_sub)
            existing_map = {s.id: s for s in tp.sub_objectives}
            for idx, sub in enumerate(subs_clean):
                if sub.id and sub.id in existing_map:
                    existing_map[sub.id].name = sub.name.strip()
                    existing_map[sub.id].parent_sub_id = sub.parent_sub_id
                    existing_map[sub.id].sort_order = sub.sort_order if sub.sort_order is not None else idx
                    existing_map[sub.id].is_optional = bool(sub.is_optional) if sub.is_optional is not None else False
                    existing_map[sub.id].status = sub.status if sub.status is not None else True
                else:
                    db.add(
                        SubLearningObjectiveModel(
                            id_tp=tp.id,
                            parent_sub_id=sub.parent_sub_id,
                            sort_order=sub.sort_order if sub.sort_order is not None else idx,
                            name=sub.name.strip(),
                            is_optional=bool(sub.is_optional) if sub.is_optional is not None else False,
                            status=sub.status if sub.status is not None else True,
                        )
                    )
            tp.has_sub_assessment = (
                len(subs_clean) > 0
                if data.has_sub_assessment is None
                else bool(data.has_sub_assessment or len(subs_clean) > 0)
            )
        elif data.has_sub_assessment is not None:
            tp.has_sub_assessment = data.has_sub_assessment

        db.commit()
        return self.repository.get_by_id(db, tp.id)

    def delete(self, db: Session, tp_id: str, user_payload: Dict[str, Any]) -> bool:
        guru = self._resolve_guru(db, user_payload)
        tp = self.repository.get_by_id(db, tp_id)
        if not tp:
            return False
        if tp.id_guru != guru.id:
            raise ValueError("Akses ditolak: Anda hanya dapat menghapus TP milik Anda sendiri.")
        tp.deleted_at = datetime.utcnow()
        db.commit()
        return True

    def reorder(
        self, db: Session, ordered_ids: List[str], user_payload: Dict[str, Any]
    ) -> Dict[str, Any]:
        guru = self._resolve_guru(db, user_payload)
        if not ordered_ids:
            return {"updated": 0}
        items = (
            db.query(LearningObjectiveModel)
            .filter(
                LearningObjectiveModel.id.in_(ordered_ids),
                LearningObjectiveModel.id_guru == guru.id,
                LearningObjectiveModel.deleted_at.is_(None),
            )
            .all()
        )
        item_map = {item.id: item for item in items}
        updated = 0
        for idx, tp_id in enumerate(ordered_ids):
            if tp_id in item_map:
                item_map[tp_id].sort_order = idx + 1
                updated += 1
        db.commit()
        return {"updated": updated}

    def move_sub_objective(
        self,
        db: Session,
        sub_id: str,
        target_tp_id: str,
        target_parent_sub_id: Optional[str],
        user_payload: Dict[str, Any],
    ) -> Dict[str, Any]:
        guru = self._resolve_guru(db, user_payload)
        sub = (
            db.query(SubLearningObjectiveModel)
            .filter(
                SubLearningObjectiveModel.id == sub_id,
                SubLearningObjectiveModel.deleted_at.is_(None),
            )
            .first()
        )
        if not sub:
            raise ValueError("Sub-TP tidak ditemukan.")

        source_tp = self.repository.get_by_id(db, sub.id_tp)
        target_tp = self.repository.get_by_id(db, target_tp_id)
        if not source_tp or source_tp.id_guru != guru.id:
            raise ValueError("Akses ditolak untuk Sub-TP asal.")
        if not target_tp or target_tp.id_guru != guru.id:
            raise ValueError("TP tujuan tidak ditemukan atau bukan milik Anda.")

        if source_tp.id == target_tp.id:
            sub.parent_sub_id = target_parent_sub_id
            db.commit()
            return {"moved": True}

        # Pindahkan sub beserta seluruh turunannya ke target_tp
        all_source_subs = [s for s in source_tp.sub_objectives if s.deleted_at is None]
        move_ids = {sub.id}
        changed = True
        while changed:
            changed = False
            for s in all_source_subs:
                if s.parent_sub_id in move_ids and s.id not in move_ids:
                    move_ids.add(s.id)
                    changed = True

        max_target_order = max(
            [s.sort_order or 0 for s in target_tp.sub_objectives if s.deleted_at is None] or [0]
        )

        sub.parent_sub_id = target_parent_sub_id
        sub.sort_order = max_target_order + 1
        for s in all_source_subs:
            if s.id in move_ids:
                s.id_tp = target_tp.id

        remaining_source = [s for s in all_source_subs if s.id not in move_ids]
        source_tp.has_sub_assessment = len(remaining_source) > 0
        target_tp.has_sub_assessment = True

        db.commit()
        return {"moved": True, "moved_count": len(move_ids)}

    def rename_lingkup_materi(
        self,
        db: Session,
        id_school_information: str,
        id_mapel: str,
        id_class: Optional[str],
        old_name: str,
        new_name: str,
        user_payload: Dict[str, Any],
    ) -> Dict[str, Any]:
        guru = self._resolve_guru(db, user_payload)
        q = db.query(LearningObjectiveModel).filter(
            LearningObjectiveModel.id_guru == guru.id,
            LearningObjectiveModel.id_school_information == id_school_information,
            LearningObjectiveModel.id_mapel == id_mapel,
            LearningObjectiveModel.lingkup_materi == old_name.strip(),
            LearningObjectiveModel.deleted_at.is_(None),
        )
        if id_class:
            q = q.filter(
                or_(
                    LearningObjectiveModel.id_class == id_class,
                    LearningObjectiveModel.id_class.is_(None),
                )
            )
        items = q.all()
        for item in items:
            item.lingkup_materi = new_name.strip()
        db.commit()
        return {"updated": len(items)}

    def get_grade_sheet(
        self,
        db: Session,
        id_school_information: str,
        id_class: str,
        id_mapel: str,
        user_payload: Dict[str, Any],
    ) -> Dict[str, Any]:
        guru = self._resolve_guru(db, user_payload)
        self._assert_guru_scheduled(
            db,
            user_payload=user_payload,
            id_school_information=id_school_information,
            id_mapel=id_mapel,
            id_class=id_class,
        )

        # Hanya TP aktif (status=True) milik kelas ini yang tampil di kolom matrix & Lingkup Materi
        tps = (
            db.query(LearningObjectiveModel)
            .options(joinedload(LearningObjectiveModel.sub_objectives))
            .filter(
                LearningObjectiveModel.id_guru == guru.id,
                LearningObjectiveModel.id_school_information == id_school_information,
                LearningObjectiveModel.id_mapel == id_mapel,
                LearningObjectiveModel.id_class == id_class,
                LearningObjectiveModel.status.is_(True),
                LearningObjectiveModel.deleted_at.is_(None),
            )
            .order_by(LearningObjectiveModel.sort_order.asc(), LearningObjectiveModel.created_at.asc())
            .all()
        )

        students = (
            db.query(StudentModel)
            .join(
                class_student_association,
                StudentModel.id == class_student_association.c.id_student,
            )
            .filter(
                class_student_association.c.id_class == id_class,
                StudentModel.deleted_at.is_(None),
            )
            .order_by(StudentModel.first_name.asc())
            .all()
        )

        tp_ids = [t.id for t in tps]
        scores = []
        if tp_ids:
            scores = (
                db.query(StudentAcademicScoreModel)
                .filter(
                    StudentAcademicScoreModel.id_tp.in_(tp_ids),
                    StudentAcademicScoreModel.id_class == id_class,
                    StudentAcademicScoreModel.deleted_at.is_(None),
                )
                .all()
            )

        # Ambil nilai semester gasal & genap (nullable) dari rapor_siswa + rapor_detail_mapel
        student_ids = [st.id for st in students]
        semester_scores = []
        if student_ids:
            rapor_rows = (
                db.query(RaporSiswaModel, RaporDetailMapelModel)
                .join(
                    RaporDetailMapelModel,
                    RaporDetailMapelModel.rapor_id == RaporSiswaModel.id,
                )
                .filter(
                    RaporSiswaModel.periode_id == id_school_information,
                    RaporSiswaModel.siswa_id.in_(student_ids),
                    RaporSiswaModel.deleted_at.is_(None),
                    RaporDetailMapelModel.mapel_id == id_mapel,
                    RaporDetailMapelModel.deleted_at.is_(None),
                )
                .all()
            )
            for rapor, detail in rapor_rows:
                semester_scores.append({
                    "id_student": rapor.siswa_id,
                    "semester_ganjil": float(detail.semester_ganjil) if detail.semester_ganjil is not None else None,
                    "semester_genap": float(detail.semester_genap) if detail.semester_genap is not None else None,
                    "nilai_uts": float(detail.nilai_uts) if getattr(detail, "nilai_uts", None) is not None else None,
                    "nilai_uas": float(detail.nilai_uas) if getattr(detail, "nilai_uas", None) is not None else None,
                })

        return {
            "tps": [
                {
                    "id": t.id,
                    "name": t.name,
                    "category": t.category,
                    "lingkup_materi": t.lingkup_materi,
                    "is_optional": bool(getattr(t, "is_optional", False)),
                    "has_sub_assessment": bool(t.has_sub_assessment and len(t.sub_objectives) > 0),
                    "sub_objectives": [
                        {
                            "id": s.id,
                            "id_tp": s.id_tp,
                            "parent_sub_id": getattr(s, "parent_sub_id", None),
                            "sort_order": getattr(s, "sort_order", 0),
                            "name": s.name,
                            "is_optional": bool(getattr(s, "is_optional", False)),
                            "status": s.status,
                        }
                        for s in sorted(
                            t.sub_objectives,
                            key=lambda x: (getattr(x, "sort_order", 0), str(x.created_at or "")),
                        )
                        if s.deleted_at is None and s.status
                    ],
                }
                for t in tps
            ],
            "students": [
                {
                    "id": st.id,
                    "nis": st.nis,
                    "name": f"{st.first_name} {st.last_name or ''}".strip(),
                    "first_name": st.first_name,
                    "last_name": st.last_name,
                    "gender": st.gender,
                }
                for st in students
            ],
            "scores": [
                {
                    "id": sc.id,
                    "id_tp": sc.id_tp,
                    "id_sub_tp": sc.id_sub_tp,
                    "id_student": sc.id_student,
                    "id_class": sc.id_class,
                    "score": sc.score,
                    "notes": sc.notes,
                }
                for sc in scores
            ],
            "semester_scores": semester_scores,
        }

    def save_batch_scores(
        self, db: Session, payload: BatchStudentScoreSaveDTO, user_payload: Dict[str, Any]
    ) -> Dict[str, Any]:
        guru = self._resolve_guru(db, user_payload)
        saved_count = 0

        for entry in payload.scores:
            tp = self.repository.get_by_id(db, entry.id_tp)
            if not tp or tp.id_guru != guru.id:
                raise ValueError("Akses ditolak: TP tidak ditemukan atau bukan milik Anda.")
            self._assert_guru_scheduled(
                db,
                user_payload=user_payload,
                id_school_information=tp.id_school_information,
                id_mapel=tp.id_mapel,
                id_class=entry.id_class,
            )

            q = db.query(StudentAcademicScoreModel).filter(
                StudentAcademicScoreModel.id_tp == entry.id_tp,
                StudentAcademicScoreModel.id_student == entry.id_student,
                StudentAcademicScoreModel.id_class == entry.id_class,
                StudentAcademicScoreModel.deleted_at.is_(None),
            )
            if entry.id_sub_tp:
                q = q.filter(StudentAcademicScoreModel.id_sub_tp == entry.id_sub_tp)
            else:
                q = q.filter(StudentAcademicScoreModel.id_sub_tp.is_(None))

            rec = q.first()
            if rec:
                rec.score = entry.score
                rec.notes = entry.notes
            else:
                rec = StudentAcademicScoreModel(
                    id_tp=entry.id_tp,
                    id_sub_tp=entry.id_sub_tp,
                    id_student=entry.id_student,
                    id_class=entry.id_class,
                    score=entry.score,
                    notes=entry.notes,
                )
                db.add(rec)
            saved_count += 1

        # Simpan nilai semester gasal & genap (nullable) ke rapor_siswa + rapor_detail_mapel
        if payload.semester_scores and payload.id_school_information and payload.id_mapel:
            for sem in payload.semester_scores:
                rapor = (
                    db.query(RaporSiswaModel)
                    .filter(
                        RaporSiswaModel.siswa_id == sem.id_student,
                        RaporSiswaModel.periode_id == payload.id_school_information,
                        RaporSiswaModel.deleted_at.is_(None),
                    )
                    .first()
                )
                if not rapor:
                    rapor = RaporSiswaModel(
                        siswa_id=sem.id_student,
                        periode_id=payload.id_school_information,
                    )
                    db.add(rapor)
                    db.flush()

                detail = (
                    db.query(RaporDetailMapelModel)
                    .filter(
                        RaporDetailMapelModel.rapor_id == rapor.id,
                        RaporDetailMapelModel.mapel_id == payload.id_mapel,
                        RaporDetailMapelModel.deleted_at.is_(None),
                    )
                    .first()
                )
                if detail:
                    detail.semester_ganjil = sem.semester_ganjil
                    detail.semester_genap = sem.semester_genap
                    detail.nilai_uts = sem.nilai_uts
                    detail.nilai_uas = sem.nilai_uas
                else:
                    db.add(
                        RaporDetailMapelModel(
                            rapor_id=rapor.id,
                            mapel_id=payload.id_mapel,
                            semester_ganjil=sem.semester_ganjil,
                            semester_genap=sem.semester_genap,
                            nilai_uts=sem.nilai_uts,
                            nilai_uas=sem.nilai_uas,
                        )
                    )
                saved_count += 1

        db.commit()
        return {"saved_count": saved_count}
