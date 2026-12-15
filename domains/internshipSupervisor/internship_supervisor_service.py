from typing import Any, Dict, List, Optional
from sqlalchemy import or_
from sqlalchemy.orm import Session, joinedload
from domains.auth.auth_service import hash_password
from domains.internshipSupervisor.internship_supervisor_model import (
    InternshipRegistrationModel,
    InternshipSupervisorModel,
)
from domains.internshipSupervisor.internship_supervisor_repository import InternshipSupervisorRepository
from domains.internshipSupervisor.dto.internship_supervisor_dto import (
    CreateInternshipRegistrationDTO,
    CreateInternshipSupervisorDTO,
    UpdateInternshipRegistrationDTO,
    UpdateInternshipSupervisorDTO,
)
from domains.student.student_model import StudentModel
from domains.classes.class_model import ClassModel, class_student_association
from domains.schoolInformation.school_information_model import SchoolInformationModel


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

    # =========================================================================
    # REGISTRASI PESERTA PKL (RELASI KE TABEL SISWA & IDUKA)
    # =========================================================================

    def serialize_registration(
        self,
        db: Session,
        reg: InternshipRegistrationModel,
    ) -> Dict[str, Any]:
        student = reg.student
        supervisor = reg.supervisor
        school = reg.school_information

        class_name = "-"
        if student:
            cls_obj = (
                db.query(ClassModel)
                .join(
                    class_student_association,
                    ClassModel.id_class == class_student_association.c.id_class,
                )
                .filter(
                    class_student_association.c.id_student == student.id,
                    ClassModel.id_school_information == reg.id_school_information,
                    ClassModel.deleted_at.is_(None),
                )
                .first()
            )
            if not cls_obj:
                cls_obj = (
                    db.query(ClassModel)
                    .join(
                        class_student_association,
                        ClassModel.id_class == class_student_association.c.id_class,
                    )
                    .filter(
                        class_student_association.c.id_student == student.id,
                        ClassModel.deleted_at.is_(None),
                    )
                    .first()
                )
            if cls_obj and cls_obj.name:
                class_name = cls_obj.name

        guru_obj = reg.guru_pembimbing or (supervisor.guru_pembimbing if supervisor else None)
        guru_name = None
        if guru_obj:
            guru_name = (
                f"{guru_obj.first_name or ''} {guru_obj.last_name or ''}"
                .strip()
                or None
            )

        return {
            "id": reg.id,
            "id_student": reg.id_student,
            "id_internship_supervisor": reg.id_internship_supervisor,
            "id_school_information": reg.id_school_information,
            "periode": school.periode if school else "-",
            "start_date": reg.start_date.isoformat() if reg.start_date else "",
            "end_date": reg.end_date.isoformat() if reg.end_date else "",
            "pembimbing_iduka": reg.pembimbing_iduka or (supervisor.pembimbing_iduka or supervisor.nama_pembimbing_1 if supervisor else None),
            "id_guru": reg.id_guru or (supervisor.id_guru if supervisor else None),
            "guru_pembimbing_name": guru_name,
            "status": reg.status,
            "notes": reg.notes or "",
            "student": {
                "id": student.id,
                "nis": student.nis,
                "nisn": student.nisn,
                "nik": student.nik,
                "name": f"{student.first_name} {student.last_name or ''}".strip(),
                "gender": student.gender,
                "birth_place": student.birth_place,
                "birth_date": student.birth_date.isoformat() if student.birth_date else None,
                "blood_type": student.blood_type,
                "phone_number": student.phone_number,
                "address": student.address,
                "class_name": class_name,
            }
            if student
            else None,
            "supervisor": {
                "id": supervisor.id,
                "nama_iduka": supervisor.nama_iduka,
                "pembimbing_iduka": supervisor.pembimbing_iduka or supervisor.nama_pembimbing_1,
                "bidang_usaha": supervisor.bidang_usaha,
                "alamat": supervisor.alamat,
                "nomor_telepon": supervisor.nomor_telepon,
                "nama_pimpinan": supervisor.nama_pimpinan,
                "guru_pembimbing_name": guru_name,
            }
            if supervisor
            else None,
            "created_at": str(reg.created_at) if reg.created_at else None,
        }

    def get_registrations(
        self,
        db: Session,
        id_school_information: Optional[str] = None,
        search: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        InternshipRegistrationModel.__table__.create(bind=db.get_bind(), checkfirst=True)
        q = (
            db.query(InternshipRegistrationModel)
            .options(
                joinedload(InternshipRegistrationModel.student),
                joinedload(InternshipRegistrationModel.supervisor).joinedload(
                    InternshipSupervisorModel.guru_pembimbing
                ),
                joinedload(InternshipRegistrationModel.school_information),
                joinedload(InternshipRegistrationModel.guru_pembimbing),
            )
            .filter(InternshipRegistrationModel.deleted_at.is_(None))
        )
        if id_school_information:
            q = q.filter(
                InternshipRegistrationModel.id_school_information == id_school_information
            )
        if search and search.strip():
            kw = f"%{search.strip()}%"
            q = q.join(InternshipRegistrationModel.student).join(
                InternshipRegistrationModel.supervisor
            ).filter(
                or_(
                    StudentModel.first_name.ilike(kw),
                    StudentModel.last_name.ilike(kw),
                    StudentModel.nis.ilike(kw),
                    StudentModel.nisn.ilike(kw),
                    InternshipSupervisorModel.nama_iduka.ilike(kw),
                )
            )
        rows = q.order_by(InternshipRegistrationModel.created_at.desc()).all()
        return [self.serialize_registration(db, r) for r in rows]

    def create_registration(
        self,
        db: Session,
        data: CreateInternshipRegistrationDTO,
    ) -> Dict[str, Any]:
        InternshipRegistrationModel.__table__.create(bind=db.get_bind(), checkfirst=True)
        if data.end_date < data.start_date:
            raise ValueError("Tanggal selesai PKL tidak boleh lebih awal dari tanggal mulai.")

        student = (
            db.query(StudentModel)
            .filter(StudentModel.id == data.id_student, StudentModel.deleted_at.is_(None))
            .first()
        )
        if not student:
            raise ValueError("Data siswa tidak ditemukan.")

        supervisor = (
            db.query(InternshipSupervisorModel)
            .filter(
                InternshipSupervisorModel.id == data.id_internship_supervisor,
                InternshipSupervisorModel.deleted_at.is_(None),
            )
            .first()
        )
        if not supervisor:
            raise ValueError("Data IDUKA / Pembimbing PKL tidak ditemukan.")

        school = (
            db.query(SchoolInformationModel)
            .filter(SchoolInformationModel.id_school_information == data.id_school_information)
            .first()
        )
        if not school:
            raise ValueError("Periode sekolah tidak ditemukan.")

        existing = (
            db.query(InternshipRegistrationModel)
            .filter(
                InternshipRegistrationModel.id_student == data.id_student,
                InternshipRegistrationModel.id_school_information == data.id_school_information,
                InternshipRegistrationModel.status == "Aktif",
                InternshipRegistrationModel.deleted_at.is_(None),
            )
            .first()
        )
        if existing:
            raise ValueError("Siswa tersebut sudah terdaftar aktif mengikuti PKL pada periode ini.")

        reg = InternshipRegistrationModel(
            id_student=data.id_student,
            id_internship_supervisor=data.id_internship_supervisor,
            id_school_information=data.id_school_information,
            start_date=data.start_date,
            end_date=data.end_date,
            pembimbing_iduka=data.pembimbing_iduka.strip() if data.pembimbing_iduka and data.pembimbing_iduka.strip() else None,
            id_guru=data.id_guru.strip() if data.id_guru and data.id_guru.strip() else None,
            status=(data.status or "Aktif").strip(),
            notes=data.notes.strip() if data.notes and data.notes.strip() else None,
        )
        db.add(reg)
        db.commit()
        db.refresh(reg)
        return self.serialize_registration(db, reg)

    def update_registration(
        self,
        db: Session,
        registration_id: str,
        data: UpdateInternshipRegistrationDTO,
    ) -> Dict[str, Any]:
        reg = (
            db.query(InternshipRegistrationModel)
            .filter(
                InternshipRegistrationModel.id == registration_id,
                InternshipRegistrationModel.deleted_at.is_(None),
            )
            .first()
        )
        if not reg:
            raise ValueError("Data registrasi PKL tidak ditemukan.")

        if data.id_internship_supervisor is not None:
            reg.id_internship_supervisor = data.id_internship_supervisor
        if data.start_date is not None:
            reg.start_date = data.start_date
        if data.end_date is not None:
            reg.end_date = data.end_date
        if reg.end_date < reg.start_date:
            raise ValueError("Tanggal selesai PKL tidak boleh lebih awal dari tanggal mulai.")
        if data.pembimbing_iduka is not None:
            reg.pembimbing_iduka = data.pembimbing_iduka.strip() if data.pembimbing_iduka.strip() else None
        if data.id_guru is not None:
            reg.id_guru = data.id_guru.strip() if data.id_guru.strip() else None
        if data.status is not None:
            reg.status = data.status.strip()
        if data.notes is not None:
            reg.notes = data.notes.strip() if data.notes.strip() else None

        db.commit()
        db.refresh(reg)
        return self.serialize_registration(db, reg)

    def delete_registration(self, db: Session, registration_id: str) -> None:
        reg = (
            db.query(InternshipRegistrationModel)
            .filter(
                InternshipRegistrationModel.id == registration_id,
                InternshipRegistrationModel.deleted_at.is_(None),
            )
            .first()
        )
        if not reg:
            raise ValueError("Data registrasi PKL tidak ditemukan.")
        db.delete(reg)
        db.commit()
