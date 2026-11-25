from typing import Any, Dict, List, Optional

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, joinedload

from common.base.baseMysql import BaseMySQLService
from domains.classes.class_model import ClassModel
from domains.classroom.classroom_model import ClassRoomModel
from domains.employee.employee_model import EmployeeModel
from domains.users.user_model import UserModel
from domains.schoolInformation.school_information_model import SchoolInformationModel
from domains.subject.subject_model import SchoolSubjectModel
from domains.teacherSubject.teacher_subject_model import TeacherSubjectModel


class TeachingRepository(BaseMySQLService[TeacherSubjectModel]):
    """Query khusus tabel pengajar (teacher_subjects + classrooms).

    Semua query memakai eager loading supaya serialisasi di service tidak
    memicu N+1 query dan tidak bergantung pada lazy loading setelah commit.
    """

    def __init__(self):
        super().__init__(TeacherSubjectModel)

    # ── Read ──────────────────────────────────────────────────────────────────

    def find_all_teaching(self, db: Session) -> List[TeacherSubjectModel]:
        stmt = (
            select(TeacherSubjectModel)
            .options(
                joinedload(TeacherSubjectModel.teacher)
                .joinedload(EmployeeModel.user)
                .joinedload(UserModel.roles),
                joinedload(TeacherSubjectModel.subject),
                joinedload(TeacherSubjectModel.classrooms).joinedload(
                    ClassRoomModel.class_
                ),
                joinedload(TeacherSubjectModel.classrooms).joinedload(
                    ClassRoomModel.school_information
                ),
            )
            .order_by(TeacherSubjectModel.created_at.asc())
        )
        return list(db.scalars(stmt).unique().all())

    def find_teacher_subject(
        self, db: Session, id_teacher: str, id_subject: str
    ) -> Optional[TeacherSubjectModel]:
        stmt = select(TeacherSubjectModel).where(
            TeacherSubjectModel.id_teacher == id_teacher,
            TeacherSubjectModel.id_subject == id_subject,
            TeacherSubjectModel.deleted_at.is_(None),
        )
        return db.scalars(stmt).first()

    def count_subjects(
        self, db: Session, id_teacher: str, exclude_id: Optional[str] = None
    ) -> int:
        stmt = (
            select(func.count())
            .select_from(TeacherSubjectModel)
            .where(
                TeacherSubjectModel.id_teacher == id_teacher,
                TeacherSubjectModel.deleted_at.is_(None),
            )
        )
        if exclude_id:
            stmt = stmt.where(TeacherSubjectModel.id_teacher_subject != exclude_id)
        return db.scalar(stmt) or 0

    def find_classroom(
        self, db: Session, id_class_room: str
    ) -> Optional[ClassRoomModel]:
        stmt = (
            select(ClassRoomModel)
            .options(
                joinedload(ClassRoomModel.teacher_subject).joinedload(
                    TeacherSubjectModel.teacher
                ),
                joinedload(ClassRoomModel.teacher_subject).joinedload(
                    TeacherSubjectModel.subject
                ),
                joinedload(ClassRoomModel.class_),
                joinedload(ClassRoomModel.school_information),
            )
            .where(ClassRoomModel.id_class_room == id_class_room)
        )
        return db.scalars(stmt).unique().first()

    def find_duplicate_classroom(
        self,
        db: Session,
        id_teacher_subject: str,
        id_class: str,
        id_school_information: str,
        exclude_id: Optional[str] = None,
    ) -> Optional[ClassRoomModel]:
        stmt = select(ClassRoomModel).where(
            ClassRoomModel.id_teacher_subject == id_teacher_subject,
            ClassRoomModel.id_class == id_class,
            ClassRoomModel.id_school_information == id_school_information,
        )
        if exclude_id:
            stmt = stmt.where(ClassRoomModel.id_class_room != exclude_id)
        return db.scalars(stmt).first()

    def count_classrooms(
        self, db: Session, id_teacher_subject: str
    ) -> int:
        stmt = (
            select(func.count())
            .select_from(ClassRoomModel)
            .where(ClassRoomModel.id_teacher_subject == id_teacher_subject)
        )
        return db.scalar(stmt) or 0

    def list_periods(self, db: Session) -> List[SchoolInformationModel]:
        stmt = (
            select(SchoolInformationModel)
            .where(
                SchoolInformationModel.periode.is_not(None),
                SchoolInformationModel.periode != "",
            )
            .order_by(SchoolInformationModel.periode.desc())
        )
        records = list(db.scalars(stmt).all())

        # Satu periode bisa punya beberapa record sekolah; ambil yang aktif lebih dulu.
        unique: Dict[str, SchoolInformationModel] = {}
        for record in records:
            current = unique.get(record.periode)
            if current is None or (record.status and not current.status):
                unique[record.periode] = record
        return list(unique.values())

    def search_teachers(
        self, db: Session, keyword: str
    ) -> List[EmployeeModel]:
        pattern = f"%{keyword.strip()}%"
        stmt = (
            select(EmployeeModel)
            .where(
                EmployeeModel.deleted_at.is_(None),
                or_(
                    EmployeeModel.first_name.ilike(pattern),
                    EmployeeModel.last_name.ilike(pattern),
                    EmployeeModel.niy.ilike(pattern),
                ),
            )
            .order_by(EmployeeModel.first_name.asc())
        )
        return list(db.scalars(stmt).all())

    # ── Write ─────────────────────────────────────────────────────────────────

    def create_teacher_subject(self, db: Session, payload: Dict[str, Any]):
        obj = TeacherSubjectModel(**payload)
        db.add(obj)
        db.commit()
        db.refresh(obj)
        return obj

    def create_classroom(self, db: Session, payload: Dict[str, Any]):
        obj = ClassRoomModel(**payload)
        db.add(obj)
        db.commit()
        db.refresh(obj)
        return obj

    def save_classroom(self, db: Session, room: ClassRoomModel, payload: Dict[str, Any]):
        for key, value in payload.items():
            if value is not None and hasattr(room, key):
                setattr(room, key, value)
        db.add(room)
        db.commit()
        db.refresh(room)
        return room

    def save_teacher_subject(
        self, db: Session, record: TeacherSubjectModel, payload: Dict[str, Any]
    ):
        for key, value in payload.items():
            if value is not None and hasattr(record, key):
                setattr(record, key, value)
        db.add(record)
        db.commit()
        db.refresh(record)
        return record

    def delete_record(self, db: Session, record) -> None:
        db.delete(record)
        db.commit()

    # ── Lookup helper (validasi) ──────────────────────────────────────────────

    def get_employee(self, db: Session, id_employee: str) -> Optional[EmployeeModel]:
        return db.get(EmployeeModel, id_employee)

    def get_subject(self, db: Session, id_subject: str) -> Optional[SchoolSubjectModel]:
        return db.get(SchoolSubjectModel, id_subject)

    def get_class(self, db: Session, id_class: str) -> Optional[ClassModel]:
        return db.get(ClassModel, id_class)

    def get_school_information(
        self, db: Session, id_school_information: str
    ) -> Optional[SchoolInformationModel]:
        return db.get(SchoolInformationModel, id_school_information)

    def get_subject_by_id(self, db: Session, id_subject: str):
        return self.get_subject(db, id_subject)
