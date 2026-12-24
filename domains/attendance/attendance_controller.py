from typing import Optional
from fastapi import Depends, status, Query, Response
from sqlalchemy.orm import Session
from config.database.db import get_db
from common.base.baseController import BaseController
from domains.attendance.attendance_service import AttendanceService
from domains.attendance.dto.attendance_dto import (
    BatchStudentAttendanceCreateDto,
    AttendanceSettingUpdateDto,
    ScanAttendanceDto,
    AttendanceSessionActionDto,
    AttendanceSessionAgendaDto,
)
from domains.auth.auth_middleware import require_roles, get_current_user_payload

_attendance_service = AttendanceService()

STAFF_ROLES = [
    "guru",
    "wali_kelas",
    "walikelas",
    "guru_piket",
    "kurikulum",
    "kepala_sekolah",
    "kesiswaan",
    "admin",
    "superadmin",
    "tu",
]

ALL_ATTENDANCE_ROLES = STAFF_ROLES + ["siswa", "student"]


class StudentAttendanceController(
    BaseController, prefix="/attendance", tags=["Student Attendance"]
):
    @classmethod
    def register_routes(cls):
        @cls.router.get(
            "/check-approval",
            status_code=status.HTTP_200_OK,
            dependencies=[Depends(require_roles(ALL_ATTENDANCE_ROLES))],
        )
        def check_approval(
            id_school_information: str = Query(..., description="ID Informasi Sekolah / Periode"),
            db: Session = Depends(get_db),
        ):
            try:
                res = _attendance_service.check_schedule_approval(db, id_school_information)
                return cls.handle_success(
                    data=res,
                    message="Schedule approval status retrieved successfully",
                )
            except Exception as error:
                cls.handle_error(detail=str(error))

        @cls.router.get(
            "/meetings",
            status_code=status.HTTP_200_OK,
            dependencies=[Depends(require_roles(STAFF_ROLES))],
        )
        def get_academic_year_meetings(
            id_school_information: str = Query(...),
            id_class: Optional[str] = Query(None),
            payload: dict = Depends(get_current_user_payload),
            db: Session = Depends(get_db),
        ):
            try:
                res = _attendance_service.get_academic_year_meetings(
                    db,
                    id_school_information=id_school_information,
                    id_class=id_class,
                    user_payload=payload,
                )
                return cls.handle_success(
                    data=res,
                    message="Academic year meetings retrieved successfully",
                )
            except Exception as error:
                cls.handle_error(detail=str(error))

        @cls.router.get(
            "/session-options",
            status_code=status.HTTP_200_OK,
            dependencies=[Depends(require_roles(STAFF_ROLES))],
        )
        def get_session_options(
            id_school_information: str = Query(...),
            date: str = Query(..., description="Format YYYY-MM-DD"),
            id_class: Optional[str] = Query(None),
            payload: dict = Depends(get_current_user_payload),
            db: Session = Depends(get_db),
        ):
            try:
                res = _attendance_service.get_teacher_session_options(
                    db,
                    id_school_information=id_school_information,
                    date_str=date,
                    id_class=id_class,
                    user_payload=payload,
                )
                return cls.handle_success(
                    data=res,
                    message="Attendance session options retrieved successfully",
                )
            except Exception as error:
                cls.handle_error(detail=str(error))

        @cls.router.get(
            "/teaching-slots",
            status_code=status.HTTP_200_OK,
            dependencies=[Depends(require_roles(STAFF_ROLES))],
        )
        def get_teaching_slots(
            id_school_information: str = Query(...),
            day: Optional[str] = Query(None),
            class_name: Optional[str] = Query(None),
            id_class: Optional[str] = Query(None),
            payload: dict = Depends(get_current_user_payload),
            db: Session = Depends(get_db),
        ):
            try:
                slots = _attendance_service.get_teaching_slots(
                    db,
                    id_school_information=id_school_information,
                    day=day,
                    class_name=class_name,
                    id_class=id_class,
                    user_payload=payload,
                )
                return cls.handle_success(
                    data=slots,
                    message="Teaching slots retrieved successfully",
                )
            except Exception as error:
                cls.handle_error(detail=str(error))

        @cls.router.get(
            "/sheet",
            status_code=status.HTTP_200_OK,
            dependencies=[Depends(require_roles(STAFF_ROLES))],
        )
        def get_attendance_sheet(
            id_school_information: str = Query(...),
            id_class: str = Query(...),
            date: str = Query(..., description="Format YYYY-MM-DD"),
            jp: Optional[str] = Query(None),
            subject_name: Optional[str] = Query(None),
            user_payload: dict = Depends(get_current_user_payload),
            db: Session = Depends(get_db),
        ):
            try:
                sheet = _attendance_service.get_class_attendance_sheet(
                    db,
                    id_school_information=id_school_information,
                    id_class=id_class,
                    date_str=date,
                    jp=jp,
                    subject_name=subject_name,
                    user_payload=user_payload,
                )
                return cls.handle_success(
                    data=sheet,
                    message="Attendance sheet retrieved successfully",
                )
            except Exception as error:
                cls.handle_error(detail=str(error))

        @cls.router.post(
            "/batch",
            status_code=status.HTTP_200_OK,
            dependencies=[Depends(require_roles(STAFF_ROLES))],
        )
        def save_batch_attendance(
            payload: BatchStudentAttendanceCreateDto,
            user_payload: dict = Depends(get_current_user_payload),
            db: Session = Depends(get_db),
        ):
            try:
                result = _attendance_service.save_batch_attendance(
                    db, payload, user_payload=user_payload
                )
                return cls.handle_success(
                    data=result,
                    message="Catatan presensi berhasil disimpan.",
                )
            except ValueError as ve:
                cls.handle_error(detail=str(ve), status_code=status.HTTP_400_BAD_REQUEST)
            except Exception as error:
                cls.handle_error(detail=str(error))

        @cls.router.get(
            "/recap",
            status_code=status.HTTP_200_OK,
            dependencies=[Depends(require_roles(STAFF_ROLES))],
        )
        def get_recap(
            id_school_information: str = Query(...),
            id_class: Optional[str] = Query(None),
            date_start: Optional[str] = Query(None),
            date_end: Optional[str] = Query(None),
            db: Session = Depends(get_db),
        ):
            try:
                recap = _attendance_service.get_recap(
                    db, id_school_information, id_class, date_start, date_end
                )
                return cls.handle_success(
                    data=recap,
                    message="Attendance recap retrieved successfully",
                )
            except Exception as error:
                cls.handle_error(detail=str(error))

        @cls.router.get(
            "/class-subject-matrix",
            status_code=status.HTTP_200_OK,
            dependencies=[Depends(require_roles(STAFF_ROLES))],
        )
        def get_class_subject_matrix(
            id_school_information: str = Query(...),
            id_class: str = Query(...),
            subject_name: str = Query(...),
            semester: Optional[str] = Query(None),
            user_payload: dict = Depends(get_current_user_payload),
            db: Session = Depends(get_db),
        ):
            try:
                res = _attendance_service.get_class_subject_meeting_matrix(
                    db,
                    id_school_information=id_school_information,
                    id_class=id_class,
                    subject_name=subject_name,
                    semester=semester,
                    user_payload=user_payload,
                )
                return cls.handle_success(
                    data=res,
                    message="Class subject attendance matrix retrieved successfully",
                )
            except Exception as error:
                cls.handle_error(detail=str(error))

        @cls.router.get(
            "/student-matrix",
            status_code=status.HTTP_200_OK,
            dependencies=[Depends(require_roles(ALL_ATTENDANCE_ROLES))],
        )
        def get_student_matrix(
            id_school_information: str = Query(...),
            user_payload: dict = Depends(get_current_user_payload),
            db: Session = Depends(get_db),
        ):
            try:
                res = _attendance_service.get_student_attendance_matrix(
                    db,
                    id_school_information=id_school_information,
                    user_payload=user_payload,
                )
                return cls.handle_success(
                    data=res,
                    message="Student attendance matrix retrieved successfully",
                )
            except ValueError as ve:
                cls.handle_error(detail=str(ve), status_code=status.HTTP_400_BAD_REQUEST)
            except Exception as error:
                cls.handle_error(detail=str(error))

        @cls.router.get(
            "/settings",
            status_code=status.HTTP_200_OK,
            dependencies=[Depends(require_roles(STAFF_ROLES))],
        )
        def get_settings(
            user_payload: dict = Depends(get_current_user_payload),
            db: Session = Depends(get_db),
        ):
            try:
                res = _attendance_service.get_user_settings(db, user_payload)
                return cls.handle_success(
                    data=res,
                    message="Attendance settings retrieved successfully",
                )
            except Exception as error:
                cls.handle_error(detail=str(error))

        @cls.router.put(
            "/settings",
            status_code=status.HTTP_200_OK,
            dependencies=[Depends(require_roles(STAFF_ROLES))],
        )
        def update_settings(
            payload: AttendanceSettingUpdateDto,
            user_payload: dict = Depends(get_current_user_payload),
            db: Session = Depends(get_db),
        ):
            try:
                res = _attendance_service.update_user_settings(db, user_payload, payload)
                return cls.handle_success(
                    data=res,
                    message="Pengaturan presensi berhasil disimpan.",
                )
            except ValueError as ve:
                cls.handle_error(detail=str(ve), status_code=status.HTTP_400_BAD_REQUEST)
            except Exception as error:
                cls.handle_error(detail=str(error))

        @cls.router.post(
            "/scan",
            status_code=status.HTTP_200_OK,
            dependencies=[Depends(require_roles(ALL_ATTENDANCE_ROLES))],
        )
        def scan_student_attendance(
            payload: ScanAttendanceDto,
            user_payload: dict = Depends(get_current_user_payload),
            db: Session = Depends(get_db),
        ):
            try:
                res = _attendance_service.scan_student_attendance(
                    db, payload, user_payload=user_payload
                )
                return cls.handle_success(
                    data=res,
                    message=f"Presensi {res.get('name')} berhasil dicatat.",
                )
            except ValueError as ve:
                cls.handle_error(detail=str(ve), status_code=status.HTTP_400_BAD_REQUEST)
            except Exception as error:
                cls.handle_error(detail=str(error))

        @cls.router.get(
            "/session-status",
            status_code=status.HTTP_200_OK,
            dependencies=[Depends(require_roles(STAFF_ROLES))],
        )
        def get_session_status(
            id_school_information: str = Query(...),
            id_class: str = Query(...),
            date: str = Query(...),
            jp: Optional[str] = Query(None),
            subject_name: Optional[str] = Query(None),
            db: Session = Depends(get_db),
        ):
            try:
                res = _attendance_service.get_attendance_session_status(
                    db,
                    id_school_information=id_school_information,
                    id_class=id_class,
                    date_str=date,
                    jp=jp,
                    subject_name=subject_name,
                )
                return cls.handle_success(
                    data=res,
                    message="Status sesi presensi berhasil diambil.",
                )
            except Exception as error:
                cls.handle_error(detail=str(error))

        @cls.router.post(
            "/session-status",
            status_code=status.HTTP_200_OK,
            dependencies=[Depends(require_roles(STAFF_ROLES))],
        )
        def update_session_status(
            payload: AttendanceSessionActionDto,
            user_payload: dict = Depends(get_current_user_payload),
            db: Session = Depends(get_db),
        ):
            try:
                res = _attendance_service.update_attendance_session_status(
                    db, payload=payload, user_payload=user_payload
                )
                return cls.handle_success(
                    data=res,
                    message="Status pembukaan presensi berhasil diperbarui.",
                )
            except ValueError as ve:
                cls.handle_error(detail=str(ve), status_code=status.HTTP_400_BAD_REQUEST)
            except Exception as error:
                cls.handle_error(detail=str(error))

        @cls.router.put(
            "/session-agenda",
            status_code=status.HTTP_200_OK,
            dependencies=[Depends(require_roles(STAFF_ROLES))],
        )
        def update_session_agenda(
            payload: AttendanceSessionAgendaDto,
            db: Session = Depends(get_db),
        ):
            try:
                res = _attendance_service.update_attendance_session_agenda(db, payload=payload)
                return cls.handle_success(
                    data=res,
                    message="Keterangan agenda mengajar berhasil disimpan.",
                )
            except Exception as error:
                cls.handle_error(detail=str(error))

        @cls.router.get(
            "/export-agenda-docx",
            status_code=status.HTTP_200_OK,
            dependencies=[Depends(require_roles(STAFF_ROLES))],
        )
        def export_teaching_agenda_docx(
            id_school_information: str = Query(...),
            id_class: str = Query(...),
            subject_name: str = Query(...),
            user_payload: dict = Depends(get_current_user_payload),
            db: Session = Depends(get_db),
        ):
            try:
                doc_bytes, filename = _attendance_service.export_teaching_agenda_docx(
                    db,
                    id_school_information=id_school_information,
                    id_class=id_class,
                    subject_name=subject_name,
                    user_payload=user_payload,
                )
                return Response(
                    content=doc_bytes,
                    media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                    headers={"Content-Disposition": f'attachment; filename="{filename}"'},
                )
            except Exception as error:
                cls.handle_error(detail=str(error))


StudentAttendanceController.register_routes()
