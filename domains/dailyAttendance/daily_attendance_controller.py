from typing import Optional
from fastapi import Depends, status, Query
from sqlalchemy.orm import Session
from config.database.db import get_db
from common.base.baseController import BaseController
from domains.dailyAttendance.daily_attendance_service import DailyAttendanceService
from domains.dailyAttendance.dto.daily_attendance_dto import BatchDailyAttendanceCreateDto
from domains.auth.auth_middleware import require_roles, get_current_user_payload

_daily_service = DailyAttendanceService()

DAILY_ATTENDANCE_ROLES = [
    "pengurus_kelas",
    "guru_piket",
    "wali_kelas",
    "walikelas",
    "kurikulum",
    "kesiswaan",
    "kepala_sekolah",
    "admin",
    "superadmin",
    "tu",
]


class DailyAttendanceController(
    BaseController, prefix="/daily-attendance", tags=["Daily Attendance (Buku Induk)"]
):
    @classmethod
    def register_routes(cls):
        @cls.router.get(
            "/meetings",
            status_code=status.HTTP_200_OK,
            dependencies=[Depends(require_roles(DAILY_ATTENDANCE_ROLES))],
        )
        def get_daily_meetings(
            id_school_information: str = Query(...),
            id_class: Optional[str] = Query(None),
            user_payload: dict = Depends(get_current_user_payload),
            db: Session = Depends(get_db),
        ):
            try:
                data = _daily_service.get_daily_meetings_and_classes(
                    db,
                    id_school_information=id_school_information,
                    id_class=id_class,
                    user_payload=user_payload,
                )
                return cls.handle_success(
                    data=data,
                    message="Daftar pertemuan buku induk harian berhasil diambil.",
                )
            except Exception as error:
                cls.handle_error(detail=str(error))

        @cls.router.get(
            "/sheet",
            status_code=status.HTTP_200_OK,
            dependencies=[Depends(require_roles(DAILY_ATTENDANCE_ROLES))],
        )
        def get_daily_sheet(
            id_school_information: str = Query(...),
            id_class: str = Query(...),
            date: str = Query(..., description="Format YYYY-MM-DD"),
            user_payload: dict = Depends(get_current_user_payload),
            db: Session = Depends(get_db),
        ):
            try:
                data = _daily_service.get_daily_sheet(
                    db,
                    id_school_information=id_school_information,
                    id_class=id_class,
                    date_str=date,
                    user_payload=user_payload,
                )
                return cls.handle_success(
                    data=data,
                    message="Lembar buku induk harian berhasil diambil.",
                )
            except ValueError as ve:
                cls.handle_error(detail=str(ve), status_code=status.HTTP_400_BAD_REQUEST)
            except Exception as error:
                cls.handle_error(detail=str(error))

        @cls.router.post(
            "/batch",
            status_code=status.HTTP_200_OK,
            dependencies=[Depends(require_roles(DAILY_ATTENDANCE_ROLES))],
        )
        def save_batch_daily_attendance(
            payload: BatchDailyAttendanceCreateDto,
            user_payload: dict = Depends(get_current_user_payload),
            db: Session = Depends(get_db),
        ):
            try:
                result = _daily_service.save_batch_daily_attendance(
                    db, payload=payload, user_payload=user_payload
                )
                return cls.handle_success(
                    data=result,
                    message="Buku induk kehadiran harian berhasil disimpan.",
                )
            except ValueError as ve:
                cls.handle_error(detail=str(ve), status_code=status.HTTP_400_BAD_REQUEST)
            except Exception as error:
                cls.handle_error(detail=str(error))

        @cls.router.get(
            "/monthly-ledger",
            status_code=status.HTTP_200_OK,
            dependencies=[Depends(require_roles(DAILY_ATTENDANCE_ROLES))],
        )
        def get_monthly_ledger(
            id_school_information: str = Query(...),
            id_class: str = Query(...),
            year: int = Query(...),
            month: int = Query(..., ge=1, le=12),
            user_payload: dict = Depends(get_current_user_payload),
            db: Session = Depends(get_db),
        ):
            try:
                data = _daily_service.get_monthly_ledger(
                    db,
                    id_school_information=id_school_information,
                    id_class=id_class,
                    year=year,
                    month=month,
                    user_payload=user_payload,
                )
                return cls.handle_success(
                    data=data,
                    message="Buku induk kehadiran bulanan berhasil diambil.",
                )
            except ValueError as ve:
                cls.handle_error(detail=str(ve), status_code=status.HTTP_400_BAD_REQUEST)
            except Exception as error:
                cls.handle_error(detail=str(error))


DailyAttendanceController.register_routes()
