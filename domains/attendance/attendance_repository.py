from typing import List, Optional, Dict, Any
from sqlalchemy.orm import Session
from sqlalchemy import func
from datetime import datetime
from domains.attendance.attendance_model import StudentAttendanceModel
from domains.attendance.dto.attendance_dto import BatchStudentAttendanceCreateDto
from domains.student.student_model import StudentModel
from domains.classes.class_model import ClassModel, class_student_association


class AttendanceRepository:
    def get_students_by_class_id(self, db: Session, id_class: str) -> List[StudentModel]:
        """Ambil seluruh data siswa yang terdaftar pada suatu kelas."""
        query = (
            db.query(StudentModel)
            .join(
                class_student_association,
                StudentModel.id == class_student_association.c.id_student,
            )
            .filter(
                class_student_association.c.id_class == id_class,
                StudentModel.deleted_at.is_(None),
            )
            .order_by(StudentModel.first_name.asc(), StudentModel.last_name.asc())
        )
        return query.all()

    def get_session_attendances(
        self,
        db: Session,
        id_school_information: str,
        id_class: str,
        date_obj: Any,
        jp: Optional[str] = None,
        subject_name: Optional[str] = None,
    ) -> List[StudentAttendanceModel]:
        """Ambil data presensi yang telah tercatat untuk sesi KBM tertentu."""
        query = db.query(StudentAttendanceModel).filter(
            StudentAttendanceModel.id_school_information == id_school_information,
            StudentAttendanceModel.id_class == id_class,
            StudentAttendanceModel.date == date_obj,
            StudentAttendanceModel.deleted_at.is_(None),
        )
        if jp is not None and jp != "":
            query = query.filter(StudentAttendanceModel.jp == str(jp))
        if subject_name:
            query = query.filter(StudentAttendanceModel.subject_name == subject_name)
        return query.all()

    def save_batch_attendance(
        self, db: Session, payload: BatchStudentAttendanceCreateDto
    ) -> List[StudentAttendanceModel]:
        """Simpan atau perbarui catatan presensi siswa dalam satu sesi."""
        date_obj = datetime.strptime(payload.date, "%Y-%m-%d").date()
        saved_records = []

        for item in payload.attendances:
            # Cari apakah sudah ada data presensi sebelumnya
            query = db.query(StudentAttendanceModel).filter(
                StudentAttendanceModel.id_school_information == payload.id_school_information,
                StudentAttendanceModel.id_class == payload.id_class,
                StudentAttendanceModel.id_student == item.id_student,
                StudentAttendanceModel.date == date_obj,
                StudentAttendanceModel.deleted_at.is_(None),
            )
            if payload.jp is not None and payload.jp != "":
                query = query.filter(StudentAttendanceModel.jp == str(payload.jp))
            if payload.subject_name:
                query = query.filter(StudentAttendanceModel.subject_name == payload.subject_name)

            existing = query.first()

            status_val = (item.status or "HADIR").upper()
            if status_val not in ["HADIR", "IZIN", "SAKIT", "ALPA"]:
                status_val = "HADIR"

            if existing:
                existing.status = status_val
                existing.notes = item.notes
                existing.id_teacher = payload.id_teacher
                existing.teacher_name = payload.teacher_name
                existing.time_range = payload.time_range
                existing.day = payload.day
                db.add(existing)
                saved_records.append(existing)
            else:
                new_att = StudentAttendanceModel(
                    id_school_information=payload.id_school_information,
                    id_class=payload.id_class,
                    id_student=item.id_student,
                    id_teacher=payload.id_teacher,
                    teacher_name=payload.teacher_name,
                    subject_name=payload.subject_name,
                    date=date_obj,
                    day=payload.day,
                    jp=str(payload.jp) if payload.jp is not None else None,
                    time_range=payload.time_range,
                    status=status_val,
                    notes=item.notes,
                )
                db.add(new_att)
                saved_records.append(new_att)

        db.commit()
        for r in saved_records:
            db.refresh(r)
        return saved_records

    def get_recap(
        self,
        db: Session,
        id_school_information: str,
        id_class: Optional[str] = None,
        date_start: Optional[Any] = None,
        date_end: Optional[Any] = None,
    ) -> Dict[str, int]:
        """Ambil ringkasan total hadir, izin, sakit, alpa."""
        query = db.query(
            StudentAttendanceModel.status,
            func.count(StudentAttendanceModel.id_student_attendance),
        ).filter(
            StudentAttendanceModel.id_school_information == id_school_information,
            StudentAttendanceModel.deleted_at.is_(None),
        )

        if id_class:
            query = query.filter(StudentAttendanceModel.id_class == id_class)
        if date_start:
            query = query.filter(StudentAttendanceModel.date >= date_start)
        if date_end:
            query = query.filter(StudentAttendanceModel.date <= date_end)

        query = query.group_by(StudentAttendanceModel.status)
        results = query.all()

        recap = {"HADIR": 0, "IZIN": 0, "SAKIT": 0, "ALPA": 0, "TOTAL": 0}
        for status_code, count in results:
            if status_code in recap:
                recap[status_code] = count
            recap["TOTAL"] += count
        return recap
