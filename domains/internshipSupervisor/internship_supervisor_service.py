from typing import Any, Dict, Optional
from sqlalchemy.orm import Session
from domains.auth.auth_service import hash_password
from domains.internshipSupervisor.internship_supervisor_model import InternshipSupervisorModel
from domains.internshipSupervisor.internship_supervisor_repository import InternshipSupervisorRepository
from domains.internshipSupervisor.dto.internship_supervisor_dto import (
    CreateInternshipSupervisorDTO,
    UpdateInternshipSupervisorDTO,
)


class InternshipSupervisorService:
    def __init__(self):
        self.repo = InternshipSupervisorRepository()

    def serialize(self, item: InternshipSupervisorModel) -> Dict[str, Any]:
        guru_name = None
        if item.guru_pembimbing:
            guru_name = f"{item.guru_pembimbing.first_name or ''} {item.guru_pembimbing.last_name or ''}".strip() or None
        return {
            "id": item.id,
            "username": item.username,
            "email": item.email,
            "nama_iduka": item.nama_iduka,
            "pembimbing_iduka": item.pembimbing_iduka or item.nama_pembimbing_1,
            "bidang_usaha": item.bidang_usaha,
            "alamat": item.alamat,
            "nomor_telepon": item.nomor_telepon,
            "nama_pimpinan": item.nama_pimpinan,
            "id_guru": item.id_guru,
            "guru_pembimbing_name": guru_name,
            "nama_pembimbing_1": item.nama_pembimbing_1,
            "nama_pembimbing_2": item.nama_pembimbing_2,
            "status": bool(item.status),
            "created_at": str(item.created_at) if item.created_at else None,
            "updated_at": str(item.updated_at) if item.updated_at else None,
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
            "data": [self.serialize(x) for x in items],
            "total": total,
        }

    def get_by_id(self, db: Session, supervisor_id: str) -> Dict[str, Any]:
        item = self.repo.find_by_id(db, supervisor_id)
        if not item:
            raise ValueError("Data pembimbing kerja praktik tidak ditemukan.")
        return self.serialize(item)

    def create(self, db: Session, data: CreateInternshipSupervisorDTO) -> Dict[str, Any]:
        uname = data.username.strip()
        if db.query(InternshipSupervisorModel).filter(InternshipSupervisorModel.username == uname).first():
            raise ValueError(f"Username '{uname}' sudah digunakan.")

        email_val = data.email.strip() if data.email and data.email.strip() else None
        if email_val and db.query(InternshipSupervisorModel).filter(InternshipSupervisorModel.email == email_val).first():
            raise ValueError(f"Email '{email_val}' sudah digunakan.")

        pembimbing_iduka_val = (
            data.pembimbing_iduka.strip()
            if data.pembimbing_iduka and data.pembimbing_iduka.strip()
            else (data.nama_pembimbing_1.strip() if data.nama_pembimbing_1 and data.nama_pembimbing_1.strip() else None)
        )
        id_guru_val = data.id_guru.strip() if data.id_guru and data.id_guru.strip() else None

        record = InternshipSupervisorModel(
            username=uname,
            email=email_val,
            password=hash_password(data.password),
            nama_iduka=data.nama_iduka.strip(),
            pembimbing_iduka=pembimbing_iduka_val,
            bidang_usaha=data.bidang_usaha.strip(),
            alamat=data.alamat.strip(),
            nomor_telepon=data.nomor_telepon.strip(),
            nama_pimpinan=data.nama_pimpinan.strip(),
            id_guru=id_guru_val,
            nama_pembimbing_1=(data.nama_pembimbing_1.strip() if data.nama_pembimbing_1 and data.nama_pembimbing_1.strip() else pembimbing_iduka_val),
            nama_pembimbing_2=data.nama_pembimbing_2.strip() if data.nama_pembimbing_2 and data.nama_pembimbing_2.strip() else None,
            status=bool(data.status),
        )
        db.add(record)
        db.commit()
        db.refresh(record)
        return self.serialize(record)

    def update(
        self,
        db: Session,
        supervisor_id: str,
        data: UpdateInternshipSupervisorDTO,
    ) -> Dict[str, Any]:
        record = self.repo.find_by_id(db, supervisor_id)
        if not record:
            raise ValueError("Data pembimbing kerja praktik tidak ditemukan.")

        if data.username is not None:
            uname = data.username.strip()
            existing = (
                db.query(InternshipSupervisorModel)
                .filter(
                    InternshipSupervisorModel.username == uname,
                    InternshipSupervisorModel.id != supervisor_id,
                )
                .first()
            )
            if existing:
                raise ValueError(f"Username '{uname}' sudah digunakan.")
            record.username = uname

        if data.email is not None:
            email_val = data.email.strip() if data.email.strip() else None
            if email_val:
                existing_e = (
                    db.query(InternshipSupervisorModel)
                    .filter(
                        InternshipSupervisorModel.email == email_val,
                        InternshipSupervisorModel.id != supervisor_id,
                    )
                    .first()
                )
                if existing_e:
                    raise ValueError(f"Email '{email_val}' sudah digunakan.")
            record.email = email_val

        if data.password is not None and data.password.strip():
            if len(data.password.strip()) < 6:
                raise ValueError("Password minimal 6 karakter.")
            record.password = hash_password(data.password.strip())

        if data.nama_iduka is not None:
            record.nama_iduka = data.nama_iduka.strip()
        if data.pembimbing_iduka is not None:
            p_iduka = data.pembimbing_iduka.strip() if data.pembimbing_iduka.strip() else None
            record.pembimbing_iduka = p_iduka
            if p_iduka:
                record.nama_pembimbing_1 = p_iduka
        if data.bidang_usaha is not None:
            record.bidang_usaha = data.bidang_usaha.strip()
        if data.alamat is not None:
            record.alamat = data.alamat.strip()
        if data.nomor_telepon is not None:
            record.nomor_telepon = data.nomor_telepon.strip()
        if data.nama_pimpinan is not None:
            record.nama_pimpinan = data.nama_pimpinan.strip()
        if data.id_guru is not None:
            record.id_guru = data.id_guru.strip() if data.id_guru.strip() else None
        if data.nama_pembimbing_1 is not None:
            record.nama_pembimbing_1 = data.nama_pembimbing_1.strip() if data.nama_pembimbing_1.strip() else None
        if data.nama_pembimbing_2 is not None:
            record.nama_pembimbing_2 = data.nama_pembimbing_2.strip() if data.nama_pembimbing_2.strip() else None
        if data.status is not None:
            record.status = bool(data.status)

        db.commit()
        db.refresh(record)
        return self.serialize(record)

    def delete(self, db: Session, supervisor_id: str) -> None:
        record = self.repo.find_by_id(db, supervisor_id)
        if not record:
            raise ValueError("Data pembimbing kerja praktik tidak ditemukan.")
        db.delete(record)
        db.commit()
