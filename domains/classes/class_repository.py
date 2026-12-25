from typing import List, Optional, Dict, Any
from sqlalchemy.orm import Session, joinedload
from sqlalchemy import select, or_, asc, desc, func
from common.base.baseMysql import BaseMySQLService
from domains.classes.class_model import ClassModel, ClassDetailModel


class ClassRepository(BaseMySQLService[ClassModel]):
    def __init__(self):
        super().__init__(ClassModel)

    def find_all(
        self,
        db: Session,
        where: Optional[Dict[str, Any]] = None,
        paginator: Optional[Dict[str, Any]] = None,
        search: Optional[str] = None,
        sort: Optional[str] = None,
        order_by: Optional[str] = None,
    ) -> List[ClassModel]:
        options = [
            joinedload(ClassModel.major),
            joinedload(ClassModel.class_guardian),
            joinedload(ClassModel.school_information),
            joinedload(ClassModel.details).joinedload(ClassDetailModel.class_guardian),
            joinedload(ClassModel.details).joinedload(ClassDetailModel.school_information),
        ]

        stmt = select(ClassModel)
        for opt in options:
            stmt = stmt.options(opt)

        if where:
            for k, v in where.items():
                if k == "id_school_information" and v is not None:
                    stmt = stmt.where(
                        ClassModel.details.any(ClassDetailModel.id_school_information == v)
                    )
                elif hasattr(ClassModel, k) and v is not None:
                    stmt = stmt.where(getattr(ClassModel, k) == v)

        if search and search.strip():
            kw = f"%{search.strip()}%"
            stmt = stmt.where(
                or_(
                    ClassModel.name.ilike(kw),
                    ClassModel.kelas.ilike(kw),
                )
            )

        valid_sort_cols = {"name", "kelas", "created_at", "status"}
        sort_col = sort if sort in valid_sort_cols else "created_at"
        column = getattr(ClassModel, sort_col)
        if order_by and str(order_by).lower() == "asc":
            stmt = stmt.order_by(asc(column))
        else:
            stmt = stmt.order_by(desc(column))

        if paginator:
            page = int(paginator.get("page", 1))
            limit = paginator.get("limit")
            if limit is not None and int(limit) > 0:
                limit = int(limit)
                offset = (page - 1) * limit
                stmt = stmt.offset(offset).limit(limit)

        return list(db.scalars(stmt).unique().all())

    def count_all(
        self,
        db: Session,
        where: Optional[Dict[str, Any]] = None,
        search: Optional[str] = None,
    ) -> int:
        stmt = select(func.count()).select_from(ClassModel)

        if where:
            for k, v in where.items():
                if k == "id_school_information" and v is not None:
                    stmt = stmt.where(
                        ClassModel.details.any(ClassDetailModel.id_school_information == v)
                    )
                elif hasattr(ClassModel, k) and v is not None:
                    stmt = stmt.where(getattr(ClassModel, k) == v)

        if search and search.strip():
            kw = f"%{search.strip()}%"
            stmt = stmt.where(
                or_(
                    ClassModel.name.ilike(kw),
                    ClassModel.kelas.ilike(kw),
                )
            )

        return db.scalar(stmt) or 0

    def find_by_id(self, db: Session, id_class: str) -> Optional[ClassModel]:
        options = [
            joinedload(ClassModel.major),
            joinedload(ClassModel.class_guardian),
            joinedload(ClassModel.school_information),
            joinedload(ClassModel.details).joinedload(ClassDetailModel.class_guardian),
            joinedload(ClassModel.details).joinedload(ClassDetailModel.school_information),
        ]
        stmt = select(ClassModel).where(ClassModel.id_class == id_class)
        for opt in options:
            stmt = stmt.options(opt)
        return db.scalars(stmt).unique().first()

    @staticmethod
    def _extract_grade_level(kelas_val: Optional[str], name_val: Optional[str]) -> Optional[int]:
        import re as _re
        for raw in (kelas_val, name_val):
            s = str(raw or "").strip().upper()
            if not s:
                continue
            m = _re.match(r"^(?:KELAS\s+)?(10|11|12|XII|XI|X)\b", s)
            if m:
                tok = m.group(1)
                if tok in ("10", "X"):
                    return 10
                if tok in ("11", "XI"):
                    return 11
                if tok in ("12", "XII"):
                    return 12
        return None

    @staticmethod
    def _is_passed_decision(keputusan: Optional[str]) -> bool:
        k = str(keputusan or "").strip().lower()
        if not k:
            return False
        if any(neg in k for neg in ("tidak", "tinggal", "belum", "ulang")):
            return False
        return ("lulus" in k) or ("naik" in k)

    def _evaluate_student_grade_history(
        self,
        db: Session,
        cls_obj: ClassModel,
        student_ids: List[str],
    ):
        """
        Cek riwayat tingkat kelas yang sama pada tahun ajaran berbeda:
        - passed_map[sid]: info jika siswa sudah dinyatakan Lulus / Naik Kelas di tingkat ini
        - repeating_map[sid]: info jika siswa pernah di tingkat ini pada TA berbeda & belum lulus (Mengulang)
        """
        passed_map: Dict[str, str] = {}
        repeating_map: Dict[str, str] = {}
        if not student_ids or not cls_obj:
            return passed_map, repeating_map

        target_level = self._extract_grade_level(cls_obj.kelas, cls_obj.name)
        if not target_level:
            return passed_map, repeating_map

        from domains.classes.class_model import class_student_association, ClassModel
        from domains.schoolInformation.school_information_model import SchoolInformationModel
        from domains.rapor.rapor_model import RaporDecisionModel

        target_si = cls_obj.id_school_information

        # 1. Cek keputusan rapor pada tahun ajaran lain untuk tingkat yang sama
        rapor_q = (
            db.query(
                RaporDecisionModel.id_student,
                RaporDecisionModel.keputusan_manual,
                RaporDecisionModel.id_school_information,
                ClassModel.kelas,
                ClassModel.name,
                SchoolInformationModel.periode,
            )
            .outerjoin(ClassModel, RaporDecisionModel.id_class == ClassModel.id_class)
            .outerjoin(
                SchoolInformationModel,
                RaporDecisionModel.id_school_information
                == SchoolInformationModel.id_school_information,
            )
            .filter(RaporDecisionModel.id_student.in_(student_ids))
        )
        if target_si:
            rapor_q = rapor_q.filter(RaporDecisionModel.id_school_information != target_si)

        for sid, kep, si_id, c_kelas, c_name, periode in rapor_q.all():
            lvl = self._extract_grade_level(c_kelas, c_name)
            if lvl != target_level:
                continue
            periode_lbl = f"TP {periode}" if periode else "TA sebelumnya"
            if self._is_passed_decision(kep):
                passed_map[sid] = f"{kep} ({c_name or f'Kelas {target_level}'}, {periode_lbl})"
            elif sid not in passed_map:
                status_txt = kep.strip() if kep and kep.strip() else "Belum Lulus"
                repeating_map[sid] = f"Mengulang ({status_txt} - {c_name or f'Kelas {target_level}'}, {periode_lbl})"

        # 2. Cek riwayat kelas pada tahun ajaran lain untuk tingkat yang sama (jika belum ada keputusan lulus -> Mengulang)
        prev_q = (
            db.query(
                class_student_association.c.id_student,
                ClassModel.kelas,
                ClassModel.name,
                ClassModel.id_school_information,
                SchoolInformationModel.periode,
            )
            .join(ClassModel, class_student_association.c.id_class == ClassModel.id_class)
            .outerjoin(
                SchoolInformationModel,
                ClassModel.id_school_information
                == SchoolInformationModel.id_school_information,
            )
            .filter(class_student_association.c.id_student.in_(student_ids))
            .filter(ClassModel.id_class != cls_obj.id_class)
        )
        if target_si:
            prev_q = prev_q.filter(ClassModel.id_school_information != target_si)

        for sid, c_kelas, c_name, si_id, periode in prev_q.all():
            if sid in passed_map or sid in repeating_map:
                continue
            lvl = self._extract_grade_level(c_kelas, c_name)
            if lvl == target_level:
                periode_lbl = f"TP {periode}" if periode else "TA sebelumnya"
                repeating_map[sid] = f"Mengulang (Belum Lulus - {c_name or f'Kelas {target_level}'}, {periode_lbl})"

        return passed_map, repeating_map

    def get_class_students(self, db: Session, id_class: str) -> List[Any]:
        cls_obj = self.find_by_id(db, id_class)
        if not cls_obj:
            return []
        students = list(cls_obj.students)
        _, repeating_map = self._evaluate_student_grade_history(
            db, cls_obj, [s.id for s in students]
        )
        return [
            {
                "id": s.id,
                "nis": s.nis,
                "nisn": s.nisn,
                "first_name": s.first_name,
                "last_name": s.last_name,
                "gender": s.gender,
                "email": s.email,
                "phone_number": s.phone_number,
                "profile_url": s.profile_url,
                "status": s.status,
                "is_repeating": s.id in repeating_map,
                "repeating_info": repeating_map.get(s.id),
            }
            for s in students
        ]

    def add_students_to_class(
        self, db: Session, id_class: str, student_ids: List[str], force_transfer: bool = False
    ) -> List[Any]:
        cls_obj = self.find_by_id(db, id_class)
        if not cls_obj:
            raise ValueError(f"Class with id {id_class} not found")
        from domains.student.student_model import StudentModel
        from domains.classes.class_model import class_student_association, ClassModel
        from domains.schoolInformation.school_information_model import SchoolInformationModel

        # Validasi kelulusan rapor pada tingkat kelas yang sama di tahun ajaran sebelumnya
        target_level = self._extract_grade_level(cls_obj.kelas, cls_obj.name)
        passed_map, _ = self._evaluate_student_grade_history(db, cls_obj, student_ids)
        if passed_map:
            passed_students = (
                db.query(StudentModel)
                .filter(StudentModel.id.in_(list(passed_map.keys())))
                .all()
            )
            passed_labels = [
                f"{s.first_name} {s.last_name or ''}".strip() + f" [{passed_map[s.id]}]"
                for s in passed_students
            ]
            raise ValueError(
                f"Siswa berikut sudah dinyatakan lulus pada Kelas {target_level} di tahun ajaran sebelumnya sehingga tidak perlu diinput kembali ke Kelas {target_level}: {', '.join(passed_labels)}."
            )

        # Cek apakah ada siswa yang sudah terdaftar di kelas lain DALAM PERIODE YANG SAMA
        # Jika beda periode, siswa diizinkan terdaftar (tidak dianggap konflik)
        period_filter = (
            ClassModel.id_school_information == cls_obj.id_school_information
            if cls_obj.id_school_information
            else ClassModel.id_school_information.is_(None)
        )

        assoc_rows = (
            db.query(
                class_student_association.c.id_student,
                ClassModel.name,
                ClassModel.kelas,
                ClassModel.id_class,
                SchoolInformationModel.periode,
            )
            .join(ClassModel, class_student_association.c.id_class == ClassModel.id_class)
            .outerjoin(
                SchoolInformationModel,
                ClassModel.id_school_information == SchoolInformationModel.id_school_information,
            )
            .filter(class_student_association.c.id_student.in_(student_ids))
            .filter(class_student_association.c.id_class != id_class)
            .filter(period_filter)
            .all()
        )

        if assoc_rows and not force_transfer:
            conflict_names = []
            for row in assoc_rows:
                student = db.query(StudentModel).filter(StudentModel.id == row.id_student).first()
                s_name = f"{student.first_name} {student.last_name or ''}".strip() if student else row.id_student
                c_name = row.name or f"Kelas {row.kelas}"
                periode_str = f" (Periode {row.periode})" if row.periode else ""
                conflict_names.append(f"{s_name} (di {c_name}{periode_str})")
            raise ValueError(
                f"Siswa berikut sudah terdaftar di kelas lain pada periode yang sama: {', '.join(conflict_names)}. Harap konfirmasi pemindahan kelas."
            )

        # Jika force_transfer=True, keluarkan siswa dari kelas sebelumnya HANYA pada periode yang sama
        if assoc_rows and force_transfer:
            conflicting_class_ids = list({row.id_class for row in assoc_rows})
            for row in assoc_rows:
                db.execute(
                    class_student_association.delete().where(
                        class_student_association.c.id_student == row.id_student,
                        class_student_association.c.id_class.in_(conflicting_class_ids),
                    )
                )

        students = db.query(StudentModel).filter(StudentModel.id.in_(student_ids)).all()
        for s in students:
            if s not in cls_obj.students:
                cls_obj.students.append(s)
        db.commit()
        db.refresh(cls_obj)
        return list(cls_obj.students)

    def remove_student_from_class(self, db: Session, id_class: str, student_id: str) -> bool:
        cls_obj = self.find_by_id(db, id_class)
        if not cls_obj:
            raise ValueError(f"Class with id {id_class} not found")
        from domains.student.student_model import StudentModel
        student = db.query(StudentModel).filter(StudentModel.id == student_id).first()
        if student and student in cls_obj.students:
            cls_obj.students.remove(student)
            db.commit()
            return True
        return False

    def get_available_students(self, db: Session, id_class: str) -> List[Dict[str, Any]]:
        cls_obj = self.find_by_id(db, id_class)
        if not cls_obj:
            return []

        current_student_ids = [s.id for s in cls_obj.students] if cls_obj else []
        from domains.student.student_model import StudentModel
        from domains.classes.class_model import class_student_association, ClassModel
        from domains.schoolInformation.school_information_model import SchoolInformationModel

        query = db.query(StudentModel)
        if current_student_ids:
            query = query.filter(~StudentModel.id.in_(current_student_ids))
        students = query.order_by(StudentModel.first_name.asc()).all()

        # Ambil pemetaan kelas siswa HANYA untuk periode yang sama dengan kelas target
        # Jika beda periode, siswa bebas didaftarkan (tidak ada konflik)
        period_filter = (
            ClassModel.id_school_information == cls_obj.id_school_information
            if cls_obj.id_school_information
            else ClassModel.id_school_information.is_(None)
        )

        assoc_rows = (
            db.query(
                class_student_association.c.id_student,
                ClassModel.id_class,
                ClassModel.name,
                ClassModel.kelas,
                SchoolInformationModel.periode,
            )
            .join(ClassModel, class_student_association.c.id_class == ClassModel.id_class)
            .outerjoin(
                SchoolInformationModel,
                ClassModel.id_school_information == SchoolInformationModel.id_school_information,
            )
            .filter(ClassModel.id_class != id_class)
            .filter(period_filter)
            .all()
        )

        student_class_map = {
            row.id_student: {
                "id_class": row.id_class,
                "name": row.name or f"Kelas {row.kelas}",
                "kelas": row.kelas,
                "periode": row.periode,
            }
            for row in assoc_rows
        }

        passed_map, repeating_map = self._evaluate_student_grade_history(
            db, cls_obj, [s.id for s in students]
        )

        result = []
        for s in students:
            # Siswa yang sudah lulus di tingkat kelas ini pada TA sebelumnya tidak perlu diinput lagi
            if s.id in passed_map:
                continue
            curr_class = student_class_map.get(s.id)
            result.append({
                "id": s.id,
                "nis": s.nis,
                "nisn": s.nisn,
                "first_name": s.first_name,
                "last_name": s.last_name,
                "gender": s.gender,
                "email": s.email,
                "phone_number": s.phone_number,
                "profile_url": s.profile_url,
                "status": s.status,
                "current_class": curr_class,
                "is_repeating": s.id in repeating_map,
                "repeating_info": repeating_map.get(s.id),
            })
        return result

