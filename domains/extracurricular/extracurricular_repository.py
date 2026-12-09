from typing import List, Optional
from sqlalchemy.orm import Session, joinedload
from sqlalchemy import func
from domains.extracurricular.extracurricular_model import (
    ExtracurricularModel,
    ExtracurricularCoachModel,
    ExtracurricularParticipantModel,
    ExtracurricularTpModel,
    ExtracurricularGradeModel,
)
from domains.employee.employee_model import EmployeeModel
from domains.student.student_model import StudentModel


class ExtracurricularRepository:
    def find_all(
        self,
        db: Session,
        id_school_information: Optional[str] = None,
        semester: Optional[str] = None,
        status: Optional[str] = None,
        coach_employee_id: Optional[str] = None,
        search: Optional[str] = None,
    ) -> List[ExtracurricularModel]:
        q = db.query(ExtracurricularModel).options(
            joinedload(ExtracurricularModel.category_extra),
            joinedload(ExtracurricularModel.school_information),
            joinedload(ExtracurricularModel.coaches).joinedload(
                ExtracurricularCoachModel.employee
            ),
        )
        if id_school_information:
            q = q.filter(
                ExtracurricularModel.id_school_information == id_school_information
            )
        if semester:
            q = q.filter(ExtracurricularModel.semester == semester.lower())
        if status:
            q = q.filter(ExtracurricularModel.status == status.lower())
        if coach_employee_id:
            q = q.join(ExtracurricularModel.coaches).filter(
                ExtracurricularCoachModel.id_employee == coach_employee_id
            )
        if search:
            like = f"%{search.strip()}%"
            q = q.filter(ExtracurricularModel.nama_ekstra.ilike(like))
        return q.order_by(ExtracurricularModel.nama_ekstra.asc()).all()

    def find_by_id(
        self, db: Session, id_extracurricular: str, for_update: bool = False
    ) -> Optional[ExtracurricularModel]:
        q = db.query(ExtracurricularModel).options(
            joinedload(ExtracurricularModel.category_extra),
            joinedload(ExtracurricularModel.school_information),
            joinedload(ExtracurricularModel.coaches).joinedload(
                ExtracurricularCoachModel.employee
            ),
        ).filter(ExtracurricularModel.id_extracurricular == id_extracurricular)
        if for_update:
            q = q.with_for_update()
        return q.first()

    def count_active_participants(self, db: Session, id_extracurricular: str) -> int:
        return (
            db.query(func.count(ExtracurricularParticipantModel.id))
            .filter(
                ExtracurricularParticipantModel.id_extracurricular == id_extracurricular,
                ExtracurricularParticipantModel.status == "aktif",
            )
            .scalar()
            or 0
        )

    def find_employee_by_user_id(
        self, db: Session, user_id: str
    ) -> Optional[EmployeeModel]:
        return (
            db.query(EmployeeModel)
            .filter(
                EmployeeModel.user_id == user_id,
                EmployeeModel.deleted_at.is_(None),
            )
            .first()
        )

    def find_student_by_user_id(
        self, db: Session, user_id: str
    ) -> Optional[StudentModel]:
        return (
            db.query(StudentModel)
            .filter(
                StudentModel.user_id == user_id,
                StudentModel.deleted_at.is_(None),
            )
            .first()
        )

    def is_coach(
        self, db: Session, id_extracurricular: str, id_employee: str
    ) -> bool:
        return (
            db.query(ExtracurricularCoachModel)
            .filter(
                ExtracurricularCoachModel.id_extracurricular == id_extracurricular,
                ExtracurricularCoachModel.id_employee == id_employee,
            )
            .first()
            is not None
        )

    def find_participants(
        self, db: Session, id_extracurricular: str
    ) -> List[ExtracurricularParticipantModel]:
        return (
            db.query(ExtracurricularParticipantModel)
            .options(
                joinedload(ExtracurricularParticipantModel.student),
                joinedload(ExtracurricularParticipantModel.grades).joinedload(
                    ExtracurricularGradeModel.tp
                ),
            )
            .filter(
                ExtracurricularParticipantModel.id_extracurricular == id_extracurricular
            )
            .order_by(ExtracurricularParticipantModel.tanggal_daftar.desc())
            .all()
        )

    def find_participant_record(
        self, db: Session, id_extracurricular: str, id_student: str
    ) -> Optional[ExtracurricularParticipantModel]:
        return (
            db.query(ExtracurricularParticipantModel)
            .filter(
                ExtracurricularParticipantModel.id_extracurricular == id_extracurricular,
                ExtracurricularParticipantModel.id_student == id_student,
            )
            .first()
        )

    def find_participant_by_id(
        self, db: Session, id_participant: str
    ) -> Optional[ExtracurricularParticipantModel]:
        return (
            db.query(ExtracurricularParticipantModel)
            .options(joinedload(ExtracurricularParticipantModel.student))
            .filter(ExtracurricularParticipantModel.id == id_participant)
            .first()
        )

    def find_student_participations(
        self, db: Session, id_student: str
    ) -> List[ExtracurricularParticipantModel]:
        return (
            db.query(ExtracurricularParticipantModel)
            .options(
                joinedload(ExtracurricularParticipantModel.extracurricular).joinedload(
                    ExtracurricularModel.category_extra
                ),
                joinedload(ExtracurricularParticipantModel.extracurricular).joinedload(
                    ExtracurricularModel.school_information
                ),
                joinedload(ExtracurricularParticipantModel.extracurricular)
                .joinedload(ExtracurricularModel.coaches)
                .joinedload(ExtracurricularCoachModel.employee),
                joinedload(ExtracurricularParticipantModel.grades).joinedload(
                    ExtracurricularGradeModel.tp
                ),
                joinedload(ExtracurricularParticipantModel.grades).joinedload(
                    ExtracurricularGradeModel.inputter
                ),
            )
            .filter(ExtracurricularParticipantModel.id_student == id_student)
            .order_by(ExtracurricularParticipantModel.tanggal_daftar.desc())
            .all()
        )

    def find_tps(
        self, db: Session, id_extracurricular: str
    ) -> List[ExtracurricularTpModel]:
        return (
            db.query(ExtracurricularTpModel)
            .filter(ExtracurricularTpModel.id_extracurricular == id_extracurricular)
            .order_by(ExtracurricularTpModel.created_at.asc())
            .all()
        )

    def find_tp_by_id(
        self, db: Session, id_tp: str
    ) -> Optional[ExtracurricularTpModel]:
        return (
            db.query(ExtracurricularTpModel)
            .filter(ExtracurricularTpModel.id == id_tp)
            .first()
        )

    def find_grade_by_participant(
        self, db: Session, id_participant: str
    ) -> Optional[ExtracurricularGradeModel]:
        return (
            db.query(ExtracurricularGradeModel)
            .filter(ExtracurricularGradeModel.id_participant == id_participant)
            .first()
        )
