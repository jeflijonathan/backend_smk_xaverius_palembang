from typing import Any, Dict, List, Optional
from sqlalchemy.orm import Session
from domains.auth.auth_service import hash_password
from domains.parent.parent_model import ParentModel, UserParentModel
from domains.parent.parent_repository import ParentRepository
from domains.parent.dto.parent_dto import CreateParentDTO, UpdateParentDTO


class ParentService:
    def __init__(self):
        self.repo = ParentRepository()

    def serialize_parent(self, p: ParentModel) -> Dict[str, Any]:
        return {
            "id": p.id,
            "user_id": p.user_id,
            "username": p.user.username if p.user else "",
            "name": p.name,
            "email": p.email,
            "phone_number": p.phone_number,
            "nik": p.nik,
            "occupation": p.occupation,
            "income": p.income,
            "students": [
                {
                    "id": s.id,
                    "nis": s.nis,
                    "nisn": s.nisn,
                    "first_name": s.first_name,
                    "last_name": s.last_name,
                }
                for s in (p.students or [])
                if s.deleted_at is None
            ],
            "created_at": str(p.created_at) if p.created_at else None,
            "updated_at": str(p.updated_at) if p.updated_at else None,
        }

    def get_all(
        self,
        db: Session,
        page: int = 1,
        limit: int = 10,
        search: Optional[str] = None,
    ) -> Dict[str, Any]:
        items = self.repo.find_all(db, page=page, limit=limit, search=search)
        total = self.repo.count_all(db, search=search)
        return {
            "data": [self.serialize_parent(p) for p in items],
            "total": total,
        }

    def get_by_id(self, db: Session, parent_id: str) -> Dict[str, Any]:
        p = self.repo.find_by_id(db, parent_id)
        if not p:
            raise ValueError("Data orang tua tidak ditemukan.")
        return self.serialize_parent(p)

    def create(self, db: Session, data: CreateParentDTO) -> Dict[str, Any]:
        uname = data.username.strip()
        if db.query(UserParentModel).filter(UserParentModel.username == uname).first():
            raise ValueError("Username sudah digunakan oleh akun orang tua lain.")
        if data.email and data.email.strip():
            if db.query(ParentModel).filter(ParentModel.email == data.email.strip()).first():
                raise ValueError("Email sudah digunakan oleh orang tua lain.")
        if data.nik and data.nik.strip():
            if db.query(ParentModel).filter(ParentModel.nik == data.nik.strip()).first():
                raise ValueError("NIK sudah digunakan oleh orang tua lain.")

        user_parent = UserParentModel(
            username=uname,
            password=hash_password(data.password),
        )
        db.add(user_parent)
        db.flush()

        linked_students = self.repo.find_students_by_ids(db, data.student_ids)

        parent = ParentModel(
            user_id=user_parent.id,
            name=data.name.strip(),
            email=data.email.strip() if data.email else None,
            phone_number=data.phone_number.strip() if data.phone_number else None,
            nik=data.nik.strip() if data.nik else None,
            occupation=data.occupation.strip() if data.occupation else None,
            income=data.income.strip() if data.income else None,
            students=linked_students,
        )
        db.add(parent)
        db.commit()
        created = self.repo.find_by_id(db, parent.id)
        return self.serialize_parent(created)

    def update(
        self, db: Session, parent_id: str, data: UpdateParentDTO
    ) -> Dict[str, Any]:
        parent = self.repo.find_by_id(db, parent_id)
        if not parent:
            raise ValueError("Data orang tua tidak ditemukan.")

        if data.username is not None and parent.user:
            uname = data.username.strip()
            dup = (
                db.query(UserParentModel)
                .filter(
                    UserParentModel.username == uname,
                    UserParentModel.id != parent.user_id,
                )
                .first()
            )
            if dup:
                raise ValueError("Username sudah digunakan oleh akun orang tua lain.")
            parent.user.username = uname

        if data.password and data.password.strip() and parent.user:
            parent.user.password = hash_password(data.password.strip())

        if data.email is not None:
            em = data.email.strip() or None
            if em:
                dup = (
                    db.query(ParentModel)
                    .filter(ParentModel.email == em, ParentModel.id != parent.id)
                    .first()
                )
                if dup:
                    raise ValueError("Email sudah digunakan oleh orang tua lain.")
            parent.email = em

        if data.nik is not None:
            nk = data.nik.strip() or None
            if nk:
                dup = (
                    db.query(ParentModel)
                    .filter(ParentModel.nik == nk, ParentModel.id != parent.id)
                    .first()
                )
                if dup:
                    raise ValueError("NIK sudah digunakan oleh orang tua lain.")
            parent.nik = nk

        if data.name is not None:
            parent.name = data.name.strip()
        if data.phone_number is not None:
            parent.phone_number = data.phone_number.strip() or None
        if data.occupation is not None:
            parent.occupation = data.occupation.strip() or None
        if data.income is not None:
            parent.income = data.income.strip() or None

        if data.student_ids is not None:
            parent.students = self.repo.find_students_by_ids(db, data.student_ids)

        db.commit()
        updated = self.repo.find_by_id(db, parent_id)
        return self.serialize_parent(updated)

    def delete(self, db: Session, parent_id: str) -> None:
        parent = self.repo.find_by_id(db, parent_id)
        if not parent:
            raise ValueError("Data orang tua tidak ditemukan.")
        user_parent = parent.user
        db.delete(parent)
        if user_parent:
            db.delete(user_parent)
        db.commit()
