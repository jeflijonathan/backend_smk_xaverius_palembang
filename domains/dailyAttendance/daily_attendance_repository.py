from typing import List, Optional
from datetime import date as date_type, datetime
from sqlalchemy.orm import Session
from sqlalchemy import asc
from domains.dailyAttendance.daily_attendance_model import DailyStudentAttendanceModel
from domains.dailyAttendance.dto.daily_attendance_dto import BatchDailyAttendanceCreateDto
from domains.student.student_model import StudentModel
from domains.classes.class_model import class_student_association


class DailyAttendanceRepository:
    def get_students_by_class_id(self, db: Session, id_class: str) -> List[StudentModel]:
        return (
            db.query(StudentModel)
            .join(
                class_student_association,
                StudentModel.id == class_student_association.c.id_student,
            )
            .filter(
                class_student_association.c.id_class == id_class,
                StudentModel.deleted_at.is_(None),
            )
            .order_by(asc(StudentModel.first_name), asc(StudentModel.last_name))
            .all()
        )

    def get_daily_attendances(
        self,
        db: Session,
        id_school_information: str,
        id_class: str,
        date_obj: date_type,
    ) -> List[DailyStudentAttendanceModel]:
        return (
            db.query(DailyStudentAttendanceModel)
            .filter(
                DailyStudentAttendanceModel.id_school_information == id_school_information,
                DailyStudentAttendanceModel.id_class == id_class,
                DailyStudentAttendanceModel.date == date_obj,
                DailyStudentAttendanceModel.deleted_at.is_(None),
            )
            .all()
        )

    def get_daily_attendances_in_range(
        self,
        db: Session,
        id_school_information: str,
        id_class: str,
        start_date: date_type,
        end_date: date_type,
    ) -> List[DailyStudentAttendanceModel]:
        return (
            db.query(DailyStudentAttendanceModel)
            .filter(
                DailyStudentAttendanceModel.id_school_information == id_school_information,
                DailyStudentAttendanceModel.id_class == id_class,
                DailyStudentAttendanceModel.date >= start_date,
                DailyStudentAttendanceModel.date <= end_date,
                DailyStudentAttendanceModel.deleted_at.is_(None),
            )
            .all()
        )

    def get_all_class_daily_attendances(
        self,
        db: Session,
        id_school_information: str,
        id_class: str,
    ) -> List[DailyStudentAttendanceModel]:
        return (
            db.query(DailyStudentAttendanceModel)
            .filter(
                DailyStudentAttendanceModel.id_school_information == id_school_information,
                DailyStudentAttendanceModel.id_class == id_class,
                DailyStudentAttendanceModel.deleted_at.is_(None),
            )
            .all()
        )

    def save_batch_daily_attendance(
        self,
        db: Session,
        payload: BatchDailyAttendanceCreateDto,
        actor_user_id: Optional[str],
        actor_name: str,
    ) -> List[DailyStudentAttendanceModel]:
        date_obj = datetime.strptime(payload.date, "%Y-%m-%d").date()
        existing_rows = self.get_daily_attendances(
            db, payload.id_school_information, payload.id_class, date_obj
        )
        existing_map = {r.id_student: r for r in existing_rows}

        saved_list: List[DailyStudentAttendanceModel] = []
        valid_statuses = {"HADIR", "SAKIT", "IZIN", "ALPA"}

        for item in payload.attendances:
            st = (item.status or "HADIR").strip().upper()
            if st not in valid_statuses:
                st = "HADIR"

            existing = existing_map.get(item.id_student)
            if existing:
                existing.status = st
                existing.notes = item.notes
                existing.day = payload.day
                if payload.semester:
                    existing.semester = payload.semester
                existing.updated_by = actor_user_id
                existing.updated_by_name = actor_name
                saved_list.append(existing)
            else:
                new_rec = DailyStudentAttendanceModel(
                    id_school_information=payload.id_school_information,
                    id_class=payload.id_class,
                    id_student=item.id_student,
                    date=date_obj,
                    day=payload.day,
                    semester=payload.semester,
                    status=st,
                    notes=item.notes,
                    recorded_by=actor_user_id,
                    recorded_by_name=actor_name,
                    updated_by=actor_user_id,
                    updated_by_name=actor_name,
                )
                db.add(new_rec)
                saved_list.append(new_rec)

        db.commit()
        for r in saved_list:
            db.refresh(r)
        return saved_list
