from typing import Optional
from fastapi import Depends, status, Query, Response
from sqlalchemy.orm import Session
from config.database.db import get_db
from common.base.baseController import BaseController
from domains.dailyAttendance.daily_attendance_service import DailyAttendanceService
from domains.dailyAttendance.dto.daily_attendance_dto import (
    BatchDailyAttendanceCreateDto,
    CounselingFollowUpCreateDto,
    CounselingFollowUpUpdateDto,
    LetterTypeCreateDto,
    LetterTypeToggleDto,
    LetterTypeUpdateDto,
    LeaveLetterCreateDto,
    LeaveLetterVerifyDto,
    LeaveLetterUpdateDto,
)
from domains.auth.auth_middleware import require_roles, get_current_user_payload

_daily_service = DailyAttendanceService()

DAILY_ATTENDANCE_VIEW_ROLES = [
    "siswa",
    "student",
    "orang_tua",
    "parent",
    "pengurus_kelas",
    "guru_piket",
    "wali_kelas",
    "walikelas",
    "guru",
    "teacher",
    "kurikulum",
    "kesiswaan",
    "kepala_sekolah",
    "admin",
    "superadmin",
    "tu",
]

BUKU_INDUK_VIEW_ROLES = [
    "siswa",
    "student",
    "orang_tua",
    "parent",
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

DAILY_ATTENDANCE_EDIT_ROLES = [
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

LEAVE_LETTER_SUBMIT_ROLES = [
    "siswa",
    "student",
    "orang_tua",
    "parent",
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

LEAVE_LETTER_VERIFY_ROLES = [
    "guru_piket",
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
            "/public-check",
            status_code=status.HTTP_200_OK,
        )
        def public_check_attendance(
            query: str = Query(..., min_length=1, description="NIK atau NISN siswa"),
            db: Session = Depends(get_db),
        ):
            try:
                data = _daily_service.public_check_attendance(db, query=query)
                return cls.handle_success(
                    data=data,
                    message="Rekap kehadiran siswa berhasil ditemukan.",
                )
            except ValueError as ve:
                cls.handle_error(detail=str(ve), status_code=status.HTTP_404_NOT_FOUND)
            except Exception as error:
                cls.handle_error(detail=str(error))

        @cls.router.get(
            "/meetings",
            status_code=status.HTTP_200_OK,
            dependencies=[Depends(require_roles(BUKU_INDUK_VIEW_ROLES))],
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
            dependencies=[Depends(require_roles(BUKU_INDUK_VIEW_ROLES))],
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
            dependencies=[Depends(require_roles(DAILY_ATTENDANCE_EDIT_ROLES))],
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
            dependencies=[Depends(require_roles(BUKU_INDUK_VIEW_ROLES))],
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

        @cls.router.get(
            "/overall-recap",
            status_code=status.HTTP_200_OK,
            dependencies=[Depends(require_roles(BUKU_INDUK_VIEW_ROLES))],
        )
        def get_overall_recap(
            id_school_information: str = Query(...),
            id_class: str = Query(...),
            semester: str = Query("ALL"),
            user_payload: dict = Depends(get_current_user_payload),
            db: Session = Depends(get_db),
        ):
            try:
                data = _daily_service.get_overall_recap(
                    db,
                    id_school_information=id_school_information,
                    id_class=id_class,
                    semester=semester,
                    user_payload=user_payload,
                )
                return cls.handle_success(
                    data=data,
                    message="Rekap keseluruhan absensi bulanan berhasil diambil.",
                )
            except ValueError as ve:
                cls.handle_error(detail=str(ve), status_code=status.HTTP_400_BAD_REQUEST)
            except Exception as error:
                cls.handle_error(detail=str(error))

        @cls.router.get(
            "/kesiswaan-dashboard",
            status_code=status.HTTP_200_OK,
            dependencies=[Depends(require_roles([
                "kesiswaan",
                "wali_kelas",
                "walikelas",
                "kepala_sekolah",
                "kurikulum",
                "guru_piket",
                "pembimbing_konseling",
                "tu",
                "admin",
                "superadmin",
            ]))],
        )
        def get_kesiswaan_dashboard(
            id_school_information: str = Query(...),
            id_class: Optional[str] = Query(None),
            semester: str = Query("ALL"),
            user_payload: dict = Depends(get_current_user_payload),
            db: Session = Depends(get_db),
        ):
            try:
                data = _daily_service.get_kesiswaan_dashboard(
                    db,
                    id_school_information=id_school_information,
                    id_class=id_class,
                    semester=semester,
                    user_payload=user_payload,
                )
                return cls.handle_success(
                    data=data,
                    message="Data dashboard kesiswaan berhasil diambil.",
                )
            except ValueError as ve:
                cls.handle_error(detail=str(ve), status_code=status.HTTP_400_BAD_REQUEST)
            except Exception as error:
                cls.handle_error(detail=str(error))

        @cls.router.get(
            "/counseling-dashboard",
            status_code=status.HTTP_200_OK,
            dependencies=[Depends(require_roles([
                "pembimbing_konseling",
                "kesiswaan",
                "wali_kelas",
                "walikelas",
                "kepala_sekolah",
                "guru_piket",
                "admin",
                "superadmin",
            ]))],
        )
        def get_counseling_dashboard(
            id_school_information: str = Query(...),
            id_class: Optional[str] = Query(None),
            semester: str = Query("ALL"),
            user_payload: dict = Depends(get_current_user_payload),
            db: Session = Depends(get_db),
        ):
            try:
                data = _daily_service.get_counseling_dashboard(
                    db,
                    id_school_information=id_school_information,
                    id_class=id_class,
                    semester=semester,
                    user_payload=user_payload,
                )
                return cls.handle_success(
                    data=data,
                    message="Data pemantauan konseling (< 95%) berhasil diambil.",
                )
            except ValueError as ve:
                cls.handle_error(detail=str(ve), status_code=status.HTTP_400_BAD_REQUEST)
            except Exception as error:
                cls.handle_error(detail=str(error))

        @cls.router.post(
            "/counseling-follow-ups",
            status_code=status.HTTP_201_CREATED,
            dependencies=[Depends(require_roles([
                "pembimbing_konseling",
                "kesiswaan",
                "kepala_sekolah",
                "admin",
                "superadmin",
            ]))],
        )
        def create_counseling_follow_up(
            payload: CounselingFollowUpCreateDto,
            user_payload: dict = Depends(get_current_user_payload),
            db: Session = Depends(get_db),
        ):
            try:
                res = _daily_service.create_counseling_follow_up(
                    db, dto=payload, user_payload=user_payload
                )
                return cls.handle_success(
                    data=res,
                    message="Catatan dan penanganan konseling berhasil disimpan.",
                    status_code=status.HTTP_201_CREATED,
                )
            except ValueError as ve:
                cls.handle_error(detail=str(ve), status_code=status.HTTP_400_BAD_REQUEST)
            except Exception as error:
                cls.handle_error(detail=str(error))

        @cls.router.put(
            "/counseling-follow-ups/{follow_up_id}",
            status_code=status.HTTP_200_OK,
            dependencies=[Depends(require_roles([
                "pembimbing_konseling",
                "kesiswaan",
                "kepala_sekolah",
                "admin",
                "superadmin",
            ]))],
        )
        def update_counseling_follow_up(
            follow_up_id: str,
            payload: CounselingFollowUpUpdateDto,
            db: Session = Depends(get_db),
        ):
            try:
                res = _daily_service.update_counseling_follow_up(
                    db, follow_up_id=follow_up_id, dto=payload
                )
                return cls.handle_success(
                    data=res,
                    message="Catatan konseling berhasil diperbarui.",
                )
            except ValueError as ve:
                cls.handle_error(detail=str(ve), status_code=status.HTTP_404_NOT_FOUND)
            except Exception as error:
                cls.handle_error(detail=str(error))

        @cls.router.get(
            "/kesiswaan-dashboard/export-excel",
            status_code=status.HTTP_200_OK,
            dependencies=[Depends(require_roles([
                "kesiswaan",
                "wali_kelas",
                "walikelas",
                "kepala_sekolah",
                "kurikulum",
                "guru_piket",
                "pembimbing_konseling",
                "tu",
                "admin",
                "superadmin",
            ]))],
        )
        def export_kesiswaan_excel(
            id_school_information: str = Query(...),
            id_class: Optional[str] = Query(None),
            semester: str = Query("ALL"),
            user_payload: dict = Depends(get_current_user_payload),
            db: Session = Depends(get_db),
        ):
            from fastapi.responses import Response
            try:
                content = _daily_service.export_kesiswaan_excel(
                    db,
                    id_school_information=id_school_information,
                    id_class=id_class,
                    semester=semester,
                    user_payload=user_payload,
                )
                return Response(
                    content=content,
                    media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    headers={
                        "Content-Disposition": 'attachment; filename="Rekapitulasi_Kehadiran_Siswa.xlsx"'
                    },
                )
            except ValueError as ve:
                cls.handle_error(detail=str(ve), status_code=status.HTTP_400_BAD_REQUEST)
            except Exception as error:
                cls.handle_error(detail=str(error))

        @cls.router.get(
            "/letter-types",
            status_code=status.HTTP_200_OK,
            dependencies=[Depends(require_roles(DAILY_ATTENDANCE_VIEW_ROLES))],
        )
        def get_letter_types(include_inactive: bool = Query(False)):
            from config.database.db import SessionLocal
            db = SessionLocal()
            try:
                data = _daily_service.get_letter_types(db, include_inactive=include_inactive)
                return cls.handle_success(data=data, message="Daftar jenis surat berhasil diambil.")
            except Exception as error:
                cls.handle_error(detail=str(error))
            finally:
                db.close()

        @cls.router.post(
            "/letter-types",
            status_code=status.HTTP_201_CREATED,
            dependencies=[Depends(require_roles(LEAVE_LETTER_VERIFY_ROLES))],
        )
        def create_letter_type(
            payload: LetterTypeCreateDto,
            user_payload: dict = Depends(get_current_user_payload),
            db: Session = Depends(get_db),
        ):
            try:
                data = _daily_service.create_letter_type(db, payload, user_payload)
                return cls.handle_success(data=data, message="Jenis surat baru berhasil ditambahkan.")
            except ValueError as ve:
                cls.handle_error(detail=str(ve), status_code=status.HTTP_400_BAD_REQUEST)
            except Exception as error:
                cls.handle_error(detail=str(error))

        @cls.router.patch(
            "/letter-types/{id_letter_type}/toggle",
            status_code=status.HTTP_200_OK,
            dependencies=[Depends(require_roles(LEAVE_LETTER_VERIFY_ROLES))],
        )
        def toggle_letter_type(
            id_letter_type: str,
            payload: LetterTypeToggleDto,
            user_payload: dict = Depends(get_current_user_payload),
            db: Session = Depends(get_db),
        ):
            try:
                data = _daily_service.toggle_letter_type(db, id_letter_type, payload.is_active, user_payload)
                return cls.handle_success(data=data, message="Status jenis surat berhasil diperbarui.")
            except ValueError as ve:
                cls.handle_error(detail=str(ve), status_code=status.HTTP_400_BAD_REQUEST)
            except Exception as error:
                cls.handle_error(detail=str(error))

        @cls.router.patch(
            "/letter-types/{id_letter_type}",
            status_code=status.HTTP_200_OK,
            dependencies=[Depends(require_roles(LEAVE_LETTER_VERIFY_ROLES))],
        )
        def update_letter_type(
            id_letter_type: str,
            payload: LetterTypeUpdateDto,
            user_payload: dict = Depends(get_current_user_payload),
            db: Session = Depends(get_db),
        ):
            try:
                data = _daily_service.update_letter_type(db, id_letter_type, payload, user_payload)
                return cls.handle_success(data=data, message="Jenis surat berhasil diperbarui.")
            except ValueError as ve:
                cls.handle_error(detail=str(ve), status_code=status.HTTP_400_BAD_REQUEST)
            except Exception as error:
                cls.handle_error(detail=str(error))

        @cls.router.delete(
            "/letter-types/{id_letter_type}",
            status_code=status.HTTP_200_OK,
            dependencies=[Depends(require_roles(LEAVE_LETTER_VERIFY_ROLES))],
        )
        def delete_letter_type(
            id_letter_type: str,
            user_payload: dict = Depends(get_current_user_payload),
            db: Session = Depends(get_db),
        ):
            try:
                data = _daily_service.delete_letter_type(db, id_letter_type, user_payload)
                return cls.handle_success(data=data, message="Jenis surat berhasil dihapus.")
            except ValueError as ve:
                cls.handle_error(detail=str(ve), status_code=status.HTTP_400_BAD_REQUEST)
            except Exception as error:
                cls.handle_error(detail=str(error))

        @cls.router.get(
            "/leave-letters/form-context",
            status_code=status.HTTP_200_OK,
            dependencies=[Depends(require_roles(DAILY_ATTENDANCE_VIEW_ROLES))],
        )
        def get_leave_form_context(
            id_school_information: str = Query(...),
            user_payload: dict = Depends(get_current_user_payload),
            db: Session = Depends(get_db),
        ):
            try:
                data = _daily_service.get_leave_form_context(db, id_school_information, user_payload)
                return cls.handle_success(data=data, message="Konteks form surat izin berhasil diambil.")
            except Exception as error:
                cls.handle_error(detail=str(error))

        @cls.router.get(
            "/leave-letters",
            status_code=status.HTTP_200_OK,
            dependencies=[Depends(require_roles(DAILY_ATTENDANCE_VIEW_ROLES))],
        )
        def get_leave_letters(
            id_school_information: str = Query(...),
            id_class: Optional[str] = Query(None),
            status_filter: Optional[str] = Query(None, alias="status"),
            date_filter: Optional[str] = Query(None, alias="date"),
            user_payload: dict = Depends(get_current_user_payload),
            db: Session = Depends(get_db),
        ):
            try:
                data = _daily_service.get_leave_letters(
                    db,
                    id_school_information=id_school_information,
                    user_payload=user_payload,
                    id_class=id_class,
                    status_filter=status_filter,
                    date_filter=date_filter,
                )
                return cls.handle_success(data=data, message="Daftar surat izin berhasil diambil.")
            except ValueError as ve:
                cls.handle_error(detail=str(ve), status_code=status.HTTP_400_BAD_REQUEST)
            except Exception as error:
                cls.handle_error(detail=str(error))

        @cls.router.post(
            "/leave-letters",
            status_code=status.HTTP_201_CREATED,
            dependencies=[Depends(require_roles(LEAVE_LETTER_SUBMIT_ROLES))],
        )
        def create_leave_letter(
            payload: LeaveLetterCreateDto,
            user_payload: dict = Depends(get_current_user_payload),
            db: Session = Depends(get_db),
        ):
            try:
                data = _daily_service.create_leave_letter(db, payload, user_payload)
                return cls.handle_success(data=data, message="Surat izin berhasil diajukan (Menunggu konfirmasi Guru Piket).")
            except ValueError as ve:
                cls.handle_error(detail=str(ve), status_code=status.HTTP_400_BAD_REQUEST)
            except Exception as error:
                cls.handle_error(detail=str(error))

        @cls.router.post(
            "/leave-letters/{id_leave_letter}/cancel",
            status_code=status.HTTP_200_OK,
            dependencies=[Depends(require_roles(LEAVE_LETTER_SUBMIT_ROLES))],
        )
        def cancel_leave_letter(
            id_leave_letter: str,
            user_payload: dict = Depends(get_current_user_payload),
            db: Session = Depends(get_db),
        ):
            try:
                data = _daily_service.cancel_leave_letter(db, id_leave_letter, user_payload)
                return cls.handle_success(data=data, message="Surat izin berhasil dibatalkan.")
            except ValueError as ve:
                cls.handle_error(detail=str(ve), status_code=status.HTTP_400_BAD_REQUEST)
            except Exception as error:
                cls.handle_error(detail=str(error))

        @cls.router.post(
            "/leave-letters/{id_leave_letter}/verify",
            status_code=status.HTTP_200_OK,
            dependencies=[Depends(require_roles(LEAVE_LETTER_VERIFY_ROLES))],
        )
        def verify_leave_letter(
            id_leave_letter: str,
            payload: LeaveLetterVerifyDto,
            user_payload: dict = Depends(get_current_user_payload),
            db: Session = Depends(get_db),
        ):
            try:
                data = _daily_service.verify_leave_letter(db, id_leave_letter, payload, user_payload)
                return cls.handle_success(data=data, message=f"Surat izin berhasil {data['status'].lower()}.")
            except ValueError as ve:
                cls.handle_error(detail=str(ve), status_code=status.HTTP_400_BAD_REQUEST)
            except Exception as error:
                cls.handle_error(detail=str(error))

        @cls.router.put(
            "/leave-letters/{id_leave_letter}",
            status_code=status.HTTP_200_OK,
            dependencies=[Depends(require_roles(LEAVE_LETTER_VERIFY_ROLES))],
        )
        def update_leave_letter(
            id_leave_letter: str,
            payload: LeaveLetterUpdateDto,
            user_payload: dict = Depends(get_current_user_payload),
            db: Session = Depends(get_db),
        ):
            try:
                data = _daily_service.update_leave_letter(db, id_leave_letter, payload, user_payload)
                return cls.handle_success(data=data, message="Surat izin berhasil diperbarui oleh Guru Piket.")
            except ValueError as ve:
                cls.handle_error(detail=str(ve), status_code=status.HTTP_400_BAD_REQUEST)
            except Exception as error:
                cls.handle_error(detail=str(error))

        @cls.router.get(
            "/export-monthly-docx",
            status_code=status.HTTP_200_OK,
            dependencies=[Depends(require_roles(DAILY_ATTENDANCE_VIEW_ROLES))],
        )
        def export_monthly_docx(
            id_school_information: str = Query(...),
            id_class: str = Query(...),
            year: int = Query(...),
            month: int = Query(...),
            user_payload: dict = Depends(get_current_user_payload),
            db: Session = Depends(get_db),
        ):
            try:
                doc_bytes, filename = _daily_service.export_monthly_ledger_docx(
                    db, id_school_information, id_class, year, month, user_payload
                )
                return Response(
                    content=doc_bytes,
                    media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                    headers={"Content-Disposition": f'attachment; filename="{filename}"'},
                )
            except ValueError as ve:
                cls.handle_error(detail=str(ve), status_code=status.HTTP_400_BAD_REQUEST)
            except Exception as error:
                cls.handle_error(detail=str(error))

        @cls.router.get(
            "/export-daily-cards-docx",
            status_code=status.HTTP_200_OK,
            dependencies=[Depends(require_roles(DAILY_ATTENDANCE_VIEW_ROLES))],
        )
        def export_daily_cards_docx(
            id_school_information: str = Query(...),
            id_class: str = Query(...),
            semester: str = Query("ALL"),
            month_key: Optional[str] = Query(None),
            user_payload: dict = Depends(get_current_user_payload),
            db: Session = Depends(get_db),
        ):
            try:
                doc_bytes, filename = _daily_service.export_daily_cards_docx(
                    db, id_school_information, id_class, semester, month_key, user_payload
                )
                return Response(
                    content=doc_bytes,
                    media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                    headers={"Content-Disposition": f'attachment; filename="{filename}"'},
                )
            except ValueError as ve:
                cls.handle_error(detail=str(ve), status_code=status.HTTP_400_BAD_REQUEST)
            except Exception as error:
                cls.handle_error(detail=str(error))


DailyAttendanceController.register_routes()
