from typing import Optional
from fastapi import Depends, Query, Response, status
from sqlalchemy.orm import Session
from config.database.db import get_db
from common.base.baseController import BaseController
from domains.auth.auth_middleware import get_current_user_payload, require_roles
from domains.rapor.rapor_service import RaporService
from domains.rapor.dto.rapor_schema import RaporDecisionSaveDTO


_service = RaporService()
RAPOR_ROLES = [
    "guru",
    "teacher",
    "wali_kelas",
    "walikelas",
    "kurikulum",
    "waka_kurikulum",
    "kepala_sekolah",
    "admin",
    "superadmin",
]
RAPOR_VIEW_ROLES = [*RAPOR_ROLES, "siswa", "student"]
TRANSCRIPT_VIEW_ROLES = [
    *RAPOR_VIEW_ROLES,
    "tu",
    "kaprodi",
    "kesiswaan",
    "pembimbing_konseling",
    "orang_tua",
    "parent",
]


class RaporController(BaseController, prefix="/rapor", tags=["Rapor"]):
    @classmethod
    def register_routes(cls):
        @cls.router.get(
            "/classes",
            status_code=status.HTTP_200_OK,
            dependencies=[Depends(require_roles(RAPOR_VIEW_ROLES))],
        )
        def get_classes(
            id_school_information: Optional[str] = Query(None),
            payload: dict = Depends(get_current_user_payload),
            db: Session = Depends(get_db),
        ):
            try:
                data = _service.get_accessible_classes(db, payload, id_school_information)
                return cls.handle_success(data=data, message="Daftar kelas rapor berhasil dimuat")
            except Exception as err:
                cls.handle_error(detail=str(err))

        @cls.router.get(
            "/student-report",
            status_code=status.HTTP_200_OK,
            dependencies=[Depends(require_roles(RAPOR_VIEW_ROLES))],
        )
        def get_student_report(
            id_school_information: str = Query(...),
            id_class: str = Query(...),
            id_student: str = Query(...),
            semester: str = Query("ganjil"),
            payload: dict = Depends(get_current_user_payload),
            db: Session = Depends(get_db),
        ):
            try:
                data = _service.get_student_report(
                    db, id_school_information, id_class, id_student, semester, payload
                )
                return cls.handle_success(data=data, message="Data rapor siswa berhasil dimuat")
            except PermissionError as pe:
                cls.handle_error(detail=str(pe), status_code=status.HTTP_403_FORBIDDEN)
            except ValueError as ve:
                cls.handle_error(detail=str(ve), status_code=status.HTTP_400_BAD_REQUEST)
            except Exception as err:
                cls.handle_error(detail=str(err))

        @cls.router.post(
            "/decision",
            status_code=status.HTTP_200_OK,
            dependencies=[Depends(require_roles(RAPOR_ROLES))],
        )
        def save_decision(
            data: RaporDecisionSaveDTO,
            payload: dict = Depends(get_current_user_payload),
            db: Session = Depends(get_db),
        ):
            try:
                res = _service.save_decision(db, data, payload)
                return cls.handle_success(data=res, message="Keputusan & berkas rapor berhasil disimpan")
            except Exception as err:
                cls.handle_error(detail=str(err))

        @cls.router.get(
            "/export-pdf",
            status_code=status.HTTP_200_OK,
            dependencies=[Depends(require_roles(RAPOR_VIEW_ROLES))],
        )
        def export_pdf(
            id_school_information: str = Query(...),
            id_class: str = Query(...),
            id_student: str = Query(...),
            semester: str = Query("ganjil"),
            payload: dict = Depends(get_current_user_payload),
            db: Session = Depends(get_db),
        ):
            try:
                pdf_bytes, filename = _service.export_rapor_pdf(
                    db, id_school_information, id_class, id_student, semester, payload
                )
                return Response(
                    content=pdf_bytes,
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
            "/transcript/students",
            status_code=status.HTTP_200_OK,
            dependencies=[Depends(require_roles(TRANSCRIPT_VIEW_ROLES))],
        )
        def get_transcript_students(
            id_school_information: Optional[str] = Query(None),
            payload: dict = Depends(get_current_user_payload),
            db: Session = Depends(get_db),
        ):
            try:
                data = _service.get_transcript_students(db, payload, id_school_information)
                return cls.handle_success(data=data, message="Daftar siswa transkrip berhasil dimuat")
            except Exception as err:
                cls.handle_error(detail=str(err))

        @cls.router.get(
            "/transcript",
            status_code=status.HTTP_200_OK,
            dependencies=[Depends(require_roles(TRANSCRIPT_VIEW_ROLES))],
        )
        def get_student_transcript(
            id_student: Optional[str] = Query(None),
            id_school_information: Optional[str] = Query(None),
            payload: dict = Depends(get_current_user_payload),
            db: Session = Depends(get_db),
        ):
            try:
                data = _service.get_student_transcript(
                    db, payload, id_student=id_student, id_school_information=id_school_information
                )
                return cls.handle_success(data=data, message="Transkrip nilai siswa berhasil dimuat")
            except ValueError as ve:
                cls.handle_error(detail=str(ve), status_code=status.HTTP_400_BAD_REQUEST)
            except Exception as err:
                cls.handle_error(detail=str(err))


RaporController.register_routes()
router = RaporController.get_router()
