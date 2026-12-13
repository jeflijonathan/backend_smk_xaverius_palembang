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

