from typing import List, Optional
from sqlalchemy.orm import Session, joinedload
from sqlalchemy import or_
from domains.parent.parent_model import ParentModel, UserParentModel
from domains.student.student_model import StudentModel


class ParentRepository:
    def find_all(
        self,
        db: Session,
        page: int = 1,
        limit: int = 10,
        search: Optional[str] = None,
    ) -> List[ParentModel]:
        q = (
            db.query(ParentModel)
            .options(joinedload(ParentModel.user), joinedload(ParentModel.students))
            .filter(ParentModel.deleted_at.is_(None))
        )
        if search:
            like = f"%{search.strip()}%"
            q = q.outerjoin(ParentModel.user).filter(
                or_(
                    ParentModel.name.ilike(like),
                    ParentModel.nik.ilike(like),
                    ParentModel.email.ilike(like),
                    ParentModel.phone_number.ilike(like),
                    UserParentModel.username.ilike(like),
                )
            )
        offset = max(0, (page - 1) * limit)
        return (
            q.order_by(ParentModel.created_at.desc())
            .offset(offset)
            .limit(limit)
            .all()
        )

    def count_all(self, db: Session, search: Optional[str] = None) -> int:
        q = db.query(ParentModel).filter(ParentModel.deleted_at.is_(None))
        if search:
            like = f"%{search.strip()}%"
            q = q.outerjoin(ParentModel.user).filter(
                or_(
                    ParentModel.name.ilike(like),
                    ParentModel.nik.ilike(like),
                    ParentModel.email.ilike(like),
                    ParentModel.phone_number.ilike(like),
                    UserParentModel.username.ilike(like),
                )
            )
        return q.count()

    def find_by_id(self, db: Session, parent_id: str) -> Optional[ParentModel]:
        return (
            db.query(ParentModel)
            .options(joinedload(ParentModel.user), joinedload(ParentModel.students))
            .filter(ParentModel.id == parent_id, ParentModel.deleted_at.is_(None))
            .first()
        )

    def find_students_by_ids(
        self, db: Session, student_ids: List[str]
    ) -> List[StudentModel]:
        if not student_ids:
            return []
        return (
            db.query(StudentModel)
            .filter(
                StudentModel.id.in_(list(set(student_ids))),
                StudentModel.deleted_at.is_(None),
            )
            .all()
        )
