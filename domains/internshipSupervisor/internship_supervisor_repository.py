from typing import List, Optional
from sqlalchemy import or_
from sqlalchemy.orm import Session
from domains.internshipSupervisor.internship_supervisor_model import InternshipSupervisorModel


class InternshipSupervisorRepository:
    def _base_query(self, db: Session, search: Optional[str] = None):
        q = db.query(InternshipSupervisorModel)
        if search and search.strip():
            term = f"%{search.strip()}%"
            q = q.filter(
                or_(
                    InternshipSupervisorModel.username.ilike(term),
                    InternshipSupervisorModel.email.ilike(term),
                    InternshipSupervisorModel.nama_iduka.ilike(term),
                    InternshipSupervisorModel.bidang_usaha.ilike(term),
                    InternshipSupervisorModel.nama_pimpinan.ilike(term),
                    InternshipSupervisorModel.nama_pembimbing_1.ilike(term),
                    InternshipSupervisorModel.nama_pembimbing_2.ilike(term),
                )
            )
        return q

    def find_all(
        self,
        db: Session,
        page: int = 1,
        limit: int = 10,
        search: Optional[str] = None,
    ) -> List[InternshipSupervisorModel]:
        offset = max(0, (page - 1) * limit)
        return (
            self._base_query(db, search=search)
            .order_by(InternshipSupervisorModel.created_at.desc())
            .offset(offset)
            .limit(limit)
            .all()
        )

    def count_all(self, db: Session, search: Optional[str] = None) -> int:
        return self._base_query(db, search=search).count()

    def find_by_id(self, db: Session, supervisor_id: str) -> Optional[InternshipSupervisorModel]:
        return (
            db.query(InternshipSupervisorModel)
            .filter(InternshipSupervisorModel.id == supervisor_id)
            .first()
        )
