from typing import List, Optional, Dict, Any
from sqlalchemy.orm import Session
from sqlalchemy import select
from domains.classes.class_repository import ClassRepository
from domains.classes.class_model import ClassModel, ClassDetailModel
from domains.classes.dto.class_dto import ClassCreate, ClassUpdate, ClassDetailCreate


class ClassService:
    def __init__(self):
        self.repo = ClassRepository()

    def get_all(
        self,
        db: Session,
        where: Optional[Dict[str, Any]] = None,
        paginator: Optional[Dict[str, Any]] = None,
    ) -> List:
        search = paginator.get("value") if paginator else None
        sort = paginator.get("sort") if paginator else None
        order_by = paginator.get("order_by") if paginator else None
        return self.repo.find_all(
            db,
            where=where,
            paginator=paginator,
            search=search,
            sort=sort,
            order_by=order_by,
        )

    def count_all(
        self,
        db: Session,
        where: Optional[Dict[str, Any]] = None,
        search: Optional[str] = None,
    ) -> int:
        return self.repo.count_all(db, where=where, search=search)

    def get_by_id(self, db: Session, id_class: str) -> Optional[object]:
        return self.repo.find_by_id(db, id_class)

    def _validate_unique_guardian(
        self,
        db: Session,
        guardian_id: Optional[str],
        school_info_id: Optional[str],
        exclude_class_id: Optional[str] = None,
    ):
        if not guardian_id:
            return

        # Cek di detail_kelas terlebih dahulu (berdasarkan periode)
        if school_info_id:
            det_stmt = select(ClassDetailModel).where(
                ClassDetailModel.id_class_guardian == guardian_id,
                ClassDetailModel.id_school_information == school_info_id,
            )
            if exclude_class_id:
                det_stmt = det_stmt.where(ClassDetailModel.id_class != exclude_class_id)
            existing_det = db.scalars(det_stmt).first()
            if existing_det:
                cls_obj = db.query(ClassModel).filter(ClassModel.id_class == existing_det.id_class).first()
                class_name = (cls_obj.name or cls_obj.kelas) if cls_obj else "lain"
                raise ValueError(
                    f"Guru ini sudah menjadi wali kelas untuk kelas '{class_name}'. Setiap guru hanya dapat menjadi wali kelas untuk 1 kelas."
                )

        stmt = select(ClassModel).where(ClassModel.id_class_guardian == guardian_id)
        if school_info_id:
            stmt = stmt.where(ClassModel.id_school_information == school_info_id)
        if exclude_class_id:
            stmt = stmt.where(ClassModel.id_class != exclude_class_id)

        existing = db.scalars(stmt).first()
        if existing:
            class_name = existing.name or existing.kelas or "lain"
            raise ValueError(
                f"Guru ini sudah menjadi wali kelas untuk kelas '{class_name}'. Setiap guru hanya dapat menjadi wali kelas untuk 1 kelas."
            )

    def _upsert_class_detail(
        self,
        db: Session,
        id_class: str,
        id_school_information: Optional[str],
        id_class_guardian: Optional[str],
    ) -> Optional[ClassDetailModel]:
        if not id_school_information:
            return None
        det = (
            db.query(ClassDetailModel)
            .filter(
                ClassDetailModel.id_class == id_class,
                ClassDetailModel.id_school_information == id_school_information,
            )
            .first()
        )
        if det:
            det.id_class_guardian = id_class_guardian
        else:
            det = ClassDetailModel(
                id_class=id_class,
                id_school_information=id_school_information,
                id_class_guardian=id_class_guardian,
            )
            db.add(det)
        db.commit()
        db.refresh(det)
        return det

    def create(self, db: Session, data: ClassCreate):
        payload = data.dict()
        if not payload.get("name") and payload.get("kelas"):
            payload["name"] = payload.get("kelas")
        elif not payload.get("kelas") and payload.get("name"):
            payload["kelas"] = payload.get("name")

        # Cek apakah master kelas (name, kelas, id_major) sudah ada agar tidak duplikasi
        existing_master = (
            db.query(ClassModel)
            .filter(
                ClassModel.name.ilike((payload.get("name") or "").strip()),
                ClassModel.id_major == payload.get("id_major"),
                ClassModel.deleted_at.is_(None),
            )
            .first()
        )

        self._validate_unique_guardian(
            db,
            guardian_id=payload.get("id_class_guardian"),
            school_info_id=payload.get("id_school_information"),
            exclude_class_id=existing_master.id_class if existing_master else None,
        )

        if existing_master:
            if not payload.get("id_school_information"):
                raise ValueError(
                    f"Master kelas '{existing_master.name}' untuk jurusan ini sudah terdaftar."
                )
            # Jangan buat duplikat di table classes; cukup tambahkan/update detail_kelas untuk periode ini
            self._upsert_class_detail(
                db,
                id_class=existing_master.id_class,
                id_school_information=payload.get("id_school_information"),
                id_class_guardian=payload.get("id_class_guardian"),
            )
            if payload.get("id_class_guardian") is not None:
                existing_master.id_class_guardian = payload.get("id_class_guardian")
            if payload.get("id_school_information") is not None:
                existing_master.id_school_information = payload.get("id_school_information")
            if payload.get("floor") is not None:
                existing_master.floor = payload.get("floor")
            db.commit()
            return self.get_by_id(db, existing_master.id_class)

        created = self.repo.create(db, payload)
        if created and payload.get("id_school_information"):
            self._upsert_class_detail(
                db,
                id_class=created.id_class,
                id_school_information=payload.get("id_school_information"),
                id_class_guardian=payload.get("id_class_guardian"),
            )
        return self.get_by_id(db, created.id_class) if created else created

    def update(self, db: Session, id_class: str, data: ClassUpdate):
        payload = data.dict(exclude_unset=True)
        if "kelas" in payload and not payload.get("name"):
            payload["name"] = payload.get("kelas")

        existing_class = self.get_by_id(db, id_class)
        school_info_id = payload.get("id_school_information") or (
            existing_class.id_school_information if existing_class else None
        )

        if "id_class_guardian" in payload:
            self._validate_unique_guardian(
                db,
                guardian_id=payload.get("id_class_guardian"),
                school_info_id=school_info_id,
                exclude_class_id=id_class,
            )

        updated = self.repo.update(db, {"id_class": id_class}, payload)
        if updated and school_info_id and ("id_class_guardian" in payload or "id_school_information" in payload):
            guardian_id = payload.get("id_class_guardian") if "id_class_guardian" in payload else updated.id_class_guardian
            self._upsert_class_detail(
                db,
                id_class=id_class,
                id_school_information=school_info_id,
                id_class_guardian=guardian_id,
            )
        return self.get_by_id(db, id_class) if updated else updated

    def get_details(self, db: Session, id_class: str) -> List[ClassDetailModel]:
        return (
            db.query(ClassDetailModel)
            .filter(ClassDetailModel.id_class == id_class)
            .all()
        )

    def upsert_detail(self, db: Session, id_class: str, data: ClassDetailCreate) -> ClassDetailModel:
        cls_obj = self.get_by_id(db, id_class)
        if not cls_obj:
            raise ValueError("Master kelas tidak ditemukan.")
        self._validate_unique_guardian(
            db,
            guardian_id=data.id_class_guardian,
            school_info_id=data.id_school_information,
            exclude_class_id=id_class,
        )
        return self._upsert_class_detail(
            db,
            id_class=id_class,
            id_school_information=data.id_school_information,
            id_class_guardian=data.id_class_guardian,
        )

    def delete_detail(self, db: Session, id_detail_kelas: str) -> bool:
        det = db.query(ClassDetailModel).filter(ClassDetailModel.id_detail_kelas == id_detail_kelas).first()
        if not det:
            return False
        cls_obj = db.query(ClassModel).filter(ClassModel.id_class == det.id_class).first()
        if cls_obj and cls_obj.id_school_information == det.id_school_information:
            cls_obj.id_school_information = None
            cls_obj.id_class_guardian = None
        db.delete(det)
        db.commit()
        return True

    def delete(self, db: Session, id_class: str):
        return self.repo.delete(db, {"id_class": id_class})

    def get_class_students(self, db: Session, id_class: str):
        return self.repo.get_class_students(db, id_class)

    def add_students_to_class(
        self, db: Session, id_class: str, student_ids: List[str], force_transfer: bool = False
    ):
        return self.repo.add_students_to_class(
            db, id_class, student_ids, force_transfer=force_transfer
        )

    def remove_student_from_class(self, db: Session, id_class: str, student_id: str):
        return self.repo.remove_student_from_class(db, id_class, student_id)

    def get_available_students(self, db: Session, id_class: str):
        return self.repo.get_available_students(db, id_class)

    def _get_guardian_class_ids(
        self,
        db: Session,
        emp_id: str,
        id_school_information: Optional[str] = None,
    ) -> set:
        from domains.classes.class_model import ClassModel, ClassDetailModel

        ids = set()
        q_direct = db.query(ClassModel.id_class).filter(
            ClassModel.id_class_guardian == emp_id
        )
        if id_school_information:
            q_direct = q_direct.filter(
                ClassModel.id_school_information == id_school_information
            )
        for (cid,) in q_direct.all():
            ids.add(cid)

        q_detail = db.query(ClassDetailModel.id_class).filter(
            ClassDetailModel.id_class_guardian == emp_id
        )
        if id_school_information:
            q_detail = q_detail.filter(
                ClassDetailModel.id_school_information == id_school_information
            )
        for (cid,) in q_detail.all():
            ids.add(cid)
        return ids

    def get_my_guardian_classes(
        self,
        db: Session,
        user_payload: dict,
        id_school_information: Optional[str] = None,
    ):
        from domains.employee.employee_model import EmployeeModel
        from domains.classes.class_model import ClassModel
        from domains.users.user_model import UserModel

        user_id = str(user_payload.get("sub") or "")
        emp = db.query(EmployeeModel).filter(EmployeeModel.user_id == user_id).first()
        if not emp:
            return []

        guardian_ids = self._get_guardian_class_ids(db, emp.id, id_school_information)
        if not guardian_ids:
            return []

        classes = (
            db.query(ClassModel)
            .filter(ClassModel.id_class.in_(list(guardian_ids)))
            .order_by(ClassModel.name.asc())
            .all()
        )

        # Kumpulkan semua user_id siswa di kelas perwalian
        all_user_ids = set()
        for c in classes:
            for s in (c.students or []):
                if s.user_id:
                    all_user_ids.add(s.user_id)

        user_roles_map = {}
        if all_user_ids:
            users = (
                db.query(UserModel)
                .filter(UserModel.id.in_(list(all_user_ids)))
                .all()
            )
            for u in users:
                user_roles_map[u.id] = [
                    str(r.name).strip().lower() for r in (u.roles or []) if r.name
                ]

        result = []
        for c in classes:
            students_data = []
            sorted_students = sorted(
                list(c.students or []),
                key=lambda s: f"{s.first_name or ''} {s.last_name or ''}".strip().upper(),
            )
            for s in sorted_students:
                roles_list = user_roles_map.get(s.user_id, [])
                students_data.append(
                    {
                        "id": s.id,
                        "nis": s.nis or "-",
                        "nisn": s.nisn or "-",
                        "first_name": s.first_name or "",
                        "last_name": s.last_name or "",
                        "gender": s.gender,
                        "email": s.email,
                        "phone_number": s.phone_number,
                        "profile_url": s.profile_url,
                        "status": s.status,
                        "roles": roles_list,
                        "is_pengurus_kelas": "pengurus_kelas" in roles_list,
                    }
                )
            result.append(
                {
                    "id_class": c.id_class,
                    "name": c.name or f"Kelas {c.kelas or ''}".strip(),
                    "kelas": c.kelas,
                    "id_school_information": c.id_school_information,
                    "periode": c.school_information.periode if c.school_information else "-",
                    "major_name": c.major.name if c.major else "-",
                    "total_students": len(students_data),
                    "pengurus_count": sum(1 for st in students_data if st["is_pengurus_kelas"]),
                    "students": students_data,
                }
            )
        return result

    def set_student_pengurus_kelas(
        self,
        db: Session,
        id_class: str,
        student_id: str,
        is_pengurus_kelas: bool,
        user_payload: dict,
    ):
        import uuid as _uuid
        from domains.employee.employee_model import EmployeeModel
        from domains.classes.class_model import class_student_association
        from domains.student.student_model import StudentModel
        from domains.users.user_model import UserModel
        from domains.auth.role_model import RoleModel

        user_id = str(user_payload.get("sub") or "")
        emp = db.query(EmployeeModel).filter(EmployeeModel.user_id == user_id).first()
        if not emp:
            raise PermissionError("Data pegawai guru tidak ditemukan.")

        guardian_ids = self._get_guardian_class_ids(db, emp.id)
        if id_class not in guardian_ids:
            raise PermissionError("Anda bukan wali kelas pada kelas ini.")

        enrolled = db.execute(
            class_student_association.select().where(
                class_student_association.c.id_class == id_class,
                class_student_association.c.id_student == student_id,
            )
        ).first()
        if not enrolled:
            raise ValueError("Siswa tidak terdaftar pada kelas perwalian Anda.")

        student = db.query(StudentModel).filter(StudentModel.id == student_id).first()
        if not student or not student.user_id:
            raise ValueError("Akun user siswa tidak ditemukan.")

        user = db.query(UserModel).filter(UserModel.id == student.user_id).first()
        if not user:
            raise ValueError("Akun user siswa tidak ditemukan.")

        pk_role = db.query(RoleModel).filter(RoleModel.name == "pengurus_kelas").first()
        if not pk_role:
            pk_role = RoleModel(id=str(_uuid.uuid4()), name="pengurus_kelas")
            db.add(pk_role)
            db.flush()

        current_role_names = {str(r.name).strip().lower() for r in (user.roles or []) if r.name}
        if is_pengurus_kelas:
            if "pengurus_kelas" not in current_role_names:
                user.roles.append(pk_role)
        else:
            user.roles = [
                r for r in (user.roles or []) if str(r.name).strip().lower() != "pengurus_kelas"
            ]

        db.commit()
        db.refresh(user)
        updated_roles = [str(r.name).strip().lower() for r in (user.roles or []) if r.name]
        return {
            "id_student": student.id,
            "id_class": id_class,
            "is_pengurus_kelas": "pengurus_kelas" in updated_roles,
            "roles": updated_roles,
        }

