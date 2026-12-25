import base64
import io
import json
import math
import os
import tempfile
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional
from sqlalchemy import or_
from sqlalchemy.orm import Session, joinedload
from domains.auth.auth_service import hash_password
from domains.internshipSupervisor.internship_supervisor_model import (
    InternshipAttendanceModel,
    InternshipGradeModel,
    InternshipLogbookModel,
    InternshipMajorTpModel,
    InternshipRegistrationModel,
    InternshipScheduleModel,
    InternshipSupervisorModel,
)
from domains.internshipSupervisor.internship_supervisor_repository import InternshipSupervisorRepository
from domains.internshipSupervisor.dto.internship_supervisor_dto import (
    ConfirmInternshipAttendanceDTO,
    CreateInternshipRegistrationDTO,
    CreateInternshipSupervisorDTO,
    CreateLogbookEntryDTO,
    LogbookAttendanceCheckDTO,
    SaveFooterSignatureDTO,
    SaveInternshipAttendanceDTO,
    SaveInternshipGradesDTO,
    SaveInternshipMajorTpDTO,
    SaveInternshipScheduleDTO,
    UpdateInternshipRegistrationDTO,
    UpdateInternshipSupervisorDTO,
    UpdateLogbookDescriptionDTO,
    UpdateWorkplaceLocationDTO,
)
from domains.student.student_model import StudentModel
from domains.classes.class_model import ClassModel, class_student_association
from domains.major.major_model import MajorModel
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
            "latitude": item.latitude,
            "longitude": item.longitude,
            "radius_meters": item.radius_meters if item.radius_meters is not None else 100,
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
            latitude=float(data.latitude) if data.latitude is not None else None,
            longitude=float(data.longitude) if data.longitude is not None else None,
            radius_meters=int(data.radius_meters) if data.radius_meters is not None else 100,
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
        if data.latitude is not None:
            record.latitude = float(data.latitude)
        if data.longitude is not None:
            record.longitude = float(data.longitude)
        if data.radius_meters is not None:
            record.radius_meters = int(data.radius_meters)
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
                "latitude": supervisor.latitude,
                "longitude": supervisor.longitude,
                "radius_meters": supervisor.radius_meters if supervisor.radius_meters is not None else 100,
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

    DEFAULT_PKL_DAYS = [
        ("MINGGU", 0, True),
        ("SENIN", 1, False),
        ("SELASA", 2, False),
        ("RABU", 3, False),
        ("KAMIS", 4, False),
        ("JUM'AT", 5, False),
        ("SABTU", 6, False),
    ]

    def _normalize_day_key(self, raw: str) -> str:
        clean = (raw or "").strip().upper().replace("'", "")
        if clean == "JUMAT":
            return "JUM'AT"
        return (raw or "").strip().upper()

    def get_schedules(self, db: Session, id_internship_supervisor: str) -> Dict[str, Any]:
        InternshipScheduleModel.__table__.create(bind=db.get_bind(), checkfirst=True)
        supervisor = self.repo.find_by_id(db, id_internship_supervisor)
        if not supervisor:
            raise ValueError("Data tempat PKL (IDUKA) tidak ditemukan.")

        rows = (
            db.query(InternshipScheduleModel)
            .filter(InternshipScheduleModel.id_internship_supervisor == id_internship_supervisor)
            .order_by(InternshipScheduleModel.day_order.asc())
            .all()
        )
        row_map = {self._normalize_day_key(r.day_of_week): r for r in rows}

        days_list: List[Dict[str, Any]] = []
        for day_name, order_idx, default_holiday in self.DEFAULT_PKL_DAYS:
            existing = row_map.get(day_name)
            if existing:
                days_list.append({
                    "id": existing.id,
                    "day_of_week": day_name,
                    "day_order": order_idx,
                    "is_holiday": bool(existing.is_holiday),
                    "jam_masuk": existing.jam_masuk or "",
                    "jam_istirahat": existing.jam_istirahat or "",
                    "jam_pulang": existing.jam_pulang or "",
                })
            else:
                days_list.append({
                    "id": None,
                    "day_of_week": day_name,
                    "day_order": order_idx,
                    "is_holiday": default_holiday,
                    "jam_masuk": "" if default_holiday else "08:00",
                    "jam_istirahat": "" if default_holiday else "12:00 - 13:00",
                    "jam_pulang": "" if default_holiday else "17:00",
                })

        return {
            "id_internship_supervisor": supervisor.id,
            "nama_iduka": supervisor.nama_iduka,
            "pembimbing_iduka": supervisor.pembimbing_iduka or supervisor.nama_pembimbing_1,
            "bidang_usaha": supervisor.bidang_usaha,
            "alamat": supervisor.alamat,
            "days": days_list,
        }

    def get_student_supervisor_id(self, db: Session, user_id: str) -> str:
        student = (
            db.query(StudentModel)
            .filter(StudentModel.user_id == user_id, StudentModel.deleted_at.is_(None))
            .first()
        )
        if not student:
            raise ValueError("Data siswa tidak ditemukan.")
        reg = (
            db.query(InternshipRegistrationModel)
            .filter(
                InternshipRegistrationModel.id_student == student.id,
                InternshipRegistrationModel.deleted_at.is_(None),
            )
            .order_by(InternshipRegistrationModel.created_at.desc())
            .first()
        )
        if not reg:
            raise ValueError("Anda belum terdaftar pada kegiatan PKL.")
        return reg.id_internship_supervisor

    def get_student_schedule(self, db: Session, user_id: str) -> Dict[str, Any]:
        sup_id = self.get_student_supervisor_id(db, user_id)
        return self.get_schedules(db, sup_id)

    def save_schedules(self, db: Session, data: SaveInternshipScheduleDTO) -> Dict[str, Any]:
        InternshipScheduleModel.__table__.create(bind=db.get_bind(), checkfirst=True)
        supervisor = self.repo.find_by_id(db, data.id_internship_supervisor)
        if not supervisor:
            raise ValueError("Data tempat PKL (IDUKA) tidak ditemukan.")

        order_map = {name: (idx, hol) for name, idx, hol in self.DEFAULT_PKL_DAYS}
        incoming_map = {
            self._normalize_day_key(d.day_of_week): d for d in (data.days or [])
        }

        existing_rows = (
            db.query(InternshipScheduleModel)
            .filter(InternshipScheduleModel.id_internship_supervisor == data.id_internship_supervisor)
            .all()
        )
        existing_map = {self._normalize_day_key(r.day_of_week): r for r in existing_rows}

        for day_name, order_idx, default_holiday in self.DEFAULT_PKL_DAYS:
            dto_day = incoming_map.get(day_name)
            is_holiday = bool(dto_day.is_holiday) if dto_day is not None else default_holiday
            jam_masuk = None if is_holiday else ((dto_day.jam_masuk or "").strip() or None if dto_day else None)
            jam_istirahat = None if is_holiday else ((dto_day.jam_istirahat or "").strip() or None if dto_day else None)
            jam_pulang = None if is_holiday else ((dto_day.jam_pulang or "").strip() or None if dto_day else None)

            row = existing_map.get(day_name)
            if row:
                row.day_of_week = day_name
                row.day_order = order_idx
                row.is_holiday = is_holiday
                row.jam_masuk = jam_masuk
                row.jam_istirahat = jam_istirahat
                row.jam_pulang = jam_pulang
            else:
                db.add(
                    InternshipScheduleModel(
                        id_internship_supervisor=data.id_internship_supervisor,
                        day_of_week=day_name,
                        day_order=order_idx,
                        is_holiday=is_holiday,
                        jam_masuk=jam_masuk,
                        jam_istirahat=jam_istirahat,
                        jam_pulang=jam_pulang,
                    )
                )

        db.commit()
        return self.get_schedules(db, data.id_internship_supervisor)

    # ─── Presensi Kehadiran Peserta PKL ─────────────────────────────────────────

    _WEEKDAY_TO_KEY = {
        6: "MINGGU",
        0: "SENIN",
        1: "SELASA",
        2: "RABU",
        3: "KAMIS",
        4: "JUM'AT",
        5: "SABTU",
    }
    _WEEKDAY_LABEL_ID = {
        0: "Senin",
        1: "Selasa",
        2: "Rabu",
        3: "Kamis",
        4: "Jum'at",
        5: "Sabtu",
        6: "Minggu",
    }

    def _get_payload_role(self, payload: Optional[Dict[str, Any]]) -> str:
        if not payload:
            return ""
        raw = payload.get("active_role") or payload.get("role")
        if not raw and isinstance(payload.get("roles"), list) and payload["roles"]:
            raw = payload["roles"][0]
        return str(raw or "").strip().lower()

    def _assert_registration_access(
        self,
        db: Session,
        reg: InternshipRegistrationModel,
        payload: Optional[Dict[str, Any]],
    ) -> None:
        if not payload:
            return
        role = self._get_payload_role(payload)
        if role in ("siswa", "student"):
            student = (
                db.query(StudentModel)
                .filter(StudentModel.user_id == payload.get("sub"), StudentModel.deleted_at.is_(None))
                .first()
            )
            if not student or reg.id_student != student.id:
                raise ValueError("Anda tidak memiliki akses ke presensi peserta PKL ini.")
        elif role in ("pembimbing_iduka", "pembimbing_pkl"):
            sup_id = payload.get("supervisor_id") or payload.get("sub")
            if sup_id and reg.id_internship_supervisor != sup_id:
                raise ValueError("Anda tidak memiliki akses ke peserta PKL dari IDUKA lain.")

    def get_accessible_registrations(
        self,
        db: Session,
        payload: Dict[str, Any],
    ) -> List[Dict[str, Any]]:
        InternshipRegistrationModel.__table__.create(bind=db.get_bind(), checkfirst=True)
        role = self._get_payload_role(payload)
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
        if role in ("siswa", "student"):
            student = (
                db.query(StudentModel)
                .filter(StudentModel.user_id == payload.get("sub"), StudentModel.deleted_at.is_(None))
                .first()
            )
            if not student:
                return []
            q = q.filter(InternshipRegistrationModel.id_student == student.id)
        elif role in ("pembimbing_iduka", "pembimbing_pkl"):
            sup_id = payload.get("supervisor_id") or payload.get("sub")
            q = q.filter(InternshipRegistrationModel.id_internship_supervisor == sup_id)
        elif role in ("wali_kelas", "walikelas"):
            from domains.employee.employee_model import EmployeeModel
            from domains.classes.class_model import ClassDetailModel

            emp = (
                db.query(EmployeeModel)
                .filter(EmployeeModel.user_id == payload.get("sub"), EmployeeModel.deleted_at.is_(None))
                .first()
            )
            if not emp:
                return []
            guardian_student_ids = [
                row[0]
                for row in (
                    db.query(class_student_association.c.id_student)
                    .join(ClassModel, ClassModel.id == class_student_association.c.id_class)
                    .filter(
                        ClassModel.deleted_at.is_(None),
                        or_(
                            ClassModel.id_class_guardian == emp.id,
                            ClassModel.details.any(ClassDetailModel.id_class_guardian == emp.id),
                        ),
                    )
                    .all()
                )
            ]
            if not guardian_student_ids:
                return []
            q = q.filter(InternshipRegistrationModel.id_student.in_(guardian_student_ids))

        rows = q.order_by(InternshipRegistrationModel.created_at.desc()).all()
        return [self.serialize_registration(db, r) for r in rows]

    def get_attendance_sheet(
        self,
        db: Session,
        id_registration: str,
        payload: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        InternshipAttendanceModel.__table__.create(bind=db.get_bind(), checkfirst=True)
        reg = (
            db.query(InternshipRegistrationModel)
            .filter(
                InternshipRegistrationModel.id == id_registration,
                InternshipRegistrationModel.deleted_at.is_(None),
            )
            .first()
        )
        if not reg:
            raise ValueError("Data registrasi PKL tidak ditemukan.")
        self._assert_registration_access(db, reg, payload)

        reg_info = self.serialize_registration(db, reg)
        sched = self.get_schedules(db, reg.id_internship_supervisor)
        holiday_keys = {
            self._normalize_day_key(d["day_of_week"])
            for d in sched.get("days", [])
            if d.get("is_holiday")
        }
        sched_by_day = {
            self._normalize_day_key(d["day_of_week"]): d for d in sched.get("days", [])
        }

        att_rows = (
            db.query(InternshipAttendanceModel)
            .filter(InternshipAttendanceModel.id_registration == id_registration)
            .order_by(InternshipAttendanceModel.attendance_date.asc())
            .all()
        )

        workday_index_map: Dict[str, int] = {}
        if reg.start_date and reg.end_date and reg.end_date >= reg.start_date:
            cur = reg.start_date
            hari_ke = 0
            limit_end = min(reg.end_date, reg.start_date + timedelta(days=366))
            while cur <= limit_end:
                day_key = self._WEEKDAY_TO_KEY[cur.weekday()]
                if day_key not in holiday_keys:
                    hari_ke += 1
                    workday_index_map[cur.isoformat()] = hari_ke
                cur += timedelta(days=1)

        days_out: List[Dict[str, Any]] = []
        for idx, rec in enumerate(att_rows, start=1):
            if not rec.attendance_date:
                continue
            d_obj = rec.attendance_date
            d_iso = d_obj.isoformat()
            day_key = self._WEEKDAY_TO_KEY[d_obj.weekday()]
            day_sched = sched_by_day.get(day_key, {})
            days_out.append({
                "hari_ke": workday_index_map.get(d_iso, idx),
                "date": d_iso,
                "day_name": self._WEEKDAY_LABEL_ID[d_obj.weekday()],
                "date_label": f"{self._WEEKDAY_LABEL_ID[d_obj.weekday()]}, {d_obj.day:02d}-{d_obj.month:02d}-{d_obj.year}",
                "scheduled_masuk": day_sched.get("jam_masuk") or "",
                "scheduled_pulang": day_sched.get("jam_pulang") or "",
                "jam_datang": rec.jam_datang or "",
                "jam_pulang": rec.jam_pulang or "",
                "status": rec.status or "HADIR",
                "ket_tidak_hadir": rec.ket_tidak_hadir or "",
                "surat_izin": rec.surat_izin or "",
                "surat_izin_filename": rec.surat_izin_filename or "",
                "paraf_signature": rec.paraf_signature or "",
                "is_confirmed": bool(rec.is_confirmed),
                "confirmed_by": rec.confirmed_by or "",
            })

        today_wib = datetime.now(timezone(timedelta(hours=7))).date()
        today_key = self._WEEKDAY_TO_KEY[today_wib.weekday()]
        today_sched = sched_by_day.get(today_key, {})
        today_is_holiday = (today_key in holiday_keys) or bool(today_sched.get("is_holiday"))

        sup_info = reg_info.get("supervisor") or {}
        return {
            "id_registration": reg.id,
            "id_internship_supervisor": reg.id_internship_supervisor,
            "nama_peserta": reg_info["student"]["name"] if reg_info.get("student") else "-",
            "nis": reg_info["student"]["nis"] if reg_info.get("student") else "-",
            "kelas": reg_info["student"]["class_name"] if reg_info.get("student") else "-",
            "tempat_pkl": sup_info.get("nama_iduka") or "-",
            "nama_pembimbing_iduka": reg_info.get("pembimbing_iduka") or "-",
            "nama_guru_pembimbing": reg_info.get("guru_pembimbing_name") or "-",
            "start_date": reg_info.get("start_date") or "",
            "end_date": reg_info.get("end_date") or "",
            "today_date": today_wib.isoformat(),
            "today_day_name": self._WEEKDAY_LABEL_ID[today_wib.weekday()],
            "today_is_holiday": today_is_holiday,
            "today_scheduled_masuk": today_sched.get("jam_masuk") or "",
            "today_scheduled_pulang": today_sched.get("jam_pulang") or "",
            "workplace_latitude": sup_info.get("latitude"),
            "workplace_longitude": sup_info.get("longitude"),
            "radius_meters": sup_info.get("radius_meters") or 100,
            "footer_paraf_signature": reg.footer_paraf_signature or "",
            "rows": days_out,
        }

    def save_attendance(
        self,
        db: Session,
        data: SaveInternshipAttendanceDTO,
        payload: Dict[str, Any],
    ) -> Dict[str, Any]:
        InternshipAttendanceModel.__table__.create(bind=db.get_bind(), checkfirst=True)
        reg = (
            db.query(InternshipRegistrationModel)
            .filter(
                InternshipRegistrationModel.id == data.id_registration,
                InternshipRegistrationModel.deleted_at.is_(None),
            )
            .first()
        )
        if not reg:
            raise ValueError("Data registrasi PKL tidak ditemukan.")
        self._assert_registration_access(db, reg, payload)

        status_val = (data.status or "HADIR").strip().upper()
        if status_val not in ("HADIR", "LIBUR", "SAKIT", "IZIN", "ALPA"):
            status_val = "HADIR"

        role = self._get_payload_role(payload)
        is_student = role in ("siswa", "student")
        now_wib = datetime.now(timezone(timedelta(hours=7)))
        today_wib = now_wib.date()
        if is_student and data.attendance_date != today_wib:
            raise ValueError(
                "Siswa hanya dapat mengisi presensi untuk tanggal hari ini. Penginputan untuk tanggal lain hanya dapat dilakukan oleh Pembimbing PKL atau Pembimbing IDUKA."
            )

        rec = (
            db.query(InternshipAttendanceModel)
            .filter(
                InternshipAttendanceModel.id_registration == data.id_registration,
                InternshipAttendanceModel.attendance_date == data.attendance_date,
            )
            .first()
        )

        if is_student and rec:
            is_pending_checkout = (
                rec.status == "HADIR" and bool(rec.jam_datang) and not rec.jam_pulang
            )
            if not is_pending_checkout:
                raise ValueError(
                    f"Presensi untuk tanggal {data.attendance_date.isoformat()} sudah tercatat ({rec.status}). Anda tidak perlu mengisi ulang."
                )
            if status_val != "HADIR":
                raise ValueError(
                    "Anda sudah melakukan absen datang hari ini. Silakan lanjutkan dengan Absen Pulang."
                )

        jam_datang = (data.jam_datang or "").strip() or None
        jam_pulang = (data.jam_pulang or "").strip() or None
        ket = (data.ket_tidak_hadir or "").strip() or None
        if status_val == "HADIR":
            if is_student:
                now_hhmm = now_wib.strftime("%H:%M")
                if rec and rec.status == "HADIR" and rec.jam_datang and not rec.jam_pulang:
                    jam_datang = rec.jam_datang
                    jam_pulang = now_hhmm
                else:
                    jam_datang = now_hhmm
                    jam_pulang = rec.jam_pulang if (rec and rec.jam_pulang) else None
            elif rec:
                if not jam_datang and rec.jam_datang:
                    jam_datang = rec.jam_datang
                if not jam_pulang and rec.jam_pulang:
                    jam_pulang = rec.jam_pulang

        if is_student and status_val == "HADIR":
            if not jam_datang:
                raise ValueError("Jam datang wajib diisi terlebih dahulu.")
            supervisor = self.repo.find_by_id(db, reg.id_internship_supervisor)
            if not supervisor:
                raise ValueError("Data tempat PKL (IDUKA) tidak ditemukan.")
            if supervisor.latitude is None or supervisor.longitude is None:
                raise ValueError(
                    f"Koordinat lokasi kerja ({supervisor.nama_iduka}) belum diatur. Minta Pembimbing IDUKA atau Admin mengatur Latitude & Longitude di data Pembimbing Kerja Praktik."
                )
            if data.latitude is None or data.longitude is None:
                raise ValueError("Koordinat lokasi GPS wajib dikirim untuk mencatat jam kedatangan/pulang.")
            radius_limit = supervisor.radius_meters if supervisor.radius_meters is not None else 100
            distance_m = self._haversine_meters(
                float(data.latitude),
                float(data.longitude),
                float(supervisor.latitude),
                float(supervisor.longitude),
            )
            if distance_m > radius_limit:
                raise ValueError(
                    f"Absen ditolak! Posisi Anda di luar radius lokasi kerja ({round(distance_m)} meter dari {supervisor.nama_iduka}, batas maksimal {radius_limit} meter)."
                )
            if not data.face_image_base64:
                raise ValueError("Verifikasi wajah kamera langsung wajib dilakukan sebelum mencatat jam kedatangan/pulang.")
            student = (
                db.query(StudentModel)
                .filter(StudentModel.id == reg.id_student, StudentModel.deleted_at.is_(None))
                .first()
            )
            if not student:
                raise ValueError("Data siswa tidak ditemukan.")
            self._verify_student_face_and_liveness(
                db,
                student,
                data.face_image_base64,
                data.liveness_image_base64,
                data.liveness_challenge,
            )

        if status_val == "LIBUR":
            if not ket:
                raise ValueError("Keterangan alasan libur wajib diisi.")
            jam_datang = None
            jam_pulang = None
        elif status_val in ("SAKIT", "IZIN", "ALPA"):
            jam_datang = None
            jam_pulang = None

        surat_izin_val = (data.surat_izin or "").strip() or None
        surat_izin_filename_val = (data.surat_izin_filename or "").strip() or None
        if status_val != "IZIN":
            surat_izin_val = None
            surat_izin_filename_val = None
        elif rec and not surat_izin_val:
            surat_izin_val = rec.surat_izin
            surat_izin_filename_val = rec.surat_izin_filename

        if rec:
            rec.jam_datang = jam_datang
            rec.jam_pulang = jam_pulang
            rec.status = status_val
            rec.ket_tidak_hadir = ket
            rec.surat_izin = surat_izin_val
            rec.surat_izin_filename = surat_izin_filename_val
        else:
            db.add(
                InternshipAttendanceModel(
                    id_registration=data.id_registration,
                    attendance_date=data.attendance_date,
                    jam_datang=jam_datang,
                    jam_pulang=jam_pulang,
                    status=status_val,
                    ket_tidak_hadir=ket,
                    surat_izin=surat_izin_val,
                    surat_izin_filename=surat_izin_filename_val,
                )
            )
        db.commit()
        return self.get_attendance_sheet(db, data.id_registration, payload)

    def confirm_attendance(
        self,
        db: Session,
        data: ConfirmInternshipAttendanceDTO,
        payload: Dict[str, Any],
    ) -> Dict[str, Any]:
        InternshipAttendanceModel.__table__.create(bind=db.get_bind(), checkfirst=True)
        role = self._get_payload_role(payload)
        if role in ("siswa", "student"):
            raise ValueError("Hanya Pembimbing IDUKA / Pembimbing Sekolah yang dapat memberikan paraf konfirmasi.")

        reg = (
            db.query(InternshipRegistrationModel)
            .filter(
                InternshipRegistrationModel.id == data.id_registration,
                InternshipRegistrationModel.deleted_at.is_(None),
            )
            .first()
        )
        if not reg:
            raise ValueError("Data registrasi PKL tidak ditemukan.")
        self._assert_registration_access(db, reg, payload)

        rec = (
            db.query(InternshipAttendanceModel)
            .filter(
                InternshipAttendanceModel.id_registration == data.id_registration,
                InternshipAttendanceModel.attendance_date == data.attendance_date,
            )
            .first()
        )
        actor_name = payload.get("name") or payload.get("username") or "Pembimbing IDUKA"
        if rec:
            rec.paraf_signature = data.paraf_signature
            rec.is_confirmed = bool(data.is_confirmed)
            rec.confirmed_by = actor_name
            rec.confirmed_at = datetime.utcnow()
        else:
            db.add(
                InternshipAttendanceModel(
                    id_registration=data.id_registration,
                    attendance_date=data.attendance_date,
                    status="HADIR",
                    paraf_signature=data.paraf_signature,
                    is_confirmed=bool(data.is_confirmed),
                    confirmed_by=actor_name,
                    confirmed_at=datetime.utcnow(),
                )
            )
        db.commit()
        return self.get_attendance_sheet(db, data.id_registration, payload)

    def save_footer_signature(
        self,
        db: Session,
        data: SaveFooterSignatureDTO,
        payload: Dict[str, Any],
    ) -> Dict[str, Any]:
        role = self._get_payload_role(payload)
        if role in ("siswa", "student"):
            raise ValueError("Hanya Pembimbing IDUKA / Pembimbing Sekolah yang dapat menandatangani dokumen.")
        reg = (
            db.query(InternshipRegistrationModel)
            .filter(
                InternshipRegistrationModel.id == data.id_registration,
                InternshipRegistrationModel.deleted_at.is_(None),
            )
            .first()
        )
        if not reg:
            raise ValueError("Data registrasi PKL tidak ditemukan.")
        self._assert_registration_access(db, reg, payload)
        reg.footer_paraf_signature = data.footer_paraf_signature
        db.commit()
        return self.get_attendance_sheet(db, data.id_registration, payload)

    def _decode_data_url(self, data_url: str) -> Optional[io.BytesIO]:
        if not data_url:
            return None
        try:
            raw_b64 = data_url.split(",", 1)[1] if "," in data_url else data_url
            img_bytes = base64.b64decode(raw_b64)
            return io.BytesIO(img_bytes)
        except Exception:
            return None

    def export_attendance_docx(
        self,
        db: Session,
        id_registration: str,
        payload: Optional[Dict[str, Any]] = None,
    ) -> bytes:
        from docx import Document
        from docx.shared import Inches, Pt
        from docx.enum.text import WD_ALIGN_PARAGRAPH
        from docx.enum.table import WD_TABLE_ALIGNMENT, WD_ALIGN_VERTICAL

        sheet = self.get_attendance_sheet(db, id_registration, payload)
        doc = Document()

        for section in doc.sections:
            section.top_margin = Inches(0.6)
            section.bottom_margin = Inches(0.6)
            section.left_margin = Inches(0.65)
            section.right_margin = Inches(0.65)

        title = doc.add_paragraph()
        title.alignment = WD_ALIGN_PARAGRAPH.CENTER
        title_run = title.add_run("PRESENSI KEHADIRAN PESERTA PKL")
        title_run.bold = True
        title_run.font.size = Pt(13)

        meta_table = doc.add_table(rows=4, cols=2)
        meta_table.alignment = WD_TABLE_ALIGNMENT.CENTER
        meta_rows = [
            ("Nama Peserta Didik", f": {sheet['nama_peserta']}"),
            ("Tempat PKL", f": {sheet['tempat_pkl']}"),
            ("Nama Pembimbing IDUKA", f": {sheet['nama_pembimbing_iduka']}"),
            ("Nama Guru Pembimbing", f": {sheet['nama_guru_pembimbing']}"),
        ]
        for idx, (label, val) in enumerate(meta_rows):
            c0 = meta_table.rows[idx].cells[0]
            c1 = meta_table.rows[idx].cells[1]
            c0.width = Inches(2.2)
            c1.width = Inches(4.8)
            p0 = c0.paragraphs[0]
            p0.paragraph_format.space_after = Pt(2)
            p0.add_run(label).font.size = Pt(10.5)
            p1 = c1.paragraphs[0]
            p1.paragraph_format.space_after = Pt(2)
            r1 = p1.add_run(val)
            r1.font.size = Pt(10.5)
            r1.bold = True

        doc.add_paragraph().paragraph_format.space_after = Pt(4)

        rows_data = sheet.get("rows", [])
        table = doc.add_table(rows=2 + len(rows_data), cols=6)
        table.style = "Table Grid"
        table.alignment = WD_TABLE_ALIGNMENT.CENTER

        # Header merge
        table.cell(0, 0).merge(table.cell(1, 0))
        table.cell(0, 1).merge(table.cell(1, 1))
        table.cell(0, 2).merge(table.cell(0, 3))
        table.cell(0, 4).merge(table.cell(1, 4))
        table.cell(0, 5).merge(table.cell(1, 5))

        headers_top = [
            (0, 0, "Hari\nKe"),
            (0, 1, "Hari / Tanggal"),
            (0, 2, "Absensi Kerja"),
            (1, 2, "Datang"),
            (1, 3, "Pulang"),
            (0, 4, "Ket Tidak Hadir"),
            (0, 5, "Paraf Pembimbing\nIDUKA"),
        ]
        for r_i, c_i, text_val in headers_top:
            cell = table.cell(r_i, c_i)
            cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
            p = cell.paragraphs[0]
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            run = p.add_run(text_val)
            run.bold = True
            run.font.size = Pt(9.5)

        col_widths = [Inches(0.55), Inches(1.65), Inches(0.85), Inches(0.85), Inches(1.75), Inches(1.45)]
        for row_idx, item in enumerate(rows_data, start=2):
            row_cells = table.rows[row_idx].cells
            for c_i, w in enumerate(col_widths):
                row_cells[c_i].width = w
                row_cells[c_i].vertical_alignment = WD_ALIGN_VERTICAL.CENTER

            p_no = row_cells[0].paragraphs[0]
            p_no.alignment = WD_ALIGN_PARAGRAPH.CENTER
            p_no.add_run(str(item["hari_ke"])).font.size = Pt(9.5)

            p_dt = row_cells[1].paragraphs[0]
            p_dt.add_run(item["date_label"]).font.size = Pt(9.5)

            p_in = row_cells[2].paragraphs[0]
            p_in.alignment = WD_ALIGN_PARAGRAPH.CENTER
            p_in.add_run(item["jam_datang"] or "-").font.size = Pt(9.5)

            p_out = row_cells[3].paragraphs[0]
            p_out.alignment = WD_ALIGN_PARAGRAPH.CENTER
            p_out.add_run(item["jam_pulang"] or "-").font.size = Pt(9.5)

            ket_text = ""
            if item["status"] == "LIBUR":
                ket_text = "Libur"
            elif item["status"] in ("SAKIT", "IZIN", "ALPA"):
                ket_text = f"{item['status']}" + (f": {item['ket_tidak_hadir']}" if item["ket_tidak_hadir"] else "")
            elif item["ket_tidak_hadir"]:
                ket_text = item["ket_tidak_hadir"]
            p_ket = row_cells[4].paragraphs[0]
            p_ket.add_run(ket_text or "-").font.size = Pt(9.5)

            p_paraf = row_cells[5].paragraphs[0]
            p_paraf.alignment = WD_ALIGN_PARAGRAPH.CENTER
            img_stream = self._decode_data_url(item.get("paraf_signature", ""))
            if img_stream:
                p_paraf.add_run().add_picture(img_stream, width=Inches(0.9))
            elif item.get("is_confirmed"):
                r_ok = p_paraf.add_run("Terkonfirmasi")
                r_ok.font.size = Pt(8.5)

        doc.add_paragraph().paragraph_format.space_after = Pt(12)

        sig_table = doc.add_table(rows=1, cols=2)
        sig_table.alignment = WD_TABLE_ALIGNMENT.CENTER
        sig_table.rows[0].cells[0].width = Inches(4.2)
        sig_cell = sig_table.rows[0].cells[1]
        sig_cell.width = Inches(2.8)
        p_sig = sig_cell.paragraphs[0]
        p_sig.alignment = WD_ALIGN_PARAGRAPH.CENTER
        r_lbl = p_sig.add_run("Pembimbing IDUKA\n")
        r_lbl.bold = True
        r_lbl.font.size = Pt(10.5)

        footer_img = self._decode_data_url(sheet.get("footer_paraf_signature", ""))
        if footer_img:
            p_img = sig_cell.add_paragraph()
            p_img.alignment = WD_ALIGN_PARAGRAPH.CENTER
            p_img.add_run().add_picture(footer_img, width=Inches(1.5))
        else:
            p_sp = sig_cell.add_paragraph()
            p_sp.alignment = WD_ALIGN_PARAGRAPH.CENTER
            p_sp.add_run("\n\n")

        p_name = sig_cell.add_paragraph()
        p_name.alignment = WD_ALIGN_PARAGRAPH.CENTER
        r_nm = p_name.add_run(f"({sheet['nama_pembimbing_iduka']})")
        r_nm.font.size = Pt(10)
        r_nm.bold = True

        buf = io.BytesIO()
        doc.save(buf)
        return buf.getvalue()

    def export_attendance_pdf(
        self,
        db: Session,
        id_registration: str,
        payload: Optional[Dict[str, Any]] = None,
    ):
        """Export Presensi Kehadiran Peserta PKL dalam format PDF A4 Portrait."""
        from domains.internshipSupervisor.pkl_logbook_pdf_exporter import (
            generate_pkl_attendance_pdf_bytes,
        )

        sheet = self.get_attendance_sheet(db, id_registration, payload)
        pdf_bytes = generate_pkl_attendance_pdf_bytes(sheet)
        nama_peserta = sheet.get("nama_peserta") or id_registration[:8]
        safe_name = "".join(
            ch if ch.isalnum() or ch in ("-", "_") else "_" for ch in nama_peserta
        ).strip("_") or id_registration[:8]
        return pdf_bytes, f"Presensi_PKL_{safe_name}.pdf"

    # ─── Logbook Harian PKL (Geolokasi + Wajah + Liveness) ─────────────────────

    def _haversine_meters(self, lat1: float, lon1: float, lat2: float, lon2: float) -> float:
        r = 6371000.0
        phi1 = math.radians(lat1)
        phi2 = math.radians(lat2)
        dphi = math.radians(lat2 - lat1)
        dlambda = math.radians(lon2 - lon1)
        a = math.sin(dphi / 2.0) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2.0) ** 2
        return 2.0 * r * math.atan2(math.sqrt(a), math.sqrt(1.0 - a))

    def _serialize_logbook(self, item: InternshipLogbookModel) -> Dict[str, Any]:
        return {
            "id": item.id,
            "id_registration": item.id_registration,
            "entry_date": item.entry_date.isoformat() if item.entry_date else "",
            "attendance_status": item.attendance_status,
            "activity_description": item.activity_description or "",
            "checkin_at": item.checkin_at.isoformat() if item.checkin_at else None,
            "checkin_lat": item.checkin_lat,
            "checkin_lng": item.checkin_lng,
            "checkin_distance_m": round(item.checkin_distance_m, 1) if item.checkin_distance_m is not None else None,
            "checkin_photo": item.checkin_photo or "",
            "checkin_face_score": item.checkin_face_score,
            "checkout_at": item.checkout_at.isoformat() if item.checkout_at else None,
            "checkout_lat": item.checkout_lat,
            "checkout_lng": item.checkout_lng,
            "checkout_distance_m": round(item.checkout_distance_m, 1) if item.checkout_distance_m is not None else None,
            "checkout_photo": item.checkout_photo or "",
            "checkout_face_score": item.checkout_face_score,
            "created_at": str(item.created_at) if item.created_at else None,
            "updated_at": str(item.updated_at) if item.updated_at else None,
        }

    def update_workplace_location(
        self,
        db: Session,
        data: UpdateWorkplaceLocationDTO,
        payload: Dict[str, Any],
    ) -> Dict[str, Any]:
        role = self._get_payload_role(payload)
        if role in ("siswa", "student"):
            raise ValueError("Siswa tidak diperbolehkan mengubah koordinat lokasi kerja.")
        target_id = data.id_internship_supervisor
        if role in ("pembimbing_iduka", "pembimbing_pkl"):
            target_id = payload.get("supervisor_id") or payload.get("sub") or target_id

        supervisor = self.repo.find_by_id(db, target_id)
        if not supervisor:
            raise ValueError("Data tempat PKL (IDUKA) tidak ditemukan.")
        supervisor.latitude = float(data.latitude)
        supervisor.longitude = float(data.longitude)
        supervisor.radius_meters = int(data.radius_meters)
        db.commit()
        db.refresh(supervisor)
        return self.serialize(supervisor)

    def get_logbook_list(
        self,
        db: Session,
        id_registration: str,
        payload: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        InternshipLogbookModel.__table__.create(bind=db.get_bind(), checkfirst=True)
        reg = (
            db.query(InternshipRegistrationModel)
            .filter(
                InternshipRegistrationModel.id == id_registration,
                InternshipRegistrationModel.deleted_at.is_(None),
            )
            .first()
        )
        if not reg:
            raise ValueError("Data registrasi PKL tidak ditemukan.")
        self._assert_registration_access(db, reg, payload)
        reg_info = self.serialize_registration(db, reg)

        entries = (
            db.query(InternshipLogbookModel)
            .filter(InternshipLogbookModel.id_registration == id_registration)
            .order_by(InternshipLogbookModel.entry_date.desc())
            .all()
        )
        att_rows = (
            db.query(InternshipAttendanceModel)
            .filter(
                InternshipAttendanceModel.id_registration == id_registration,
                InternshipAttendanceModel.status == "HADIR",
            )
            .order_by(InternshipAttendanceModel.attendance_date.desc())
            .all()
        )
        sup_info = reg_info.get("supervisor") or {}
        return {
            "id_registration": reg.id,
            "id_internship_supervisor": reg.id_internship_supervisor,
            "nama_peserta": reg_info["student"]["name"] if reg_info.get("student") else "-",
            "kelas": reg_info["student"]["class_name"] if reg_info.get("student") else "-",
            "tempat_pkl": sup_info.get("nama_iduka") or "-",
            "workplace_latitude": sup_info.get("latitude"),
            "workplace_longitude": sup_info.get("longitude"),
            "radius_meters": sup_info.get("radius_meters") or 100,
            "attendance_dates": [
                {
                    "date": a.attendance_date.isoformat(),
                    "jam_datang": a.jam_datang or "",
                    "jam_pulang": a.jam_pulang or "",
                    "status": a.status or "HADIR",
                }
                for a in att_rows
                if a.attendance_date
            ],
            "entries": [self._serialize_logbook(e) for e in entries],
        }

    def export_logbook_pdf(
        self,
        db: Session,
        id_registration: str,
        payload: Optional[Dict[str, Any]] = None,
    ):
        """Export Jurnal Kegiatan PKL (Form G) dalam format PDF A4 Portrait."""
        from io import BytesIO
        from domains.internshipSupervisor.pkl_logbook_pdf_exporter import (
            generate_pkl_logbook_pdf_bytes,
        )

        InternshipLogbookModel.__table__.create(bind=db.get_bind(), checkfirst=True)
        reg = (
            db.query(InternshipRegistrationModel)
            .filter(
                InternshipRegistrationModel.id == id_registration,
                InternshipRegistrationModel.deleted_at.is_(None),
            )
            .first()
        )
        if not reg:
            raise ValueError("Data registrasi PKL tidak ditemukan.")
        self._assert_registration_access(db, reg, payload)
        reg_info = self.serialize_registration(db, reg)

        entries = (
            db.query(InternshipLogbookModel)
            .filter(InternshipLogbookModel.id_registration == id_registration)
            .order_by(InternshipLogbookModel.entry_date.asc())
            .all()
        )
        att_rows = (
            db.query(InternshipAttendanceModel)
            .filter(InternshipAttendanceModel.id_registration == id_registration)
            .all()
        )
        att_by_date = {
            a.attendance_date.isoformat(): a for a in att_rows if a.attendance_date
        }

        DAY_NAMES = ["Senin", "Selasa", "Rabu", "Kamis", "Jumat", "Sabtu", "Minggu"]
        BULAN_SHORT = [
            "", "Jan", "Feb", "Mar", "Apr", "Mei", "Jun",
            "Jul", "Agu", "Sep", "Okt", "Nov", "Des",
        ]

        pdf_entries: List[Dict[str, Any]] = []
        for idx, e in enumerate(entries, start=1):
            d_obj = e.entry_date
            if d_obj:
                d_iso = d_obj.isoformat()
                day_lbl = DAY_NAMES[d_obj.weekday()]
                hari_tgl = f"{day_lbl}, {d_obj.day} {BULAN_SHORT[d_obj.month]} {d_obj.year}"
            else:
                d_iso = ""
                hari_tgl = "-"

            att = att_by_date.get(d_iso)
            uraian = (e.activity_description or "").strip()
            if not uraian and (e.attendance_status or "").lower() == "libur":
                uraian = "Libur"

            catatan = ""
            if att and att.ket_tidak_hadir:
                catatan = att.ket_tidak_hadir

            pdf_entries.append(
                {
                    "no": idx,
                    "hari_tanggal": hari_tgl,
                    "uraian": uraian,
                    "catatan": catatan,
                    "paraf_signature": att.paraf_signature if att else None,
                }
            )

        stu_info = reg_info.get("student") or {}
        sup_info = reg_info.get("supervisor") or {}
        guru_info = reg_info.get("guru_pembimbing") or {}

        nama_peserta = stu_info.get("name") or "-"
        tempat_pkl_1 = sup_info.get("nama_iduka") or "-"
        pembimbing_iduka_1 = (
            reg.pembimbing_iduka
            or sup_info.get("pembimbing_iduka")
            or sup_info.get("nama_pimpinan")
            or "-"
        )
        guru_pembimbing_1 = (
            guru_info.get("name")
            or sup_info.get("guru_pembimbing_name")
            or sup_info.get("nama_pembimbing_1")
            or "-"
        )

        pdf_bytes = generate_pkl_logbook_pdf_bytes(
            nama_peserta=nama_peserta,
            tempat_pkl_1=tempat_pkl_1,
            pembimbing_iduka_1=pembimbing_iduka_1,
            guru_pembimbing_1=guru_pembimbing_1,
            entries=pdf_entries,
            footer_signature_b64=reg.footer_paraf_signature,
        )
        safe_student = "".join(
            ch if ch.isalnum() or ch in ("-", "_") else "_" for ch in nama_peserta
        ).strip("_") or id_registration[:8]
        return BytesIO(pdf_bytes), f"Jurnal_Kegiatan_PKL_{safe_student}.pdf"

    def create_logbook_entry(
        self,
        db: Session,
        data: CreateLogbookEntryDTO,
        payload: Dict[str, Any],
    ) -> Dict[str, Any]:
        InternshipLogbookModel.__table__.create(bind=db.get_bind(), checkfirst=True)
        reg = (
            db.query(InternshipRegistrationModel)
            .filter(
                InternshipRegistrationModel.id == data.id_registration,
                InternshipRegistrationModel.deleted_at.is_(None),
            )
            .first()
        )
        if not reg:
            raise ValueError("Data registrasi PKL tidak ditemukan.")
        self._assert_registration_access(db, reg, payload)

        existing = (
            db.query(InternshipLogbookModel)
            .filter(
                InternshipLogbookModel.id_registration == data.id_registration,
                InternshipLogbookModel.entry_date == data.entry_date,
            )
            .first()
        )
        status_clean = (data.attendance_status or "Kerja").strip().capitalize()
        if status_clean not in ("Kerja", "Libur"):
            raise ValueError("Status kehadiran harus 'Kerja' atau 'Libur'.")

        if status_clean == "Kerja":
            att_match = (
                db.query(InternshipAttendanceModel)
                .filter(
                    InternshipAttendanceModel.id_registration == data.id_registration,
                    InternshipAttendanceModel.attendance_date == data.entry_date,
                    InternshipAttendanceModel.status == "HADIR",
                )
                .first()
            )
            if not att_match:
                raise ValueError(
                    f"Tanggal {data.entry_date.isoformat()} belum tercatat Hadir pada Presensi Peserta PKL. Silakan isi presensi kehadiran terlebih dahulu."
                )

        desc = (data.activity_description or "").strip()
        if status_clean == "Kerja" and not desc:
            raise ValueError("Deskripsi kegiatan wajib diisi.")

        if existing:
            existing.activity_description = None if status_clean == "Libur" else desc
        else:
            entry = InternshipLogbookModel(
                id_registration=data.id_registration,
                entry_date=data.entry_date,
                attendance_status=status_clean,
                activity_description=None if status_clean == "Libur" else desc,
            )
            db.add(entry)
        db.commit()
        return self.get_logbook_list(db, data.id_registration, payload)

    # ─── Penilaian PKL (TP & Sub-TP) ────────────────────────────────────────────

    _DEFAULT_GRADE_TP_ITEMS = [
        {
            "id": "tp-1",
            "code": "1",
            "title": "Menerapkan soft skills yang dibutuhkan dalam dunia kerja (tempat PKL)",
            "ketercapaian": "",
            "score": None,
            "sub_items": [
                {
                    "id": "tp-1-1",
                    "code": "1.1",
                    "title": "Menunjukkan integritas (antara lain jujur, disiplin, komitmen dan tanggung jawab)",
                    "ketercapaian": "",
                    "score": None,
                },
                {
                    "id": "tp-1-2",
                    "code": "1.2",
                    "title": "Memiliki etos kerja",
                    "ketercapaian": "",
                    "score": None,
                },
                {
                    "id": "tp-1-3",
                    "code": "1.3",
                    "title": "Menunjukkan kemandirian, Menunjukkan Kerjasama",
                    "ketercapaian": "",
                    "score": None,
                },
                {
                    "id": "tp-1-4",
                    "code": "1.4",
                    "title": "Menunjukkan kepedulian sosial dan lingkungan",
                    "ketercapaian": "",
                    "score": None,
                },
            ],
        },
        {
            "id": "tp-2",
            "code": "2",
            "title": "Menerapkan norma, POS dan K3LH yang ada pada dunia kerja (tempat PKL)",
            "ketercapaian": "",
            "score": None,
            "sub_items": [
                {
                    "id": "tp-2-1",
                    "code": "2.1",
                    "title": "Menggunakan APD dengan tertib dan benar",
                    "ketercapaian": "",
                    "score": None,
                },
                {
                    "id": "tp-2-2",
                    "code": "2.2",
                    "title": "Melaksanakan pekerjaan sesuai POS",
                    "ketercapaian": "",
                    "score": None,
                },
            ],
        },
        {
            "id": "tp-3",
            "code": "3",
            "title": "Menerapkan kompetensi teknis pada pekerjaan sesuai POS",
            "ketercapaian": "",
            "score": None,
            "sub_items": [
                {
                    "id": "tp-3-1",
                    "code": "3.1",
                    "title": "(disesuaikan dengan alur tujuan pembelajaran)",
                    "ketercapaian": "",
                    "score": None,
                },
            ],
        },
        {
            "id": "tp-4",
            "code": "4",
            "title": "Memahami alur bisnis dunia kerja tempat PKL dan wawasan",
            "ketercapaian": "",
            "score": None,
            "sub_items": [
                {
                    "id": "tp-4-1",
                    "code": "4.1",
                    "title": "Menganalisis peluang wirausaha pada lingkungan kerja",
                    "ketercapaian": "",
                    "score": None,
                },
                {
                    "id": "tp-4-2",
                    "code": "4.2",
                    "title": "Menerapkan kemandirian dalam mengambil inisiatif dan mengembangkan keterampilan",
                    "ketercapaian": "",
                    "score": None,
                },
                {
                    "id": "tp-4-3",
                    "code": "4.3",
                    "title": "Memahami pasar potensial, tren industry dan kebutuhan pelanggan",
                    "ketercapaian": "",
                    "score": None,
                },
            ],
        },
    ]

    @staticmethod
    def _format_tp_phrase(title: str) -> str:
        cleaned = (title or "").strip().rstrip(".")
        if not cleaned:
            return "tujuan pembelajaran"
        if len(cleaned) > 1 and cleaned[0].isupper() and cleaned[1].islower():
            return cleaned[0].lower() + cleaned[1:]
        return cleaned

    def _build_tp_description(self, title: str, score: Optional[float]) -> str:
        if score is None:
            return ""
        tp_text = self._format_tp_phrase(title)
        if score > 90:
            return f"Siswa mampu {tp_text} dengan sangat baik."
        if score >= 81:
            return f"Siswa mampu {tp_text} dengan baik."
        if score >= 75:
            return f"Siswa mampu {tp_text} dengan cukup baik."
        return f"Siswa kurang baik dalam {tp_text} sesuai target industri."

    def _compute_node_recursive(self, node: Dict[str, Any], code: str) -> Dict[str, Any]:
        children_in = node.get("sub_items") or []
        children_out: List[Dict[str, Any]] = []
        child_scores: List[float] = []

        for c_idx, child in enumerate(children_in, start=1):
            c_out = self._compute_node_recursive(child, f"{code}.{c_idx}")
            children_out.append(c_out)
            if c_out.get("score") is not None:
                child_scores.append(float(c_out["score"]))

        if children_out:
            node_score = round(sum(child_scores) / len(child_scores), 2) if child_scores else None
        else:
            raw_sc = node.get("score")
            node_score = round(float(raw_sc), 2) if (raw_sc is not None and raw_sc != "") else None

        ketercapaian_val = ("Ya" if node_score >= 75 else "Tidak") if node_score is not None else ""

        return {
            "id": str(node.get("id") or f"tp-{code.replace('.', '-')}"),
            "code": code,
            "title": str(node.get("title") or "").strip(),
            "ketercapaian": ketercapaian_val,
            "score": node_score,
            "sub_items": children_out,
        }

    def _compute_grade_items(self, raw_items: List[Dict[str, Any]]) -> Dict[str, Any]:
        computed_items: List[Dict[str, Any]] = []
        tp_scores: List[float] = []

        for idx, tp in enumerate(raw_items, start=1):
            tp_out = self._compute_node_recursive(tp, str(idx))
            tp_score = tp_out.get("score")
            if tp_score is not None:
                tp_scores.append(float(tp_score))
            tp_out["description"] = self._build_tp_description(tp_out["title"], tp_score)
            computed_items.append(tp_out)

        final_score = round(sum(tp_scores) / len(tp_scores), 2) if tp_scores else None
        return {
            "items": computed_items,
            "final_score": final_score,
        }

    def _normalize_node_recursive(self, node: Dict[str, Any], code: str) -> Dict[str, Any]:
        subs = [
            self._normalize_node_recursive(sub, f"{code}.{s_idx}")
            for s_idx, sub in enumerate(node.get("sub_items") or [], start=1)
        ]
        return {
            "id": str(node.get("id") or f"tp-{code.replace('.', '-')}"),
            "code": code,
            "title": str(node.get("title") or "").strip(),
            "ketercapaian": "",
            "score": None,
            "sub_items": subs,
        }

    def _normalize_major_tp_items(self, raw_items: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        return [
            self._normalize_node_recursive(tp, str(idx))
            for idx, tp in enumerate(raw_items, start=1)
        ]

    def get_major_tp(self, db: Session, id_major: str) -> Dict[str, Any]:
        InternshipMajorTpModel.__table__.create(bind=db.get_bind(), checkfirst=True)
        major = (
            db.query(MajorModel)
            .filter(MajorModel.id_major == id_major, MajorModel.deleted_at.is_(None))
            .first()
        )
        if not major:
            raise ValueError("Data jurusan tidak ditemukan.")

        rec = (
            db.query(InternshipMajorTpModel)
            .filter(InternshipMajorTpModel.id_major == id_major)
            .first()
        )
        raw_items = json.loads(json.dumps(self._DEFAULT_GRADE_TP_ITEMS))
        if rec and rec.items_json:
            try:
                parsed = json.loads(rec.items_json)
                if isinstance(parsed, list) and len(parsed) > 0:
                    raw_items = parsed
            except Exception:
                pass

        return {
            "id_major": major.id_major,
            "major_name": major.name,
            "items": self._normalize_major_tp_items(raw_items),
            "updated_by": rec.updated_by if rec else "",
        }

    def save_major_tp(
        self,
        db: Session,
        data: SaveInternshipMajorTpDTO,
        payload: Dict[str, Any],
    ) -> Dict[str, Any]:
        InternshipMajorTpModel.__table__.create(bind=db.get_bind(), checkfirst=True)
        role = self._get_payload_role(payload)
        if role != "kaprodi":
            raise ValueError("Akses ditolak: Hanya role Kaprodi yang dapat menginput/mengubah TP PKL jurusan.")

        major = (
            db.query(MajorModel)
            .filter(MajorModel.id_major == data.id_major, MajorModel.deleted_at.is_(None))
            .first()
        )
        if not major:
            raise ValueError("Data jurusan tidak ditemukan.")

        serialized = [
            tp.model_dump() if hasattr(tp, "model_dump") else tp.dict()
            for tp in data.items
        ]
        normalized = self._normalize_major_tp_items(serialized)
        editor = str(payload.get("full_name") or payload.get("username") or "Kaprodi")

        rec = (
            db.query(InternshipMajorTpModel)
            .filter(InternshipMajorTpModel.id_major == data.id_major)
            .first()
        )
        if rec:
            rec.items_json = json.dumps(normalized, ensure_ascii=False)
            rec.updated_by = editor
        else:
            db.add(
                InternshipMajorTpModel(
                    id_major=data.id_major,
                    items_json=json.dumps(normalized, ensure_ascii=False),
                    updated_by=editor,
                )
            )
        db.commit()
        return self.get_major_tp(db, data.id_major)

    def _merge_node_recursive(
        self,
        tmpl_node: Dict[str, Any],
        saved_by_id: Dict[str, Dict[str, Any]],
        saved_by_code: Dict[str, Dict[str, Any]],
    ) -> Dict[str, Any]:
        match = saved_by_id.get(str(tmpl_node.get("id"))) or saved_by_code.get(str(tmpl_node.get("code"))) or {}
        child_tmpls = tmpl_node.get("sub_items") or []
        saved_children = match.get("sub_items") or []
        c_by_id = {str(c.get("id")): c for c in saved_children if c.get("id")}
        c_by_code = {str(c.get("code")): c for c in saved_children if c.get("code")}

        children_out = [
            self._merge_node_recursive(c, c_by_id, c_by_code)
            for c in child_tmpls
        ]
        return {
            "id": tmpl_node["id"],
            "code": tmpl_node["code"],
            "title": tmpl_node["title"],
            "ketercapaian": match.get("ketercapaian") or "",
            "score": match.get("score") if not children_out else None,
            "sub_items": children_out,
        }

    def _merge_major_tp_with_saved_grades(
        self,
        major_items: List[Dict[str, Any]],
        saved_items: List[Dict[str, Any]],
    ) -> List[Dict[str, Any]]:
        saved_tp_by_id = {str(t.get("id")): t for t in saved_items if t.get("id")}
        saved_tp_by_code = {str(t.get("code")): t for t in saved_items if t.get("code")}
        return [
            self._merge_node_recursive(tp, saved_tp_by_id, saved_tp_by_code)
            for tp in major_items
        ]

    def get_grades(
        self,
        db: Session,
        id_registration: str,
        payload: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        InternshipGradeModel.__table__.create(bind=db.get_bind(), checkfirst=True)
        InternshipMajorTpModel.__table__.create(bind=db.get_bind(), checkfirst=True)
        reg = (
            db.query(InternshipRegistrationModel)
            .filter(
                InternshipRegistrationModel.id == id_registration,
                InternshipRegistrationModel.deleted_at.is_(None),
            )
            .first()
        )
        if not reg:
            raise ValueError("Data registrasi PKL tidak ditemukan.")
        self._assert_registration_access(db, reg, payload)

        reg_info = self.serialize_registration(db, reg)
        grade_rec = (
            db.query(InternshipGradeModel)
            .filter(InternshipGradeModel.id_registration == id_registration)
            .first()
        )

        # Resolve student's major from their class
        student_cls = (
            db.query(ClassModel)
            .join(class_student_association, ClassModel.id == class_student_association.c.id_class)
            .filter(
                class_student_association.c.id_student == reg.id_student,
                ClassModel.deleted_at.is_(None),
            )
            .first()
        )
        major_obj = (
            db.query(MajorModel)
            .filter(MajorModel.id_major == student_cls.id_major, MajorModel.deleted_at.is_(None))
            .first()
            if (student_cls and student_cls.id_major)
            else None
        )
        major_tp_rec = (
            db.query(InternshipMajorTpModel)
            .filter(InternshipMajorTpModel.id_major == major_obj.id_major)
            .first()
            if major_obj
            else None
        )

        template_items = json.loads(json.dumps(self._DEFAULT_GRADE_TP_ITEMS))
        if major_tp_rec and major_tp_rec.items_json:
            try:
                parsed_major = json.loads(major_tp_rec.items_json)
                if isinstance(parsed_major, list) and len(parsed_major) > 0:
                    template_items = self._normalize_major_tp_items(parsed_major)
            except Exception:
                pass

        saved_items: List[Dict[str, Any]] = []
        if grade_rec and grade_rec.items_json:
            try:
                parsed_saved = json.loads(grade_rec.items_json)
                if isinstance(parsed_saved, list):
                    saved_items = parsed_saved
            except Exception:
                pass

        raw_items = self._merge_major_tp_with_saved_grades(template_items, saved_items)
        computed = self._compute_grade_items(raw_items)

        att_rows = (
            db.query(InternshipAttendanceModel)
            .filter(InternshipAttendanceModel.id_registration == id_registration)
            .all()
        )
        sakit_count = sum(1 for r in att_rows if (r.status or "").upper() == "SAKIT")
        izin_count = sum(1 for r in att_rows if (r.status or "").upper() == "IZIN")
        alpa_count = sum(1 for r in att_rows if (r.status or "").upper() == "ALPA")

        from domains.employee.employee_model import EmployeeModel
        from domains.users.user_model import UserModel
        from domains.auth.role_model import RoleModel
        kepsek_emp = (
            db.query(EmployeeModel)
            .join(UserModel, EmployeeModel.user_id == UserModel.id)
            .join(UserModel.roles)
            .filter(RoleModel.name.ilike("%kepala%sekolah%"), EmployeeModel.deleted_at.is_(None))
            .first()
        )
        kepsek_name = (
            (getattr(kepsek_emp, "formatted_name", None) or f"{kepsek_emp.first_name} {kepsek_emp.last_name or ''}".strip())
            if kepsek_emp
            else "-"
        )
        kepsek_niy = getattr(kepsek_emp, "niy", None) or "-" if kepsek_emp else "-"

        sup_info = reg_info.get("supervisor") or {}
        return {
            "id_registration": reg.id,
            "nama_peserta": reg_info["student"]["name"] if reg_info.get("student") else "-",
            "nis": reg_info["student"]["nis"] if reg_info.get("student") else "-",
            "nisn": reg_info["student"].get("nisn") if reg_info.get("student") else "-",
            "kelas": reg_info["student"]["class_name"] if reg_info.get("student") else "-",
            "major_name": major_obj.name if major_obj else "-",
            "periode": reg_info.get("periode") or "-",
            "start_date": reg_info.get("start_date") or "",
            "end_date": reg_info.get("end_date") or "",
            "tempat_pkl": sup_info.get("nama_iduka") or "-",
            "nama_pembimbing_iduka": reg_info.get("pembimbing_iduka") or "-",
            "nama_guru_pembimbing": reg_info.get("guru_pembimbing_name") or "-",
            "kepala_sekolah": {
                "name": kepsek_name,
                "niy": kepsek_niy,
            },
            "project_title": grade_rec.project_title if grade_rec else "",
            "notes": grade_rec.notes if grade_rec else "",
            "items": computed["items"],
            "final_score": computed["final_score"],
            "attendance_summary": {
                "sakit": sakit_count,
                "izin": izin_count,
                "alpa": alpa_count,
            },
            "updated_by": grade_rec.updated_by if grade_rec else "",
        }

    def save_grades(
        self,
        db: Session,
        data: SaveInternshipGradesDTO,
        payload: Dict[str, Any],
    ) -> Dict[str, Any]:
        InternshipGradeModel.__table__.create(bind=db.get_bind(), checkfirst=True)
        role = self._get_payload_role(payload)
        if role in ("siswa", "student"):
            raise ValueError("Siswa tidak dapat mengubah nilai PKL. Hanya Pembimbing PKL / Pembimbing IDUKA yang dapat menginput nilai.")

        reg = (
            db.query(InternshipRegistrationModel)
            .filter(
                InternshipRegistrationModel.id == data.id_registration,
                InternshipRegistrationModel.deleted_at.is_(None),
            )
            .first()
        )
        if not reg:
            raise ValueError("Data registrasi PKL tidak ditemukan.")
        self._assert_registration_access(db, reg, payload)

        serialized_items = []
        for tp in data.items:
            tp_dict = tp.model_dump() if hasattr(tp, "model_dump") else tp.dict()
            for sub in tp_dict.get("sub_items") or []:
                sc = sub.get("score")
                if sc is not None and (sc < 0 or sc > 100):
                    raise ValueError(f"Nilai untuk '{sub.get('title')}' harus antara 0 sampai 100.")
            sc_tp = tp_dict.get("score")
            if sc_tp is not None and (sc_tp < 0 or sc_tp > 100):
                raise ValueError(f"Nilai untuk '{tp_dict.get('title')}' harus antara 0 sampai 100.")
            serialized_items.append(tp_dict)

        computed = self._compute_grade_items(serialized_items)
        editor = str(payload.get("full_name") or payload.get("username") or "Pembimbing")

        rec = (
            db.query(InternshipGradeModel)
            .filter(InternshipGradeModel.id_registration == data.id_registration)
            .first()
        )
        if rec:
            rec.project_title = (data.project_title or "").strip() or None
            rec.notes = (data.notes or "").strip() or None
            rec.items_json = json.dumps(computed["items"], ensure_ascii=False)
            rec.updated_by = editor
        else:
            db.add(
                InternshipGradeModel(
                    id_registration=data.id_registration,
                    project_title=(data.project_title or "").strip() or None,
                    notes=(data.notes or "").strip() or None,
                    items_json=json.dumps(computed["items"], ensure_ascii=False),
                    updated_by=editor,
                )
            )
        db.commit()
        return self.get_grades(db, data.id_registration, payload)

    def export_grades_docx(
        self,
        db: Session,
        id_registration: str,
        payload: Optional[Dict[str, Any]] = None,
    ) -> io.BytesIO:
        from docx import Document
        from docx.shared import Pt, Cm
        from docx.enum.text import WD_ALIGN_PARAGRAPH
        from docx.enum.table import WD_TABLE_ALIGNMENT

        data = self.get_grades(db, id_registration, payload)
        doc = Document()
        for section in doc.sections:
            section.top_margin = Cm(1.5)
            section.bottom_margin = Cm(1.5)
            section.left_margin = Cm(1.8)
            section.right_margin = Cm(1.8)

        title = doc.add_paragraph()
        title.alignment = WD_ALIGN_PARAGRAPH.CENTER
        r1 = title.add_run("DAFTAR NILAI MURID MATA PELAJARAN PKL\n")
        r1.bold = True
        r1.font.size = Pt(12)
        r2 = title.add_run("SMK XAVERIUS PALEMBANG\n")
        r2.bold = True
        r2.font.size = Pt(12)
        r3 = title.add_run(f"TAHUN {data.get('periode') or '2026/2027'}")
        r3.bold = True
        r3.font.size = Pt(11)

        info_table = doc.add_table(rows=5, cols=2)
        info_table.alignment = WD_TABLE_ALIGNMENT.CENTER
        info_rows = [
            ("Nama Peserta Didik", f": {data['nama_peserta']} (NIS: {data['nis']})"),
            ("Tempat PKL", f": {data['tempat_pkl']}"),
            ("Nama Pembimbing IDUKA", f": {data['nama_pembimbing_iduka']}"),
            ("Nama Guru Pembimbing", f": {data['nama_guru_pembimbing']}"),
            ("Pekerjaan/Proyek", f": {data.get('project_title') or '-'}"),
        ]
        for idx, (lbl, val) in enumerate(info_rows):
            c0, c1 = info_table.rows[idx].cells
            c0.width = Cm(5.5)
            c1.width = Cm(11.5)
            p0 = c0.paragraphs[0]
            p0.paragraph_format.space_after = Pt(2)
            r_lbl = p0.add_run(lbl)
            r_lbl.bold = True
            r_lbl.font.size = Pt(10)
            p1 = c1.paragraphs[0]
            p1.paragraph_format.space_after = Pt(2)
            r_val = p1.add_run(val)
            r_val.font.size = Pt(10)

        doc.add_paragraph().paragraph_format.space_after = Pt(4)

        table = doc.add_table(rows=1, cols=4)
        table.style = "Table Grid"
        table.alignment = WD_TABLE_ALIGNMENT.CENTER
        headers = ["No", "Tujuan Pembelajaran / Indikator", "Ketercapaian\nYa/Tidak", "Nilai"]
        widths = [Cm(1.2), Cm(10.5), Cm(2.8), Cm(2.5)]
        for i, h_text in enumerate(headers):
            cell = table.rows[0].cells[i]
            cell.width = widths[i]
            p = cell.paragraphs[0]
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER if i != 1 else WD_ALIGN_PARAGRAPH.LEFT
            run = p.add_run(h_text)
            run.bold = True
            run.font.size = Pt(9.5)

        for tp in data["items"]:
            row_tp = table.add_row().cells
            row_tp[0].paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.CENTER
            r_no = row_tp[0].paragraphs[0].add_run(str(tp["code"]))
            r_no.bold = True
            r_no.font.size = Pt(9.5)

            r_title = row_tp[1].paragraphs[0].add_run(tp["title"])
            r_title.bold = True
            r_title.font.size = Pt(9.5)

            subs = tp.get("sub_items") or []
            if not subs:
                row_tp[2].paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.CENTER
                row_tp[2].paragraphs[0].add_run(tp.get("ketercapaian") or "-").font.size = Pt(9.5)
                row_tp[3].paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.CENTER
                row_tp[3].paragraphs[0].add_run(str(tp["score"]) if tp.get("score") is not None else "-").font.size = Pt(9.5)
            else:
                for sub in subs:
                    r_sub = table.add_row().cells
                    r_sub[1].paragraphs[0].add_run(f"{sub['code']}. {sub['title']}").font.size = Pt(9)
                    r_sub[2].paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.CENTER
                    r_sub[2].paragraphs[0].add_run(sub.get("ketercapaian") or "-").font.size = Pt(9)
                    r_sub[3].paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.CENTER
                    r_sub[3].paragraphs[0].add_run(str(sub["score"]) if sub.get("score") is not None else "-").font.size = Pt(9)

            row_skor = table.add_row().cells
            r_sk_lbl = row_skor[1].paragraphs[0].add_run("SKOR")
            r_sk_lbl.bold = True
            r_sk_lbl.font.size = Pt(9)
            row_skor[3].paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.CENTER
            r_sk_val = row_skor[3].paragraphs[0].add_run(str(tp["score"]) if tp.get("score") is not None else "-")
            r_sk_val.bold = True
            r_sk_val.font.size = Pt(9.5)

        doc.add_paragraph().paragraph_format.space_after = Pt(6)
        att = data["attendance_summary"]
        att_table = doc.add_table(rows=4, cols=2)
        att_table.style = "Table Grid"
        att_table.rows[0].cells[0].merge(att_table.rows[0].cells[1])
        r_ah = att_table.rows[0].cells[0].paragraphs[0].add_run("Kehadiran")
        r_ah.bold = True
        r_ah.font.size = Pt(9.5)
        for i, (lbl, cnt) in enumerate(
            [("Sakit", att["sakit"]), ("Izin", att["izin"]), ("Tanpa Keterangan", att["alpa"])],
            start=1,
        ):
            att_table.rows[i].cells[0].paragraphs[0].add_run(lbl).font.size = Pt(9)
            att_table.rows[i].cells[1].paragraphs[0].add_run(f": {cnt} Hari").font.size = Pt(9)

        doc.add_paragraph().paragraph_format.space_after = Pt(8)
        sign_table = doc.add_table(rows=1, cols=2)
        sign_table.alignment = WD_TABLE_ALIGNMENT.CENTER
        p_left = sign_table.rows[0].cells[0].paragraphs[0]
        p_left.add_run(f"\nGuru Pembimbing,\n\n\n\n{data['nama_guru_pembimbing']}").font.size = Pt(9.5)
        p_right = sign_table.rows[0].cells[1].paragraphs[0]
        p_right.alignment = WD_ALIGN_PARAGRAPH.LEFT
        p_right.add_run(
            f"Palembang, .................... {datetime.now().year}\nPembimbing IDUKA,\n\n\n\n{data['nama_pembimbing_iduka']}"
        ).font.size = Pt(9.5)

        buf = io.BytesIO()
        doc.save(buf)
        buf.seek(0)
        return buf

    def export_rapor_pkl_docx(
        self,
        db: Session,
        id_registration: str,
        payload: Optional[Dict[str, Any]] = None,
    ) -> io.BytesIO:
        from docx import Document
        from docx.shared import Pt, Cm
        from docx.enum.text import WD_ALIGN_PARAGRAPH
        from docx.enum.table import WD_TABLE_ALIGNMENT

        data = self.get_grades(db, id_registration, payload)
        doc = Document()
        for section in doc.sections:
            section.top_margin = Cm(1.5)
            section.bottom_margin = Cm(1.5)
            section.left_margin = Cm(1.8)
            section.right_margin = Cm(1.8)

        title = doc.add_paragraph()
        title.alignment = WD_ALIGN_PARAGRAPH.CENTER
        r1 = title.add_run("SMK XAVERIUS PALEMBANG\n")
        r1.bold = True
        r1.font.size = Pt(12)
        r2 = title.add_run(f"TAHUN PELAJARAN {data.get('periode') or '2026/2027'}")
        r2.bold = True
        r2.font.size = Pt(11)

        info_table = doc.add_table(rows=8, cols=2)
        info_table.alignment = WD_TABLE_ALIGNMENT.CENTER
        info_rows = [
            ("Nama Peserta Didik", f": {data['nama_peserta']}"),
            ("NIS / NISN", f": {data.get('nisn') or data['nis']}"),
            ("Kelas", f": {data.get('kelas') or '-'}"),
            ("Program / Konsentrasi Keahlian", f": {data.get('major_name') or '-'}"),
            ("Tempat PKL", f": {data['tempat_pkl']}"),
            ("Tanggal PKL", f": Mulai : {data.get('start_date') or '-'}   Selesai : {data.get('end_date') or '-'}"),
            ("Nama Pembimbing IDUKA", f": {data['nama_pembimbing_iduka']}"),
            ("Nama Guru Pembimbing", f": {data['nama_guru_pembimbing']}"),
        ]
        for idx, (lbl, val) in enumerate(info_rows):
            c0, c1 = info_table.rows[idx].cells
            c0.width = Cm(5.8)
            c1.width = Cm(11.2)
            p0 = c0.paragraphs[0]
            p0.paragraph_format.space_after = Pt(1.5)
            p0.add_run(lbl).font.size = Pt(9.5)
            p1 = c1.paragraphs[0]
            p1.paragraph_format.space_after = Pt(1.5)
            p1.add_run(val).font.size = Pt(9.5)

        doc.add_paragraph().paragraph_format.space_after = Pt(4)

        table = doc.add_table(rows=1, cols=3)
        table.style = "Table Grid"
        table.alignment = WD_TABLE_ALIGNMENT.CENTER
        headers = ["TUJUAN PEMBELAJARAN", "SKOR", "DESKRIPSI"]
        widths = [Cm(5.8), Cm(1.8), Cm(9.4)]
        for i, h_text in enumerate(headers):
            cell = table.rows[0].cells[i]
            cell.width = widths[i]
            p = cell.paragraphs[0]
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            r = p.add_run(h_text)
            r.bold = True
            r.font.size = Pt(9.5)

        for tp in data["items"]:
            row = table.add_row().cells
            row[0].width = widths[0]
            row[1].width = widths[1]
            row[2].width = widths[2]
            row[0].paragraphs[0].add_run(tp["title"]).font.size = Pt(9)
            p_sc = row[1].paragraphs[0]
            p_sc.alignment = WD_ALIGN_PARAGRAPH.CENTER
            r_sc = p_sc.add_run(str(tp["score"]) if tp.get("score") is not None else "-")
            r_sc.bold = True
            r_sc.font.size = Pt(9.5)
            row[2].paragraphs[0].add_run(tp.get("description") or "-").font.size = Pt(9)

        doc.add_paragraph().paragraph_format.space_after = Pt(4)
        cat_table = doc.add_table(rows=1, cols=1)
        cat_table.style = "Table Grid"
        cat_cell = cat_table.rows[0].cells[0]
        p_cat = cat_cell.paragraphs[0]
        r_cl = p_cat.add_run("Catatan:\n")
        r_cl.bold = True
        r_cl.font.size = Pt(9.5)
        default_note = f"Siswa telah mengikuti kegiatan PKL bidang {data.get('major_name') or 'keahlian'} sesuai bidang usaha tempat praktik kerja lapangan."
        p_cat.add_run(data.get("notes") or default_note).font.size = Pt(9)

        doc.add_paragraph().paragraph_format.space_after = Pt(4)
        att = data["attendance_summary"]
        att_table = doc.add_table(rows=4, cols=2)
        att_table.style = "Table Grid"
        att_table.rows[0].cells[0].merge(att_table.rows[0].cells[1])
        r_ah = att_table.rows[0].cells[0].paragraphs[0].add_run("Kehadiran")
        r_ah.bold = True
        r_ah.font.size = Pt(9.5)
        for i, (lbl, cnt) in enumerate(
            [("Sakit", att["sakit"]), ("Izin", att["izin"]), ("Tanpa Keterangan", att["alpa"])],
            start=1,
        ):
            att_table.rows[i].cells[0].paragraphs[0].add_run(lbl).font.size = Pt(9)
            att_table.rows[i].cells[1].paragraphs[0].add_run(f": {cnt or '-'} Hari").font.size = Pt(9)

        doc.add_paragraph().paragraph_format.space_after = Pt(8)
        kepsek = data.get("kepala_sekolah") or {}
        sign_table = doc.add_table(rows=1, cols=2)
        sign_table.alignment = WD_TABLE_ALIGNMENT.CENTER
        p_left = sign_table.rows[0].cells[0].paragraphs[0]
        p_left.add_run(
            f"\nKepala Sekolah,\n\n\n\n{kepsek.get('name') or '-'}\nNIY. {kepsek.get('niy') or '-'}"
        ).font.size = Pt(9.5)
        p_right = sign_table.rows[0].cells[1].paragraphs[0]
        p_right.add_run(
            f"Palembang, .................... {datetime.now().year}\nPembimbing Dunia Kerja,\n\n\n\n{data['nama_pembimbing_iduka']}"
        ).font.size = Pt(9.5)

        buf = io.BytesIO()
        doc.save(buf)
        buf.seek(0)
        return buf

    def update_logbook_description(
        self,
        db: Session,
        logbook_id: str,
        data: UpdateLogbookDescriptionDTO,
        payload: Dict[str, Any],
    ) -> Dict[str, Any]:
        entry = (
            db.query(InternshipLogbookModel)
            .filter(InternshipLogbookModel.id == logbook_id)
            .first()
        )
        if not entry:
            raise ValueError("Entri logbook tidak ditemukan.")
        reg = (
            db.query(InternshipRegistrationModel)
            .filter(InternshipRegistrationModel.id == entry.id_registration)
            .first()
        )
        if not reg:
            raise ValueError("Data registrasi PKL tidak ditemukan.")
        self._assert_registration_access(db, reg, payload)

        if entry.attendance_status != "Kerja":
            raise ValueError("Deskripsi kegiatan hanya dapat diubah pada entri berstatus 'Kerja'.")
        desc = (data.activity_description or "").strip()
        if not desc:
            raise ValueError("Deskripsi kegiatan wajib diisi.")

        entry.activity_description = desc
        db.commit()
        return self.get_logbook_list(db, entry.id_registration, payload)

    def _verify_student_face_and_liveness(
        self,
        db: Session,
        student: StudentModel,
        face_image_base64: str,
        liveness_image_base64: Optional[str] = None,
        liveness_challenge: Optional[str] = "TOLEH_KIRI",
    ) -> float:
        from domains.uploadFile.upload_file_model import UploadFileModel
        from domains.attendance.attendance_service import AttendanceService

        student_name = f"{student.first_name} {student.last_name or ''}".strip()
        if not student.profile_url:
            raise ValueError(
                f"Siswa {student_name} belum memiliki foto profil referensi terdaftar untuk verifikasi wajah."
            )
        upload_rec = (
            db.query(UploadFileModel)
            .filter(UploadFileModel.id == student.profile_url)
            .first()
        )
        if not upload_rec or not upload_rec.file_url:
            raise ValueError(f"File foto profil referensi siswa {student_name} tidak ditemukan di server.")

        ref_path = upload_rec.file_url
        if not os.path.isabs(ref_path):
            ref_path = os.path.join(os.getcwd(), ref_path)
        if not os.path.exists(ref_path):
            raise ValueError(f"File foto profil referensi siswa {student_name} tidak tersedia di penyimpanan.")

        def _write_b64_tmp(b64_str: str) -> str:
            raw = b64_str.split(",", 1)[1] if "," in b64_str else b64_str
            img_bytes = base64.b64decode(raw)
            with tempfile.NamedTemporaryFile(delete=False, suffix=".jpg") as f:
                f.write(img_bytes)
                return f.name

        tmp_path = None
        liveness_path = None
        try:
            tmp_path = _write_b64_tmp(face_image_base64)
            has_liveness = bool(liveness_image_base64 and liveness_image_base64 != face_image_base64)
            if has_liveness and liveness_image_base64:
                liveness_path = _write_b64_tmp(liveness_image_base64)

            att_svc = AttendanceService()
            att_svc._warmup_deepface_safe()
            from deepface import DeepFace

            att_svc._resize_image_for_inference(tmp_path)
            main_det = att_svc._extract_main_face_with_spoof(DeepFace, tmp_path)
            att_svc._validate_face_distance_and_spoof(tmp_path, main_det, check_spoof=True)

            if liveness_path:
                att_svc._resize_image_for_inference(liveness_path)
                live_det = att_svc._extract_main_face_with_spoof(DeepFace, liveness_path)
                att_svc._verify_active_liveness(
                    DeepFace, tmp_path, main_det, liveness_path, live_det, challenge=liveness_challenge
                )

            verify_res = DeepFace.verify(
                img1_path=ref_path,
                img2_path=tmp_path,
                model_name="ArcFace",
                detector_backend="yunet",
                enforce_detection=False,
                distance_metric="cosine",
            )
            distance = float(verify_res.get("distance", 1.0))
            threshold = float(verify_res.get("threshold", 0.68))
            verified = bool(verify_res.get("verified")) or distance <= threshold
            score_pct = round(max(0.0, min(100.0, (1.0 - distance) * 100.0)), 1)
            if not verified:
                raise ValueError(
                    f"Verifikasi wajah ditolak! Wajah tidak cocok dengan foto referensi {student_name} (skor: {score_pct}%). Silakan coba ulang."
                )
            return score_pct
        finally:
            for p in (tmp_path, liveness_path):
                if p and os.path.exists(p):
                    try:
                        os.remove(p)
                    except Exception:
                        pass

    def submit_logbook_attendance(
        self,
        db: Session,
        data: LogbookAttendanceCheckDTO,
        payload: Dict[str, Any],
    ) -> Dict[str, Any]:
        InternshipLogbookModel.__table__.create(bind=db.get_bind(), checkfirst=True)
        reg = (
            db.query(InternshipRegistrationModel)
            .filter(
                InternshipRegistrationModel.id == data.id_registration,
                InternshipRegistrationModel.deleted_at.is_(None),
            )
            .first()
        )
        if not reg:
            raise ValueError("Data registrasi PKL tidak ditemukan.")
        self._assert_registration_access(db, reg, payload)

        supervisor = self.repo.find_by_id(db, reg.id_internship_supervisor)
        if not supervisor:
            raise ValueError("Data tempat PKL (IDUKA) tidak ditemukan.")
        if supervisor.latitude is None or supervisor.longitude is None:
            raise ValueError(
                f"Koordinat lokasi kerja ({supervisor.nama_iduka}) belum diatur. Minta Pembimbing IDUKA atau Admin mengatur titik GPS lokasi kerja terlebih dahulu."
            )

        radius_limit = supervisor.radius_meters if supervisor.radius_meters is not None else 100
        distance_m = self._haversine_meters(
            float(data.latitude),
            float(data.longitude),
            float(supervisor.latitude),
            float(supervisor.longitude),
        )
        if distance_m > radius_limit:
            raise ValueError(
                f"Absen ditolak! Posisi Anda berada di luar radius lokasi kerja ({round(distance_m)} meter dari {supervisor.nama_iduka}, batas maksimal {radius_limit} meter)."
            )

        student = (
            db.query(StudentModel)
            .filter(StudentModel.id == reg.id_student, StudentModel.deleted_at.is_(None))
            .first()
        )
        if not student:
            raise ValueError("Data siswa tidak ditemukan.")

        action = (data.action or "").strip().lower()
        if action not in ("checkin", "checkout"):
            raise ValueError("Aksi absensi harus 'checkin' atau 'checkout'.")

        entry = (
            db.query(InternshipLogbookModel)
            .filter(
                InternshipLogbookModel.id_registration == data.id_registration,
                InternshipLogbookModel.entry_date == data.entry_date,
            )
            .first()
        )

        if entry and entry.attendance_status == "Libur":
            raise ValueError("Tanggal ini berstatus 'Libur', tidak memerlukan Absen Masuk/Pulang.")
        if action == "checkin" and entry and entry.checkin_at is not None:
            raise ValueError("Absen Masuk untuk tanggal ini sudah tercatat dan tidak dapat diubah.")
        if action == "checkout":
            if not entry or entry.checkin_at is None:
                raise ValueError("Absen Pulang hanya bisa dilakukan setelah Absen Masuk.")
            if entry.checkout_at is not None:
                raise ValueError("Absen Pulang untuk tanggal ini sudah tercatat dan tidak dapat diubah.")

        desc = (data.activity_description or "").strip()
        if action == "checkin" and not entry and not desc:
            raise ValueError("Deskripsi kegiatan wajib diisi untuk status 'Kerja'.")

        face_score = self._verify_student_face_and_liveness(
            db,
            student,
            data.face_image_base64,
            data.liveness_image_base64,
            data.liveness_challenge,
        )

        now_dt = datetime.now()
        if not entry:
            entry = InternshipLogbookModel(
                id_registration=data.id_registration,
                entry_date=data.entry_date,
                attendance_status="Kerja",
                activity_description=desc,
            )
            db.add(entry)
        elif desc:
            entry.activity_description = desc

        if action == "checkin":
            entry.checkin_at = now_dt
            entry.checkin_lat = float(data.latitude)
            entry.checkin_lng = float(data.longitude)
            entry.checkin_distance_m = round(distance_m, 1)
            entry.checkin_photo = data.face_image_base64
            entry.checkin_face_score = face_score
        else:
            entry.checkout_at = now_dt
            entry.checkout_lat = float(data.latitude)
            entry.checkout_lng = float(data.longitude)
            entry.checkout_distance_m = round(distance_m, 1)
            entry.checkout_photo = data.face_image_base64
            entry.checkout_face_score = face_score

        db.commit()
        return self.get_logbook_list(db, data.id_registration, payload)

    # ─── Penilaian PKL (TP & Sub-TP) ────────────────────────────────────────────

    _DEFAULT_GRADE_TP_ITEMS = [
        {
            "id": "tp-1",
            "code": "1",
            "title": "Menerapkan soft skills yang dibutuhkan dalam dunia kerja (tempat PKL)",
            "ketercapaian": "",
            "score": None,
            "sub_items": [
                {
                    "id": "tp-1-1",
                    "code": "1.1",
                    "title": "Menunjukkan integritas (antara lain jujur, disiplin, komitmen dan tanggung jawab)",
                    "ketercapaian": "",
                    "score": None,
                },
                {
                    "id": "tp-1-2",
                    "code": "1.2",
                    "title": "Memiliki etos kerja",
                    "ketercapaian": "",
                    "score": None,
                },
                {
                    "id": "tp-1-3",
                    "code": "1.3",
                    "title": "Menunjukkan kemandirian, Menunjukkan Kerjasama",
                    "ketercapaian": "",
                    "score": None,
                },
                {
                    "id": "tp-1-4",
                    "code": "1.4",
                    "title": "Menunjukkan kepedulian sosial dan lingkungan",
                    "ketercapaian": "",
                    "score": None,
                },
            ],
        },
        {
            "id": "tp-2",
            "code": "2",
            "title": "Menerapkan norma, POS dan K3LH yang ada pada dunia kerja (tempat PKL)",
            "ketercapaian": "",
            "score": None,
            "sub_items": [
                {
                    "id": "tp-2-1",
                    "code": "2.1",
                    "title": "Menggunakan APD dengan tertib dan benar",
                    "ketercapaian": "",
                    "score": None,
                },
                {
                    "id": "tp-2-2",
                    "code": "2.2",
                    "title": "Melaksanakan pekerjaan sesuai POS",
                    "ketercapaian": "",
                    "score": None,
                },
            ],
        },
        {
            "id": "tp-3",
            "code": "3",
            "title": "Menerapkan kompetensi teknis pada pekerjaan sesuai POS",
            "ketercapaian": "",
            "score": None,
            "sub_items": [
                {
                    "id": "tp-3-1",
                    "code": "3.1",
                    "title": "(disesuaikan dengan alur tujuan pembelajaran)",
                    "ketercapaian": "",
                    "score": None,
                },
            ],
        },
        {
            "id": "tp-4",
            "code": "4",
            "title": "Memahami alur bisnis dunia kerja tempat PKL dan wawasan",
            "ketercapaian": "",
            "score": None,
            "sub_items": [
                {
                    "id": "tp-4-1",
                    "code": "4.1",
                    "title": "Menganalisis peluang wirausaha pada lingkungan kerja",
                    "ketercapaian": "",
                    "score": None,
                },
                {
                    "id": "tp-4-2",
                    "code": "4.2",
                    "title": "Menerapkan kemandirian dalam mengambil inisiatif dan mengembangkan keterampilan",
                    "ketercapaian": "",
                    "score": None,
                },
                {
                    "id": "tp-4-3",
                    "code": "4.3",
                    "title": "Memahami pasar potensial, tren industry dan kebutuhan pelanggan",
                    "ketercapaian": "",
                    "score": None,
                },
            ],
        },
    ]

    @staticmethod
    def _format_tp_phrase(title: str) -> str:
        cleaned = (title or "").strip().rstrip(".")
        if not cleaned:
            return "tujuan pembelajaran"
        if len(cleaned) > 1 and cleaned[0].isupper() and cleaned[1].islower():
            return cleaned[0].lower() + cleaned[1:]
        return cleaned

    def _build_tp_description(self, title: str, score: Optional[float]) -> str:
        if score is None:
            return ""
        tp_text = self._format_tp_phrase(title)
        if score > 90:
            return f"Siswa mampu {tp_text} dengan sangat baik."
        if score >= 81:
            return f"Siswa mampu {tp_text} dengan baik."
        if score >= 75:
            return f"Siswa mampu {tp_text} dengan cukup baik."
        return f"Siswa kurang baik dalam {tp_text} sesuai target industri."

    def _compute_node_recursive(self, node: Dict[str, Any], code: str) -> Dict[str, Any]:
        children_in = node.get("sub_items") or []
        children_out: List[Dict[str, Any]] = []
        child_scores: List[float] = []

        for c_idx, child in enumerate(children_in, start=1):
            c_out = self._compute_node_recursive(child, f"{code}.{c_idx}")
            children_out.append(c_out)
            if c_out.get("score") is not None:
                child_scores.append(float(c_out["score"]))

        if children_out:
            node_score = round(sum(child_scores) / len(child_scores), 2) if child_scores else None
        else:
            raw_sc = node.get("score")
            node_score = round(float(raw_sc), 2) if (raw_sc is not None and raw_sc != "") else None

        ketercapaian_val = ("Ya" if node_score >= 75 else "Tidak") if node_score is not None else ""

        return {
            "id": str(node.get("id") or f"tp-{code.replace('.', '-')}"),
            "code": code,
            "title": str(node.get("title") or "").strip(),
            "ketercapaian": ketercapaian_val,
            "score": node_score,
            "sub_items": children_out,
        }

    def _compute_grade_items(self, raw_items: List[Dict[str, Any]]) -> Dict[str, Any]:
        computed_items: List[Dict[str, Any]] = []
        tp_scores: List[float] = []

        for idx, tp in enumerate(raw_items, start=1):
            tp_out = self._compute_node_recursive(tp, str(idx))
            tp_score = tp_out.get("score")
            if tp_score is not None:
                tp_scores.append(float(tp_score))
            tp_out["description"] = self._build_tp_description(tp_out["title"], tp_score)
            computed_items.append(tp_out)

        final_score = round(sum(tp_scores) / len(tp_scores), 2) if tp_scores else None
        return {
            "items": computed_items,
            "final_score": final_score,
        }

    def _normalize_node_recursive(self, node: Dict[str, Any], code: str) -> Dict[str, Any]:
        subs = [
            self._normalize_node_recursive(sub, f"{code}.{s_idx}")
            for s_idx, sub in enumerate(node.get("sub_items") or [], start=1)
        ]
        return {
            "id": str(node.get("id") or f"tp-{code.replace('.', '-')}"),
            "code": code,
            "title": str(node.get("title") or "").strip(),
            "ketercapaian": "",
            "score": None,
            "sub_items": subs,
        }

    def _normalize_major_tp_items(self, raw_items: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        return [
            self._normalize_node_recursive(tp, str(idx))
            for idx, tp in enumerate(raw_items, start=1)
        ]

    def get_major_tp(self, db: Session, id_major: str) -> Dict[str, Any]:
        InternshipMajorTpModel.__table__.create(bind=db.get_bind(), checkfirst=True)
        major = (
            db.query(MajorModel)
            .filter(MajorModel.id_major == id_major, MajorModel.deleted_at.is_(None))
            .first()
        )
        if not major:
            raise ValueError("Data jurusan tidak ditemukan.")

        rec = (
            db.query(InternshipMajorTpModel)
            .filter(InternshipMajorTpModel.id_major == id_major)
            .first()
        )
        raw_items = json.loads(json.dumps(self._DEFAULT_GRADE_TP_ITEMS))
        if rec and rec.items_json:
            try:
                parsed = json.loads(rec.items_json)
                if isinstance(parsed, list) and len(parsed) > 0:
                    raw_items = parsed
            except Exception:
                pass

        return {
            "id_major": major.id_major,
            "major_name": major.name,
            "items": self._normalize_major_tp_items(raw_items),
            "updated_by": rec.updated_by if rec else "",
        }

    def save_major_tp(
        self,
        db: Session,
        data: SaveInternshipMajorTpDTO,
        payload: Dict[str, Any],
    ) -> Dict[str, Any]:
        InternshipMajorTpModel.__table__.create(bind=db.get_bind(), checkfirst=True)
        role = self._get_payload_role(payload)
        if role != "kaprodi":
            raise ValueError("Akses ditolak: Hanya role Kaprodi yang dapat menginput/mengubah TP PKL jurusan.")

        major = (
            db.query(MajorModel)
            .filter(MajorModel.id_major == data.id_major, MajorModel.deleted_at.is_(None))
            .first()
        )
        if not major:
            raise ValueError("Data jurusan tidak ditemukan.")

        serialized = [
            tp.model_dump() if hasattr(tp, "model_dump") else tp.dict()
            for tp in data.items
        ]
        normalized = self._normalize_major_tp_items(serialized)
        editor = str(payload.get("full_name") or payload.get("username") or "Kaprodi")

        rec = (
            db.query(InternshipMajorTpModel)
            .filter(InternshipMajorTpModel.id_major == data.id_major)
            .first()
        )
        if rec:
            rec.items_json = json.dumps(normalized, ensure_ascii=False)
            rec.updated_by = editor
        else:
            db.add(
                InternshipMajorTpModel(
                    id_major=data.id_major,
                    items_json=json.dumps(normalized, ensure_ascii=False),
                    updated_by=editor,
                )
            )
        db.commit()
        return self.get_major_tp(db, data.id_major)

    def _merge_node_recursive(
        self,
        tmpl_node: Dict[str, Any],
        saved_by_id: Dict[str, Dict[str, Any]],
        saved_by_code: Dict[str, Dict[str, Any]],
    ) -> Dict[str, Any]:
        match = saved_by_id.get(str(tmpl_node.get("id"))) or saved_by_code.get(str(tmpl_node.get("code"))) or {}
        child_tmpls = tmpl_node.get("sub_items") or []
        saved_children = match.get("sub_items") or []
        c_by_id = {str(c.get("id")): c for c in saved_children if c.get("id")}
        c_by_code = {str(c.get("code")): c for c in saved_children if c.get("code")}

        children_out = [
            self._merge_node_recursive(c, c_by_id, c_by_code)
            for c in child_tmpls
        ]
        return {
            "id": tmpl_node["id"],
            "code": tmpl_node["code"],
            "title": tmpl_node["title"],
            "ketercapaian": match.get("ketercapaian") or "",
            "score": match.get("score") if not children_out else None,
            "sub_items": children_out,
        }

    def _merge_major_tp_with_saved_grades(
        self,
        major_items: List[Dict[str, Any]],
        saved_items: List[Dict[str, Any]],
    ) -> List[Dict[str, Any]]:
        saved_tp_by_id = {str(t.get("id")): t for t in saved_items if t.get("id")}
        saved_tp_by_code = {str(t.get("code")): t for t in saved_items if t.get("code")}
        return [
            self._merge_node_recursive(tp, saved_tp_by_id, saved_tp_by_code)
            for tp in major_items
        ]

    def get_grades(
        self,
        db: Session,
        id_registration: str,
        payload: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        InternshipGradeModel.__table__.create(bind=db.get_bind(), checkfirst=True)
        InternshipMajorTpModel.__table__.create(bind=db.get_bind(), checkfirst=True)
        reg = (
            db.query(InternshipRegistrationModel)
            .filter(
                InternshipRegistrationModel.id == id_registration,
                InternshipRegistrationModel.deleted_at.is_(None),
            )
            .first()
        )
        if not reg:
            raise ValueError("Data registrasi PKL tidak ditemukan.")
        self._assert_registration_access(db, reg, payload)

        reg_info = self.serialize_registration(db, reg)
        grade_rec = (
            db.query(InternshipGradeModel)
            .filter(InternshipGradeModel.id_registration == id_registration)
            .first()
        )

        # Resolve student's major from their class
        student_cls = (
            db.query(ClassModel)
            .join(class_student_association, ClassModel.id == class_student_association.c.id_class)
            .filter(
                class_student_association.c.id_student == reg.id_student,
                ClassModel.deleted_at.is_(None),
            )
            .first()
        )
        major_obj = (
            db.query(MajorModel)
            .filter(MajorModel.id_major == student_cls.id_major, MajorModel.deleted_at.is_(None))
            .first()
            if (student_cls and student_cls.id_major)
            else None
        )
        major_tp_rec = (
            db.query(InternshipMajorTpModel)
            .filter(InternshipMajorTpModel.id_major == major_obj.id_major)
            .first()
            if major_obj
            else None
        )

        template_items = json.loads(json.dumps(self._DEFAULT_GRADE_TP_ITEMS))
        if major_tp_rec and major_tp_rec.items_json:
            try:
                parsed_major = json.loads(major_tp_rec.items_json)
                if isinstance(parsed_major, list) and len(parsed_major) > 0:
                    template_items = self._normalize_major_tp_items(parsed_major)
            except Exception:
                pass

        saved_items: List[Dict[str, Any]] = []
        if grade_rec and grade_rec.items_json:
            try:
                parsed_saved = json.loads(grade_rec.items_json)
                if isinstance(parsed_saved, list):
                    saved_items = parsed_saved
            except Exception:
                pass

        raw_items = self._merge_major_tp_with_saved_grades(template_items, saved_items)
        computed = self._compute_grade_items(raw_items)

        att_rows = (
            db.query(InternshipAttendanceModel)
            .filter(InternshipAttendanceModel.id_registration == id_registration)
            .all()
        )
        sakit_count = sum(1 for r in att_rows if (r.status or "").upper() == "SAKIT")
        izin_count = sum(1 for r in att_rows if (r.status or "").upper() == "IZIN")
        alpa_count = sum(1 for r in att_rows if (r.status or "").upper() == "ALPA")

        from domains.employee.employee_model import EmployeeModel
        from domains.users.user_model import UserModel
        from domains.auth.role_model import RoleModel
        kepsek_emp = (
            db.query(EmployeeModel)
            .join(UserModel, EmployeeModel.user_id == UserModel.id)
            .join(UserModel.roles)
            .filter(RoleModel.name.ilike("%kepala%sekolah%"), EmployeeModel.deleted_at.is_(None))
            .first()
        )
        kepsek_name = (
            (getattr(kepsek_emp, "formatted_name", None) or f"{kepsek_emp.first_name} {kepsek_emp.last_name or ''}".strip())
            if kepsek_emp
            else "-"
        )
        kepsek_niy = getattr(kepsek_emp, "niy", None) or "-" if kepsek_emp else "-"

        sup_info = reg_info.get("supervisor") or {}
        return {
            "id_registration": reg.id,
            "nama_peserta": reg_info["student"]["name"] if reg_info.get("student") else "-",
            "nis": reg_info["student"]["nis"] if reg_info.get("student") else "-",
            "nisn": reg_info["student"].get("nisn") if reg_info.get("student") else "-",
            "kelas": reg_info["student"]["class_name"] if reg_info.get("student") else "-",
            "major_name": major_obj.name if major_obj else "-",
            "periode": reg_info.get("periode") or "-",
            "start_date": reg_info.get("start_date") or "",
            "end_date": reg_info.get("end_date") or "",
            "tempat_pkl": sup_info.get("nama_iduka") or "-",
            "nama_pembimbing_iduka": reg_info.get("pembimbing_iduka") or "-",
            "nama_guru_pembimbing": reg_info.get("guru_pembimbing_name") or "-",
            "kepala_sekolah": {
                "name": kepsek_name,
                "niy": kepsek_niy,
            },
            "project_title": grade_rec.project_title if grade_rec else "",
            "notes": grade_rec.notes if grade_rec else "",
            "items": computed["items"],
            "final_score": computed["final_score"],
            "attendance_summary": {
                "sakit": sakit_count,
                "izin": izin_count,
                "alpa": alpa_count,
            },
            "updated_by": grade_rec.updated_by if grade_rec else "",
        }

    def save_grades(
        self,
        db: Session,
        data: SaveInternshipGradesDTO,
        payload: Dict[str, Any],
    ) -> Dict[str, Any]:
        InternshipGradeModel.__table__.create(bind=db.get_bind(), checkfirst=True)
        role = self._get_payload_role(payload)
        if role in ("siswa", "student"):
            raise ValueError("Siswa tidak dapat mengubah nilai PKL. Hanya Pembimbing PKL / Pembimbing IDUKA yang dapat menginput nilai.")

        reg = (
            db.query(InternshipRegistrationModel)
            .filter(
                InternshipRegistrationModel.id == data.id_registration,
                InternshipRegistrationModel.deleted_at.is_(None),
            )
            .first()
        )
        if not reg:
            raise ValueError("Data registrasi PKL tidak ditemukan.")
        self._assert_registration_access(db, reg, payload)

        serialized_items = []
        for tp in data.items:
            tp_dict = tp.model_dump() if hasattr(tp, "model_dump") else tp.dict()
            for sub in tp_dict.get("sub_items") or []:
                sc = sub.get("score")
                if sc is not None and (sc < 0 or sc > 100):
                    raise ValueError(f"Nilai untuk '{sub.get('title')}' harus antara 0 sampai 100.")
            sc_tp = tp_dict.get("score")
            if sc_tp is not None and (sc_tp < 0 or sc_tp > 100):
                raise ValueError(f"Nilai untuk '{tp_dict.get('title')}' harus antara 0 sampai 100.")
            serialized_items.append(tp_dict)

        computed = self._compute_grade_items(serialized_items)
        editor = str(payload.get("full_name") or payload.get("username") or "Pembimbing")

        rec = (
            db.query(InternshipGradeModel)
            .filter(InternshipGradeModel.id_registration == data.id_registration)
            .first()
        )
        if rec:
            rec.project_title = (data.project_title or "").strip() or None
            rec.notes = (data.notes or "").strip() or None
            rec.items_json = json.dumps(computed["items"], ensure_ascii=False)
            rec.updated_by = editor
        else:
            db.add(
                InternshipGradeModel(
                    id_registration=data.id_registration,
                    project_title=(data.project_title or "").strip() or None,
                    notes=(data.notes or "").strip() or None,
                    items_json=json.dumps(computed["items"], ensure_ascii=False),
                    updated_by=editor,
                )
            )
        db.commit()
        return self.get_grades(db, data.id_registration, payload)

    def export_grades_docx(
        self,
        db: Session,
        id_registration: str,
        payload: Optional[Dict[str, Any]] = None,
    ) -> io.BytesIO:
        from docx import Document
        from docx.shared import Pt, Cm
        from docx.enum.text import WD_ALIGN_PARAGRAPH
        from docx.enum.table import WD_TABLE_ALIGNMENT

        data = self.get_grades(db, id_registration, payload)
        doc = Document()
        for section in doc.sections:
            section.top_margin = Cm(1.5)
            section.bottom_margin = Cm(1.5)
            section.left_margin = Cm(1.8)
            section.right_margin = Cm(1.8)

        title = doc.add_paragraph()
        title.alignment = WD_ALIGN_PARAGRAPH.CENTER
        r1 = title.add_run("DAFTAR NILAI MURID MATA PELAJARAN PKL\n")
        r1.bold = True
        r1.font.size = Pt(12)
        r2 = title.add_run("SMK XAVERIUS PALEMBANG\n")
        r2.bold = True
        r2.font.size = Pt(12)
        r3 = title.add_run(f"TAHUN {data.get('periode') or '2026/2027'}")
        r3.bold = True
        r3.font.size = Pt(11)

        info_table = doc.add_table(rows=5, cols=2)
        info_table.alignment = WD_TABLE_ALIGNMENT.CENTER
        info_rows = [
            ("Nama Peserta Didik", f": {data['nama_peserta']} (NIS: {data['nis']})"),
            ("Tempat PKL", f": {data['tempat_pkl']}"),
            ("Nama Pembimbing IDUKA", f": {data['nama_pembimbing_iduka']}"),
            ("Nama Guru Pembimbing", f": {data['nama_guru_pembimbing']}"),
            ("Pekerjaan/Proyek", f": {data.get('project_title') or '-'}"),
        ]
        for idx, (lbl, val) in enumerate(info_rows):
            c0, c1 = info_table.rows[idx].cells
            c0.width = Cm(5.5)
            c1.width = Cm(11.5)
            p0 = c0.paragraphs[0]
            p0.paragraph_format.space_after = Pt(2)
            r_lbl = p0.add_run(lbl)
            r_lbl.bold = True
            r_lbl.font.size = Pt(10)
            p1 = c1.paragraphs[0]
            p1.paragraph_format.space_after = Pt(2)
            r_val = p1.add_run(val)
            r_val.font.size = Pt(10)

        doc.add_paragraph().paragraph_format.space_after = Pt(4)

        table = doc.add_table(rows=1, cols=4)
        table.style = "Table Grid"
        table.alignment = WD_TABLE_ALIGNMENT.CENTER
        headers = ["No", "Tujuan Pembelajaran / Indikator", "Ketercapaian\nYa/Tidak", "Nilai"]
        widths = [Cm(1.2), Cm(10.5), Cm(2.8), Cm(2.5)]
        for i, h_text in enumerate(headers):
            cell = table.rows[0].cells[i]
            cell.width = widths[i]
            p = cell.paragraphs[0]
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER if i != 1 else WD_ALIGN_PARAGRAPH.LEFT
            run = p.add_run(h_text)
            run.bold = True
            run.font.size = Pt(9.5)

        for tp in data["items"]:
            row_tp = table.add_row().cells
            row_tp[0].paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.CENTER
            r_no = row_tp[0].paragraphs[0].add_run(str(tp["code"]))
            r_no.bold = True
            r_no.font.size = Pt(9.5)

            r_title = row_tp[1].paragraphs[0].add_run(tp["title"])
            r_title.bold = True
            r_title.font.size = Pt(9.5)

            subs = tp.get("sub_items") or []
            if not subs:
                row_tp[2].paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.CENTER
                row_tp[2].paragraphs[0].add_run(tp.get("ketercapaian") or "-").font.size = Pt(9.5)
                row_tp[3].paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.CENTER
                row_tp[3].paragraphs[0].add_run(str(tp["score"]) if tp.get("score") is not None else "-").font.size = Pt(9.5)
            else:
                for sub in subs:
                    r_sub = table.add_row().cells
                    r_sub[1].paragraphs[0].add_run(f"{sub['code']}. {sub['title']}").font.size = Pt(9)
                    r_sub[2].paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.CENTER
                    r_sub[2].paragraphs[0].add_run(sub.get("ketercapaian") or "-").font.size = Pt(9)
                    r_sub[3].paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.CENTER
                    r_sub[3].paragraphs[0].add_run(str(sub["score"]) if sub.get("score") is not None else "-").font.size = Pt(9)

            row_skor = table.add_row().cells
            r_sk_lbl = row_skor[1].paragraphs[0].add_run("SKOR")
            r_sk_lbl.bold = True
            r_sk_lbl.font.size = Pt(9)
            row_skor[3].paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.CENTER
            r_sk_val = row_skor[3].paragraphs[0].add_run(str(tp["score"]) if tp.get("score") is not None else "-")
            r_sk_val.bold = True
            r_sk_val.font.size = Pt(9.5)

        doc.add_paragraph().paragraph_format.space_after = Pt(6)
        att = data["attendance_summary"]
        att_table = doc.add_table(rows=4, cols=2)
        att_table.style = "Table Grid"
        att_table.rows[0].cells[0].merge(att_table.rows[0].cells[1])
        r_ah = att_table.rows[0].cells[0].paragraphs[0].add_run("Kehadiran")
        r_ah.bold = True
        r_ah.font.size = Pt(9.5)
        for i, (lbl, cnt) in enumerate(
            [("Sakit", att["sakit"]), ("Izin", att["izin"]), ("Tanpa Keterangan", att["alpa"])],
            start=1,
        ):
            att_table.rows[i].cells[0].paragraphs[0].add_run(lbl).font.size = Pt(9)
            att_table.rows[i].cells[1].paragraphs[0].add_run(f": {cnt} Hari").font.size = Pt(9)

        doc.add_paragraph().paragraph_format.space_after = Pt(8)
        sign_table = doc.add_table(rows=1, cols=2)
        sign_table.alignment = WD_TABLE_ALIGNMENT.CENTER
        p_left = sign_table.rows[0].cells[0].paragraphs[0]
        p_left.add_run(f"\nGuru Pembimbing,\n\n\n\n{data['nama_guru_pembimbing']}").font.size = Pt(9.5)
        p_right = sign_table.rows[0].cells[1].paragraphs[0]
        p_right.alignment = WD_ALIGN_PARAGRAPH.LEFT
        p_right.add_run(
            f"Palembang, .................... {datetime.now().year}\nPembimbing IDUKA,\n\n\n\n{data['nama_pembimbing_iduka']}"
        ).font.size = Pt(9.5)

        buf = io.BytesIO()
        doc.save(buf)
        buf.seek(0)
        return buf

    def export_rapor_pkl_docx(
        self,
        db: Session,
        id_registration: str,
        payload: Optional[Dict[str, Any]] = None,
    ) -> io.BytesIO:
        from docx import Document
        from docx.shared import Pt, Cm
        from docx.enum.text import WD_ALIGN_PARAGRAPH
        from docx.enum.table import WD_TABLE_ALIGNMENT

        data = self.get_grades(db, id_registration, payload)
        doc = Document()
        for section in doc.sections:
            section.top_margin = Cm(1.5)
            section.bottom_margin = Cm(1.5)
            section.left_margin = Cm(1.8)
            section.right_margin = Cm(1.8)

        title = doc.add_paragraph()
        title.alignment = WD_ALIGN_PARAGRAPH.CENTER
        r1 = title.add_run("SMK XAVERIUS PALEMBANG\n")
        r1.bold = True
        r1.font.size = Pt(12)
        r2 = title.add_run(f"TAHUN PELAJARAN {data.get('periode') or '2026/2027'}")
        r2.bold = True
        r2.font.size = Pt(11)

        info_table = doc.add_table(rows=8, cols=2)
        info_table.alignment = WD_TABLE_ALIGNMENT.CENTER
        info_rows = [
            ("Nama Peserta Didik", f": {data['nama_peserta']}"),
            ("NIS / NISN", f": {data.get('nisn') or data['nis']}"),
            ("Kelas", f": {data.get('kelas') or '-'}"),
            ("Program / Konsentrasi Keahlian", f": {data.get('major_name') or '-'}"),
            ("Tempat PKL", f": {data['tempat_pkl']}"),
            ("Tanggal PKL", f": Mulai : {data.get('start_date') or '-'}   Selesai : {data.get('end_date') or '-'}"),
            ("Nama Pembimbing IDUKA", f": {data['nama_pembimbing_iduka']}"),
            ("Nama Guru Pembimbing", f": {data['nama_guru_pembimbing']}"),
        ]
        for idx, (lbl, val) in enumerate(info_rows):
            c0, c1 = info_table.rows[idx].cells
            c0.width = Cm(5.8)
            c1.width = Cm(11.2)
            p0 = c0.paragraphs[0]
            p0.paragraph_format.space_after = Pt(1.5)
            p0.add_run(lbl).font.size = Pt(9.5)
            p1 = c1.paragraphs[0]
            p1.paragraph_format.space_after = Pt(1.5)
            p1.add_run(val).font.size = Pt(9.5)

        doc.add_paragraph().paragraph_format.space_after = Pt(4)

        table = doc.add_table(rows=1, cols=3)
        table.style = "Table Grid"
        table.alignment = WD_TABLE_ALIGNMENT.CENTER
        headers = ["TUJUAN PEMBELAJARAN", "SKOR", "DESKRIPSI"]
        widths = [Cm(5.8), Cm(1.8), Cm(9.4)]
        for i, h_text in enumerate(headers):
            cell = table.rows[0].cells[i]
            cell.width = widths[i]
            p = cell.paragraphs[0]
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            r = p.add_run(h_text)
            r.bold = True
            r.font.size = Pt(9.5)

        for tp in data["items"]:
            row = table.add_row().cells
            row[0].width = widths[0]
            row[1].width = widths[1]
            row[2].width = widths[2]
            row[0].paragraphs[0].add_run(tp["title"]).font.size = Pt(9)
            p_sc = row[1].paragraphs[0]
            p_sc.alignment = WD_ALIGN_PARAGRAPH.CENTER
            r_sc = p_sc.add_run(str(tp["score"]) if tp.get("score") is not None else "-")
            r_sc.bold = True
            r_sc.font.size = Pt(9.5)
            row[2].paragraphs[0].add_run(tp.get("description") or "-").font.size = Pt(9)

        doc.add_paragraph().paragraph_format.space_after = Pt(4)
        cat_table = doc.add_table(rows=1, cols=1)
        cat_table.style = "Table Grid"
        cat_cell = cat_table.rows[0].cells[0]
        p_cat = cat_cell.paragraphs[0]
        r_cl = p_cat.add_run("Catatan:\n")
        r_cl.bold = True
        r_cl.font.size = Pt(9.5)
        default_note = f"Siswa telah mengikuti kegiatan PKL bidang {data.get('major_name') or 'keahlian'} sesuai bidang usaha tempat praktik kerja lapangan."
        p_cat.add_run(data.get("notes") or default_note).font.size = Pt(9)

        doc.add_paragraph().paragraph_format.space_after = Pt(4)
        att = data["attendance_summary"]
        att_table = doc.add_table(rows=4, cols=2)
        att_table.style = "Table Grid"
        att_table.rows[0].cells[0].merge(att_table.rows[0].cells[1])
        r_ah = att_table.rows[0].cells[0].paragraphs[0].add_run("Kehadiran")
        r_ah.bold = True
        r_ah.font.size = Pt(9.5)
        for i, (lbl, cnt) in enumerate(
            [("Sakit", att["sakit"]), ("Izin", att["izin"]), ("Tanpa Keterangan", att["alpa"])],
            start=1,
        ):
            att_table.rows[i].cells[0].paragraphs[0].add_run(lbl).font.size = Pt(9)
            att_table.rows[i].cells[1].paragraphs[0].add_run(f": {cnt or '-'} Hari").font.size = Pt(9)

        doc.add_paragraph().paragraph_format.space_after = Pt(8)
        kepsek = data.get("kepala_sekolah") or {}
        sign_table = doc.add_table(rows=1, cols=2)
        sign_table.alignment = WD_TABLE_ALIGNMENT.CENTER
        p_left = sign_table.rows[0].cells[0].paragraphs[0]
        p_left.add_run(
            f"\nKepala Sekolah,\n\n\n\n{kepsek.get('name') or '-'}\nNIY. {kepsek.get('niy') or '-'}"
        ).font.size = Pt(9.5)
        p_right = sign_table.rows[0].cells[1].paragraphs[0]
        p_right.add_run(
            f"Palembang, .................... {datetime.now().year}\nPembimbing Dunia Kerja,\n\n\n\n{data['nama_pembimbing_iduka']}"
        ).font.size = Pt(9.5)

        buf = io.BytesIO()
        doc.save(buf)
        buf.seek(0)
        return buf
