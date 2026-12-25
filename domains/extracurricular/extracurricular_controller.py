from typing import Optional
from fastapi import Depends, Query, status
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session
from config.database.db import get_db
from common.base.baseController import BaseController
from domains.auth.auth_middleware import get_current_user_payload, require_roles
from domains.extracurricular.extracurricular_service import ExtracurricularService
from domains.extracurricular.dto.extracurricular_schema import (
    ExtracurricularCreate,
    ExtracurricularUpdate,
    AddParticipantsRequest,
    TpCreateRequest,
    TpUpdateRequest,
    BulkGradeSaveRequest,
    ExtraAttendanceBatchRequest,
    ExtraAttendanceScanRequest,
    ExtraAttendanceSessionStatusRequest,
)


_service = ExtracurricularService()
CURRICULUM_ROLES = ["kurikulum", "waka_kurikulum", "admin", "superadmin"]
COACH_AND_CURRICULUM_ROLES = ["guru", "kurikulum", "waka_kurikulum", "admin", "superadmin"]
ALL_EKSTRA_ROLES = ["siswa", "student", "guru", "kurikulum", "waka_kurikulum", "admin", "superadmin"]


class ExtracurricularController(
    BaseController, prefix="/extracurriculars", tags=["Extracurriculars"]
):
    @classmethod
    def register_routes(cls):
        @cls.router.get(
            "/",
            status_code=status.HTTP_200_OK,
            dependencies=[Depends(require_roles(ALL_EKSTRA_ROLES))],
        )
        def get_all(
            id_school_information: Optional[str] = Query(None),
            semester: Optional[str] = Query(None),
            status_filter: Optional[str] = Query(None, alias="status"),
            search: Optional[str] = Query(None),
            for_registration: bool = Query(False),
            payload: dict = Depends(get_current_user_payload),
            db: Session = Depends(get_db),
        ):
            try:
                data = _service.list_extracurriculars(
                    db,
                    user_payload=payload,
                    id_school_information=id_school_information,
                    semester=semester,
                    status=status_filter,
                    search=search,
                    for_registration=for_registration,
                )
                return cls.handle_success(
                    data=data, message="Data ekstrakurikuler berhasil dimuat"
                )
            except Exception as err:
                cls.handle_error(detail=str(err))

        @cls.router.get(
            "/my",
            status_code=status.HTTP_200_OK,
            dependencies=[Depends(require_roles(["siswa", "student"]))],
        )
        def get_my_ekstra(
            payload: dict = Depends(get_current_user_payload),
            db: Session = Depends(get_db),
        ):
            try:
                data = _service.get_my_extracurriculars(db, payload)
                return cls.handle_success(
                    data=data, message="Data ekstrakurikuler saya berhasil dimuat"
                )
            except ValueError as ve:
                cls.handle_error(detail=str(ve), status_code=status.HTTP_400_BAD_REQUEST)
            except Exception as err:
                cls.handle_error(detail=str(err))

        @cls.router.get(
            "/my-attendance",
            status_code=status.HTTP_200_OK,
            dependencies=[Depends(require_roles(["siswa", "student"]))],
        )
        def get_my_attendance(
            payload: dict = Depends(get_current_user_payload),
            db: Session = Depends(get_db),
        ):
            try:
                data = _service.get_my_attendance(db, payload)
                return cls.handle_success(
                    data=data, message="Daftar kehadiran ekstrakurikuler berhasil dimuat"
                )
            except PermissionError as pe:
                cls.handle_error(detail=str(pe), status_code=status.HTTP_403_FORBIDDEN)
            except Exception as err:
                cls.handle_error(detail=str(err))

        @cls.router.post(
            "/",
            status_code=status.HTTP_201_CREATED,
            dependencies=[Depends(require_roles(CURRICULUM_ROLES))],
        )
        def create_ekstra(
            data: ExtracurricularCreate,
            db: Session = Depends(get_db),
        ):
            try:
                record = _service.create_extracurricular(db, data)
                return cls.handle_success(
                    data=record,
                    message="Data ekstrakurikuler berhasil ditambahkan",
                    status_code=status.HTTP_201_CREATED,
                )
            except ValueError as ve:
                cls.handle_error(detail=str(ve), status_code=status.HTTP_400_BAD_REQUEST)
            except Exception as err:
                cls.handle_error(detail=str(err))

        @cls.router.put(
            "/{id_extracurricular}",
            status_code=status.HTTP_200_OK,
            dependencies=[Depends(require_roles(CURRICULUM_ROLES))],
        )
        def update_ekstra(
            id_extracurricular: str,
            data: ExtracurricularUpdate,
            db: Session = Depends(get_db),
        ):
            try:
                record = _service.update_extracurricular(db, id_extracurricular, data)
                return cls.handle_success(
                    data=record, message="Data ekstrakurikuler berhasil diperbarui"
                )
            except ValueError as ve:
                cls.handle_error(detail=str(ve), status_code=status.HTTP_400_BAD_REQUEST)
            except Exception as err:
                cls.handle_error(detail=str(err))

        @cls.router.delete(
            "/{id_extracurricular}",
            status_code=status.HTTP_200_OK,
            dependencies=[Depends(require_roles(CURRICULUM_ROLES))],
        )
        def delete_ekstra(
            id_extracurricular: str,
            db: Session = Depends(get_db),
        ):
            try:
                _service.delete_extracurricular(db, id_extracurricular)
                return cls.handle_success(
                    data={"id_extracurricular": id_extracurricular},
                    message="Data ekstrakurikuler berhasil dihapus",
                )
            except ValueError as ve:
                cls.handle_error(detail=str(ve), status_code=status.HTTP_400_BAD_REQUEST)
            except Exception as err:
                cls.handle_error(detail=str(err))

        @cls.router.post(
            "/{id_extracurricular}/register",
            status_code=status.HTTP_200_OK,
            dependencies=[Depends(require_roles(["siswa", "student"]))],
        )
        def register_self(
            id_extracurricular: str,
            payload: dict = Depends(get_current_user_payload),
            db: Session = Depends(get_db),
        ):
            try:
                record = _service.register_student_self(db, id_extracurricular, payload)
                return cls.handle_success(
                    data=record,
                    message="Pendaftaran ekstrakurikuler berhasil!",
                )
            except ValueError as ve:
                cls.handle_error(detail=str(ve), status_code=status.HTTP_400_BAD_REQUEST)
            except Exception as err:
                cls.handle_error(detail=str(err))

        @cls.router.get(
            "/{id_extracurricular}/participants",
            status_code=status.HTTP_200_OK,
            dependencies=[Depends(require_roles(COACH_AND_CURRICULUM_ROLES))],
        )
        def get_participants(
            id_extracurricular: str,
            payload: dict = Depends(get_current_user_payload),
            db: Session = Depends(get_db),
        ):
            try:
                data = _service.list_participants(db, id_extracurricular, payload)
                return cls.handle_success(
                    data=data, message="Daftar peserta berhasil dimuat"
                )
            except PermissionError as pe:
                cls.handle_error(detail=str(pe), status_code=status.HTTP_403_FORBIDDEN)
            except Exception as err:
                cls.handle_error(detail=str(err))

        @cls.router.post(
            "/{id_extracurricular}/participants",
            status_code=status.HTTP_200_OK,
            dependencies=[Depends(require_roles(COACH_AND_CURRICULUM_ROLES))],
        )
        def add_participants(
            id_extracurricular: str,
            data: AddParticipantsRequest,
            payload: dict = Depends(get_current_user_payload),
            db: Session = Depends(get_db),
        ):
            try:
                res = _service.add_participants(
                    db, id_extracurricular, data.student_ids, payload
                )
                return cls.handle_success(
                    data=res, message="Peserta berhasil ditambahkan"
                )
            except PermissionError as pe:
                cls.handle_error(detail=str(pe), status_code=status.HTTP_403_FORBIDDEN)
            except ValueError as ve:
                cls.handle_error(detail=str(ve), status_code=status.HTTP_400_BAD_REQUEST)
            except Exception as err:
                cls.handle_error(detail=str(err))

        @cls.router.delete(
            "/{id_extracurricular}/participants/{id_participant}",
            status_code=status.HTTP_200_OK,
            dependencies=[Depends(require_roles(COACH_AND_CURRICULUM_ROLES))],
        )
        def remove_participant(
            id_extracurricular: str,
            id_participant: str,
            payload: dict = Depends(get_current_user_payload),
            db: Session = Depends(get_db),
        ):
            try:
                _service.remove_participant(
                    db, id_extracurricular, id_participant, payload
                )
                return cls.handle_success(
                    data={"id_participant": id_participant},
                    message="Peserta berhasil dikeluarkan dari ekstrakurikuler",
                )
            except PermissionError as pe:
                cls.handle_error(detail=str(pe), status_code=status.HTTP_403_FORBIDDEN)
            except ValueError as ve:
                cls.handle_error(detail=str(ve), status_code=status.HTTP_400_BAD_REQUEST)
            except Exception as err:
                cls.handle_error(detail=str(err))

        @cls.router.get(
            "/{id_extracurricular}/tps",
            status_code=status.HTTP_200_OK,
            dependencies=[Depends(require_roles(COACH_AND_CURRICULUM_ROLES))],
        )
        def get_tps(
            id_extracurricular: str,
            payload: dict = Depends(get_current_user_payload),
            db: Session = Depends(get_db),
        ):
            try:
                data = _service.list_tps(db, id_extracurricular, payload)
                return cls.handle_success(
                    data=data, message="Daftar tujuan pembelajaran berhasil dimuat"
                )
            except PermissionError as pe:
                cls.handle_error(detail=str(pe), status_code=status.HTTP_403_FORBIDDEN)
            except Exception as err:
                cls.handle_error(detail=str(err))

        @cls.router.post(
            "/{id_extracurricular}/tps",
            status_code=status.HTTP_201_CREATED,
            dependencies=[Depends(require_roles(["guru"]))],
        )
        def create_tp(
            id_extracurricular: str,
            data: TpCreateRequest,
            payload: dict = Depends(get_current_user_payload),
            db: Session = Depends(get_db),
        ):
            try:
                res = _service.create_tp(
                    db, id_extracurricular, data.deskripsi_tp, payload
                )
                return cls.handle_success(
                    data=res,
                    message="Tujuan pembelajaran berhasil ditambahkan",
                    status_code=status.HTTP_201_CREATED,
                )
            except PermissionError as pe:
                cls.handle_error(detail=str(pe), status_code=status.HTTP_403_FORBIDDEN)
            except Exception as err:
                cls.handle_error(detail=str(err))

        @cls.router.put(
            "/{id_extracurricular}/tps/{id_tp}",
            status_code=status.HTTP_200_OK,
            dependencies=[Depends(require_roles(["guru"]))],
        )
        def update_tp(
            id_extracurricular: str,
            id_tp: str,
            data: TpUpdateRequest,
            payload: dict = Depends(get_current_user_payload),
            db: Session = Depends(get_db),
        ):
            try:
                res = _service.update_tp(
                    db, id_extracurricular, id_tp, data.deskripsi_tp, payload
                )
                return cls.handle_success(
                    data=res,
                    message="Tujuan pembelajaran berhasil diperbarui",
                )
            except PermissionError as pe:
                cls.handle_error(detail=str(pe), status_code=status.HTTP_403_FORBIDDEN)
            except ValueError as ve:
                cls.handle_error(detail=str(ve), status_code=status.HTTP_400_BAD_REQUEST)
            except Exception as err:
                cls.handle_error(detail=str(err))

        @cls.router.delete(
            "/{id_extracurricular}/tps/{id_tp}",
            status_code=status.HTTP_200_OK,
            dependencies=[Depends(require_roles(["guru"]))],
        )
        def delete_tp(
            id_extracurricular: str,
            id_tp: str,
            payload: dict = Depends(get_current_user_payload),
            db: Session = Depends(get_db),
        ):
            try:
                _service.delete_tp(db, id_extracurricular, id_tp, payload)
                return cls.handle_success(
                    data={"id_tp": id_tp},
                    message="Tujuan pembelajaran berhasil dihapus",
                )
            except PermissionError as pe:
                cls.handle_error(detail=str(pe), status_code=status.HTTP_403_FORBIDDEN)
            except ValueError as ve:
                cls.handle_error(detail=str(ve), status_code=status.HTTP_400_BAD_REQUEST)
            except Exception as err:
                cls.handle_error(detail=str(err))

        @cls.router.post(
            "/{id_extracurricular}/grades/bulk",
            status_code=status.HTTP_200_OK,
            dependencies=[Depends(require_roles(["guru"]))],
        )
        def save_bulk_grades(
            id_extracurricular: str,
            data: BulkGradeSaveRequest,
            payload: dict = Depends(get_current_user_payload),
            db: Session = Depends(get_db),
        ):
            try:
                res = _service.save_bulk_grades(
                    db, id_extracurricular, data.grades, payload
                )
                return cls.handle_success(
                    data=res, message="Nilai deskripsi berhasil disimpan"
                )
            except PermissionError as pe:
                cls.handle_error(detail=str(pe), status_code=status.HTTP_403_FORBIDDEN)
            except ValueError as ve:
                cls.handle_error(detail=str(ve), status_code=status.HTTP_400_BAD_REQUEST)
            except Exception as err:
                cls.handle_error(detail=str(err))

        @cls.router.get(
            "/{id_extracurricular}/grades/export-excel",
            status_code=status.HTTP_200_OK,
            dependencies=[Depends(require_roles(COACH_AND_CURRICULUM_ROLES))],
        )
        def export_grades_excel(
            id_extracurricular: str,
            payload: dict = Depends(get_current_user_payload),
            db: Session = Depends(get_db),
        ):
            try:
                buf, filename = _service.export_grades_excel(
                    db, id_extracurricular, payload
                )
                return StreamingResponse(
                    buf,
                    media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    headers={"Content-Disposition": f'attachment; filename="{filename}"'},
                )
            except PermissionError as pe:
                cls.handle_error(detail=str(pe), status_code=status.HTTP_403_FORBIDDEN)
            except ValueError as ve:
                cls.handle_error(detail=str(ve), status_code=status.HTTP_400_BAD_REQUEST)
            except Exception as err:
                cls.handle_error(detail=str(err))

        @cls.router.get(
            "/{id_extracurricular}/attendance/meetings",
            status_code=status.HTTP_200_OK,
            dependencies=[Depends(require_roles(COACH_AND_CURRICULUM_ROLES))],
        )
        def get_attendance_meetings(
            id_extracurricular: str,
            payload: dict = Depends(get_current_user_payload),
            db: Session = Depends(get_db),
        ):
            try:
                data = _service.get_attendance_meetings(db, id_extracurricular, payload)
                return cls.handle_success(data=data, message="Daftar pertemuan ekstrakurikuler berhasil dimuat")
            except PermissionError as pe:
                cls.handle_error(detail=str(pe), status_code=status.HTTP_403_FORBIDDEN)
            except ValueError as ve:
                cls.handle_error(detail=str(ve), status_code=status.HTTP_400_BAD_REQUEST)
            except Exception as err:
                cls.handle_error(detail=str(err))

        @cls.router.get(
            "/{id_extracurricular}/attendance/sheet",
            status_code=status.HTTP_200_OK,
            dependencies=[Depends(require_roles(COACH_AND_CURRICULUM_ROLES))],
        )
        def get_attendance_sheet(
            id_extracurricular: str,
            meeting_date: str = Query(...),
            payload: dict = Depends(get_current_user_payload),
            db: Session = Depends(get_db),
        ):
            try:
                data = _service.get_attendance_sheet(db, id_extracurricular, meeting_date, payload)
                return cls.handle_success(data=data, message="Lembar kehadiran ekstrakurikuler berhasil dimuat")
            except PermissionError as pe:
                cls.handle_error(detail=str(pe), status_code=status.HTTP_403_FORBIDDEN)
            except ValueError as ve:
                cls.handle_error(detail=str(ve), status_code=status.HTTP_400_BAD_REQUEST)
            except Exception as err:
                cls.handle_error(detail=str(err))

        @cls.router.post(
            "/{id_extracurricular}/attendance/batch",
            status_code=status.HTTP_200_OK,
            dependencies=[Depends(require_roles(COACH_AND_CURRICULUM_ROLES))],
        )
        def save_attendance_batch(
            id_extracurricular: str,
            data: ExtraAttendanceBatchRequest,
            payload: dict = Depends(get_current_user_payload),
            db: Session = Depends(get_db),
        ):
            try:
                res = _service.save_attendance_batch(db, id_extracurricular, data, payload)
                return cls.handle_success(data=res, message="Kehadiran ekstrakurikuler berhasil disimpan")
            except PermissionError as pe:
                cls.handle_error(detail=str(pe), status_code=status.HTTP_403_FORBIDDEN)
            except ValueError as ve:
                cls.handle_error(detail=str(ve), status_code=status.HTTP_400_BAD_REQUEST)
            except Exception as err:
                cls.handle_error(detail=str(err))

        @cls.router.put(
            "/{id_extracurricular}/attendance/session-status",
            status_code=status.HTTP_200_OK,
            dependencies=[Depends(require_roles(COACH_AND_CURRICULUM_ROLES))],
        )
        def update_attendance_session_status(
            id_extracurricular: str,
            data: ExtraAttendanceSessionStatusRequest,
            payload: dict = Depends(get_current_user_payload),
            db: Session = Depends(get_db),
        ):
            try:
                res = _service.update_attendance_session_status(db, id_extracurricular, data, payload)
                return cls.handle_success(data=res, message="Status buka/tutup form kehadiran berhasil diperbarui")
            except PermissionError as pe:
                cls.handle_error(detail=str(pe), status_code=status.HTTP_403_FORBIDDEN)
            except ValueError as ve:
                cls.handle_error(detail=str(ve), status_code=status.HTTP_400_BAD_REQUEST)
            except Exception as err:
                cls.handle_error(detail=str(err))

        @cls.router.get(
            "/{id_extracurricular}/attendance/export-buku-kemajuan",
            status_code=status.HTTP_200_OK,
            dependencies=[Depends(require_roles(COACH_AND_CURRICULUM_ROLES))],
        )
        def export_buku_kemajuan(
            id_extracurricular: str,
            payload: dict = Depends(get_current_user_payload),
            db: Session = Depends(get_db),
        ):
            try:
                buf, filename = _service.export_buku_kemajuan_pdf(db, id_extracurricular, payload)
                return StreamingResponse(
                    buf,
                    media_type="application/pdf",
                    headers={"Content-Disposition": f'attachment; filename="{filename}"'},
                )
            except PermissionError as pe:
                cls.handle_error(detail=str(pe), status_code=status.HTTP_403_FORBIDDEN)
            except ValueError as ve:
                cls.handle_error(detail=str(ve), status_code=status.HTTP_400_BAD_REQUEST)
            except Exception as err:
                cls.handle_error(detail=str(err))

        @cls.router.get(
            "/{id_extracurricular}/attendance/export-kehadiran",
            status_code=status.HTTP_200_OK,
            dependencies=[Depends(require_roles(COACH_AND_CURRICULUM_ROLES))],
        )
        def export_kehadiran_pdf(
            id_extracurricular: str,
            payload: dict = Depends(get_current_user_payload),
            db: Session = Depends(get_db),
        ):
            try:
                buf, filename = _service.export_kehadiran_pdf(db, id_extracurricular, payload)
                return StreamingResponse(
                    buf,
                    media_type="application/pdf",
                    headers={"Content-Disposition": f'attachment; filename="{filename}"'},
                )
            except PermissionError as pe:
                cls.handle_error(detail=str(pe), status_code=status.HTTP_403_FORBIDDEN)
            except ValueError as ve:
                cls.handle_error(detail=str(ve), status_code=status.HTTP_400_BAD_REQUEST)
            except Exception as err:
                cls.handle_error(detail=str(err))

        @cls.router.post(
            "/{id_extracurricular}/attendance/scan",
            status_code=status.HTTP_200_OK,
            dependencies=[Depends(require_roles(ALL_EKSTRA_ROLES))],
        )
        def scan_attendance(
            id_extracurricular: str,
            data: ExtraAttendanceScanRequest,
            payload: dict = Depends(get_current_user_payload),
            db: Session = Depends(get_db),
        ):
            try:
                res = _service.scan_attendance(db, id_extracurricular, data, payload)
                return cls.handle_success(data=res, message=res.get("message", "Presensi berhasil"))
            except PermissionError as pe:
                cls.handle_error(detail=str(pe), status_code=status.HTTP_403_FORBIDDEN)
            except ValueError as ve:
                cls.handle_error(detail=str(ve), status_code=status.HTTP_400_BAD_REQUEST)
            except Exception as err:
                cls.handle_error(detail=str(err))


ExtracurricularController.register_routes()
router = ExtracurricularController.get_router()
