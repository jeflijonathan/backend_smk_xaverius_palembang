from typing import Optional
from fastapi import Depends, Query, Response, status
from sqlalchemy.orm import Session
from config.database.db import get_db
from common.base.baseController import BaseController, PaginationParams
from domains.auth.auth_middleware import get_current_user_payload, require_roles
from domains.internshipSupervisor.internship_supervisor_service import InternshipSupervisorService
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


_service = InternshipSupervisorService()
SUPERVISOR_MANAGER_ROLES = ["tu", "kurikulum", "waka_kurikulum", "admin", "superadmin"]
KAPRODI_ROLES = ["kaprodi"]
PKL_REGISTRATION_ROLES = [
    "tu",
    "kurikulum",
    "waka_kurikulum",
    "guru_pembimbing",
    "pembimbing_iduka",
    "pembimbing_pkl",
    "kaprodi",
    "kesiswaan",
    "kepala_sekolah",
    "admin",
    "superadmin",
]
PKL_VIEW_ROLES = [*PKL_REGISTRATION_ROLES, "wali_kelas", "walikelas", "siswa", "student"]


class InternshipSupervisorController(
    BaseController,
    prefix="/internship-supervisors",
    tags=["Internship Supervisors"],
):
    @classmethod
    def register_routes(cls):
        @cls.router.get(
            "/",
            status_code=status.HTTP_200_OK,
            dependencies=[Depends(require_roles(PKL_REGISTRATION_ROLES))],
        )
        def get_all(
            pagination: PaginationParams = Depends(),
            db: Session = Depends(get_db),
        ):
            try:
                res = _service.get_all(
                    db,
                    page=pagination.page,
                    limit=pagination.limit,
                    search=pagination.value,
                )
                return cls.handle_paginated_success(
                    data=res["data"],
                    total_data=res["total"],
                    page=pagination.page,
                    limit=pagination.limit,
                    message="Data pembimbing kerja praktik berhasil dimuat",
                )
            except Exception as err:
                cls.handle_error(detail=str(err))

        @cls.router.get(
            "/registrations",
            status_code=status.HTTP_200_OK,
            dependencies=[Depends(require_roles(PKL_REGISTRATION_ROLES))],
        )
        def get_registrations(
            id_school_information: Optional[str] = Query(None),
            search: Optional[str] = Query(None),
            db: Session = Depends(get_db),
        ):
            try:
                data = _service.get_registrations(
                    db,
                    id_school_information=id_school_information,
                    search=search,
                )
                return cls.handle_success(
                    data=data,
                    message="Daftar registrasi peserta PKL berhasil dimuat",
                )
            except Exception as err:
                cls.handle_error(detail=str(err))

        @cls.router.post(
            "/registrations",
            status_code=status.HTTP_201_CREATED,
            dependencies=[Depends(require_roles(PKL_REGISTRATION_ROLES))],
        )
        def create_registration(
            data: CreateInternshipRegistrationDTO,
            db: Session = Depends(get_db),
        ):
            try:
                record = _service.create_registration(db, data)
                return cls.handle_success(
                    data=record,
                    message="Siswa berhasil didaftarkan ke kegiatan PKL",
                    status_code=status.HTTP_201_CREATED,
                )
            except ValueError as ve:
                cls.handle_error(detail=str(ve), status_code=status.HTTP_400_BAD_REQUEST)
            except Exception as err:
                cls.handle_error(detail=str(err))

        @cls.router.put(
            "/registrations/{registration_id}",
            status_code=status.HTTP_200_OK,
            dependencies=[Depends(require_roles(PKL_REGISTRATION_ROLES))],
        )
        def update_registration(
            registration_id: str,
            data: UpdateInternshipRegistrationDTO,
            db: Session = Depends(get_db),
        ):
            try:
                record = _service.update_registration(db, registration_id, data)
                return cls.handle_success(
                    data=record,
                    message="Data registrasi PKL berhasil diperbarui",
                )
            except ValueError as ve:
                cls.handle_error(detail=str(ve), status_code=status.HTTP_400_BAD_REQUEST)
            except Exception as err:
                cls.handle_error(detail=str(err))

        @cls.router.delete(
            "/registrations/{registration_id}",
            status_code=status.HTTP_200_OK,
            dependencies=[Depends(require_roles(PKL_REGISTRATION_ROLES))],
        )
        def delete_registration(
            registration_id: str,
            db: Session = Depends(get_db),
        ):
            try:
                _service.delete_registration(db, registration_id)
                return cls.handle_success(
                    data={"id": registration_id},
                    message="Data registrasi PKL berhasil dihapus",
                )
            except ValueError as ve:
                cls.handle_error(detail=str(ve), status_code=status.HTTP_404_NOT_FOUND)
            except Exception as err:
                cls.handle_error(detail=str(err))

        @cls.router.get(
            "/schedules/my",
            status_code=status.HTTP_200_OK,
            dependencies=[Depends(require_roles([*PKL_REGISTRATION_ROLES, "siswa", "student"]))],
        )
        def get_my_schedule(
            payload: dict = Depends(get_current_user_payload),
            db: Session = Depends(get_db),
        ):
            try:
                role = _service._get_payload_role(payload)
                if role in ("siswa", "student"):
                    data = _service.get_student_schedule(db, payload.get("sub"))
                else:
                    sup_id = payload.get("supervisor_id") or payload.get("sub")
                    data = _service.get_schedules(db, sup_id)
                return cls.handle_success(
                    data=data,
                    message="Jadwal jam pelaksanaan PKL berhasil dimuat",
                )
            except ValueError as ve:
                cls.handle_error(detail=str(ve), status_code=status.HTTP_404_NOT_FOUND)
            except Exception as err:
                cls.handle_error(detail=str(err))

        @cls.router.get(
            "/schedules",
            status_code=status.HTTP_200_OK,
            dependencies=[Depends(require_roles(PKL_REGISTRATION_ROLES))],
        )
        def get_schedules(
            id_internship_supervisor: Optional[str] = Query(None),
            payload: dict = Depends(get_current_user_payload),
            db: Session = Depends(get_db),
        ):
            try:
                role = _service._get_payload_role(payload)
                target_id = id_internship_supervisor
                if role in ("pembimbing_iduka", "pembimbing_pkl"):
                    target_id = payload.get("supervisor_id") or payload.get("sub")
                if not target_id:
                    raise ValueError("id_internship_supervisor wajib diisi.")
                data = _service.get_schedules(db, target_id)
                return cls.handle_success(
                    data=data,
                    message="Jadwal jam pelaksanaan PKL berhasil dimuat",
                )
            except ValueError as ve:
                cls.handle_error(detail=str(ve), status_code=status.HTTP_400_BAD_REQUEST)
            except Exception as err:
                cls.handle_error(detail=str(err))

        @cls.router.put(
            "/schedules",
            status_code=status.HTTP_200_OK,
            dependencies=[Depends(require_roles([*PKL_REGISTRATION_ROLES, "siswa", "student"]))],
        )
        def save_schedules(
            data: SaveInternshipScheduleDTO,
            payload: dict = Depends(get_current_user_payload),
            db: Session = Depends(get_db),
        ):
            try:
                role = _service._get_payload_role(payload)
                if role in ("pembimbing_iduka", "pembimbing_pkl"):
                    own_id = payload.get("supervisor_id") or payload.get("sub")
                    if own_id:
                        data.id_internship_supervisor = own_id
                elif role in ("siswa", "student"):
                    data.id_internship_supervisor = _service.get_student_supervisor_id(
                        db, payload.get("sub")
                    )
                saved = _service.save_schedules(db, data)
                return cls.handle_success(
                    data=saved,
                    message="Pelaksanaan jam masuk, istirahat, dan pulang PKL berhasil disimpan",
                )
            except ValueError as ve:
                cls.handle_error(detail=str(ve), status_code=status.HTTP_400_BAD_REQUEST)
            except Exception as err:
                cls.handle_error(detail=str(err))

        @cls.router.get(
            "/attendances/registrations",
            status_code=status.HTTP_200_OK,
            dependencies=[Depends(require_roles(PKL_VIEW_ROLES))],
        )
        def get_accessible_pkl_registrations(
            payload: dict = Depends(get_current_user_payload),
            db: Session = Depends(get_db),
        ):
            try:
                data = _service.get_accessible_registrations(db, payload)
                return cls.handle_success(
                    data=data,
                    message="Daftar peserta PKL berhasil dimuat",
                )
            except Exception as err:
                cls.handle_error(detail=str(err))

        @cls.router.get(
            "/attendances/export-docx",
            status_code=status.HTTP_200_OK,
            dependencies=[Depends(require_roles([*PKL_REGISTRATION_ROLES, "siswa", "student"]))],
        )
        def export_pkl_attendance_docx(
            id_registration: str = Query(...),
            payload: dict = Depends(get_current_user_payload),
            db: Session = Depends(get_db),
        ):
            try:
                pdf_bytes, filename = _service.export_attendance_pdf(db, id_registration, payload)
                return Response(
                    content=pdf_bytes,
                    media_type="application/pdf",
                    headers={
                        "Content-Disposition": f'attachment; filename="{filename}"'
                    },
                )
            except ValueError as ve:
                cls.handle_error(detail=str(ve), status_code=status.HTTP_400_BAD_REQUEST)
            except Exception as err:
                cls.handle_error(detail=str(err))

        @cls.router.get(
            "/attendances/export-pdf",
            status_code=status.HTTP_200_OK,
            dependencies=[Depends(require_roles([*PKL_REGISTRATION_ROLES, "siswa", "student"]))],
        )
        def export_pkl_attendance_pdf(
            id_registration: str = Query(...),
            payload: dict = Depends(get_current_user_payload),
            db: Session = Depends(get_db),
        ):
            try:
                pdf_bytes, filename = _service.export_attendance_pdf(db, id_registration, payload)
                return Response(
                    content=pdf_bytes,
                    media_type="application/pdf",
                    headers={
                        "Content-Disposition": f'attachment; filename="{filename}"'
                    },
                )
            except ValueError as ve:
                cls.handle_error(detail=str(ve), status_code=status.HTTP_400_BAD_REQUEST)
            except Exception as err:
                cls.handle_error(detail=str(err))

        @cls.router.get(
            "/attendances",
            status_code=status.HTTP_200_OK,
            dependencies=[Depends(require_roles([*PKL_REGISTRATION_ROLES, "siswa", "student"]))],
        )
        def get_pkl_attendance_sheet(
            id_registration: str = Query(...),
            payload: dict = Depends(get_current_user_payload),
            db: Session = Depends(get_db),
        ):
            try:
                data = _service.get_attendance_sheet(db, id_registration, payload)
                return cls.handle_success(
                    data=data,
                    message="Lembar presensi kehadiran peserta PKL berhasil dimuat",
                )
            except ValueError as ve:
                cls.handle_error(detail=str(ve), status_code=status.HTTP_400_BAD_REQUEST)
            except Exception as err:
                cls.handle_error(detail=str(err))

        @cls.router.post(
            "/attendances",
            status_code=status.HTTP_200_OK,
            dependencies=[Depends(require_roles([*PKL_REGISTRATION_ROLES, "siswa", "student"]))],
        )
        def save_pkl_attendance(
            data: SaveInternshipAttendanceDTO,
            payload: dict = Depends(get_current_user_payload),
            db: Session = Depends(get_db),
        ):
            try:
                sheet = _service.save_attendance(db, data, payload)
                return cls.handle_success(
                    data=sheet,
                    message="Presensi kehadiran peserta PKL berhasil disimpan",
                )
            except ValueError as ve:
                cls.handle_error(detail=str(ve), status_code=status.HTTP_400_BAD_REQUEST)
            except Exception as err:
                cls.handle_error(detail=str(err))

        @cls.router.post(
            "/attendances/confirm",
            status_code=status.HTTP_200_OK,
            dependencies=[Depends(require_roles(PKL_REGISTRATION_ROLES))],
        )
        def confirm_pkl_attendance(
            data: ConfirmInternshipAttendanceDTO,
            payload: dict = Depends(get_current_user_payload),
            db: Session = Depends(get_db),
        ):
            try:
                sheet = _service.confirm_attendance(db, data, payload)
                return cls.handle_success(
                    data=sheet,
                    message="Paraf dan konfirmasi Pembimbing IDUKA berhasil disimpan",
                )
            except ValueError as ve:
                cls.handle_error(detail=str(ve), status_code=status.HTTP_400_BAD_REQUEST)
            except Exception as err:
                cls.handle_error(detail=str(err))

        @cls.router.post(
            "/attendances/footer-signature",
            status_code=status.HTTP_200_OK,
            dependencies=[Depends(require_roles(PKL_REGISTRATION_ROLES))],
        )
        def save_pkl_footer_signature(
            data: SaveFooterSignatureDTO,
            payload: dict = Depends(get_current_user_payload),
            db: Session = Depends(get_db),
        ):
            try:
                sheet = _service.save_footer_signature(db, data, payload)
                return cls.handle_success(
                    data=sheet,
                    message="Tanda tangan Pembimbing IDUKA berhasil disimpan",
                )
            except ValueError as ve:
                cls.handle_error(detail=str(ve), status_code=status.HTTP_400_BAD_REQUEST)
            except Exception as err:
                cls.handle_error(detail=str(err))

        @cls.router.put(
            "/workplace-location",
            status_code=status.HTTP_200_OK,
            dependencies=[Depends(require_roles(PKL_REGISTRATION_ROLES))],
        )
        def update_workplace_location(
            data: UpdateWorkplaceLocationDTO,
            payload: dict = Depends(get_current_user_payload),
            db: Session = Depends(get_db),
        ):
            try:
                updated = _service.update_workplace_location(db, data, payload)
                return cls.handle_success(
                    data=updated,
                    message="Koordinat & radius lokasi kerja IDUKA berhasil disimpan",
                )
            except ValueError as ve:
                cls.handle_error(detail=str(ve), status_code=status.HTTP_400_BAD_REQUEST)
            except Exception as err:
                cls.handle_error(detail=str(err))

        @cls.router.get(
            "/logbooks",
            status_code=status.HTTP_200_OK,
            dependencies=[Depends(require_roles([*PKL_REGISTRATION_ROLES, "siswa", "student"]))],
        )
        def get_logbooks(
            id_registration: str = Query(...),
            payload: dict = Depends(get_current_user_payload),
            db: Session = Depends(get_db),
        ):
            try:
                data = _service.get_logbook_list(db, id_registration, payload)
                return cls.handle_success(
                    data=data,
                    message="Riwayat logbook harian PKL berhasil dimuat",
                )
            except ValueError as ve:
                cls.handle_error(detail=str(ve), status_code=status.HTTP_400_BAD_REQUEST)
            except Exception as err:
                cls.handle_error(detail=str(err))

        @cls.router.get(
            "/logbooks/export-pdf",
            status_code=status.HTTP_200_OK,
            dependencies=[Depends(require_roles([*PKL_REGISTRATION_ROLES, "siswa", "student"]))],
        )
        def export_logbook_pdf(
            id_registration: str = Query(...),
            payload: dict = Depends(get_current_user_payload),
            db: Session = Depends(get_db),
        ):
            try:
                buf, filename = _service.export_logbook_pdf(db, id_registration, payload)
                return Response(
                    content=buf.getvalue(),
                    media_type="application/pdf",
                    headers={
                        "Content-Disposition": f'attachment; filename="{filename}"'
                    },
                )
            except PermissionError as pe:
                cls.handle_error(detail=str(pe), status_code=status.HTTP_403_FORBIDDEN)
            except ValueError as ve:
                cls.handle_error(detail=str(ve), status_code=status.HTTP_400_BAD_REQUEST)
            except Exception as err:
                cls.handle_error(detail=str(err))

        @cls.router.post(
            "/logbooks",
            status_code=status.HTTP_200_OK,
            dependencies=[Depends(require_roles([*PKL_REGISTRATION_ROLES, "siswa", "student"]))],
        )
        def create_logbook(
            data: CreateLogbookEntryDTO,
            payload: dict = Depends(get_current_user_payload),
            db: Session = Depends(get_db),
        ):
            try:
                res = _service.create_logbook_entry(db, data, payload)
                return cls.handle_success(
                    data=res,
                    message="Entri logbook harian berhasil disimpan",
                )
            except ValueError as ve:
                cls.handle_error(detail=str(ve), status_code=status.HTTP_400_BAD_REQUEST)
            except Exception as err:
                cls.handle_error(detail=str(err))

        @cls.router.patch(
            "/logbooks/{logbook_id}/description",
            status_code=status.HTTP_200_OK,
            dependencies=[Depends(require_roles([*PKL_REGISTRATION_ROLES, "siswa", "student"]))],
        )
        def update_logbook_description(
            logbook_id: str,
            data: UpdateLogbookDescriptionDTO,
            payload: dict = Depends(get_current_user_payload),
            db: Session = Depends(get_db),
        ):
            try:
                res = _service.update_logbook_description(db, logbook_id, data, payload)
                return cls.handle_success(
                    data=res,
                    message="Deskripsi kegiatan logbook berhasil diperbarui",
                )
            except ValueError as ve:
                cls.handle_error(detail=str(ve), status_code=status.HTTP_400_BAD_REQUEST)
            except Exception as err:
                cls.handle_error(detail=str(err))

        @cls.router.post(
            "/logbooks/check-attendance",
            status_code=status.HTTP_200_OK,
            dependencies=[Depends(require_roles([*PKL_REGISTRATION_ROLES, "siswa", "student"]))],
        )
        def check_logbook_attendance(
            data: LogbookAttendanceCheckDTO,
            payload: dict = Depends(get_current_user_payload),
            db: Session = Depends(get_db),
        ):
            try:
                res = _service.submit_logbook_attendance(db, data, payload)
                label = "Absen Masuk" if data.action.lower() == "checkin" else "Absen Pulang"
                return cls.handle_success(
                    data=res,
                    message=f"{label} logbook PKL berhasil diverifikasi dan disimpan",
                )
            except ValueError as ve:
                cls.handle_error(detail=str(ve), status_code=status.HTTP_400_BAD_REQUEST)
            except Exception as err:
                cls.handle_error(detail=str(err))

        @cls.router.get(
            "/me",
            status_code=status.HTTP_200_OK,
            dependencies=[Depends(require_roles(["pembimbing_iduka", "pembimbing_pkl"]))],
        )
        def get_my_pkl_profile(
            payload: dict = Depends(get_current_user_payload),
            db: Session = Depends(get_db),
        ):
            try:
                supervisor_id = payload.get("supervisor_id") or payload.get("sub")
                data = _service.get_by_id(db, supervisor_id)
                return cls.handle_success(
                    data=data,
                    message="Profil pembimbing PKL berhasil dimuat",
                )
            except ValueError as ve:
                cls.handle_error(detail=str(ve), status_code=status.HTTP_404_NOT_FOUND)
            except Exception as err:
                cls.handle_error(detail=str(err))

        @cls.router.put(
            "/me",
            status_code=status.HTTP_200_OK,
            dependencies=[Depends(require_roles(["pembimbing_iduka", "pembimbing_pkl"]))],
        )
        def update_my_pkl_profile(
            data: UpdateInternshipSupervisorDTO,
            payload: dict = Depends(get_current_user_payload),
            db: Session = Depends(get_db),
        ):
            try:
                supervisor_id = payload.get("supervisor_id") or payload.get("sub")
                record = _service.update(db, supervisor_id, data)
                return cls.handle_success(
                    data=record,
                    message="Profil pembimbing PKL berhasil diperbarui",
                )
            except ValueError as ve:
                cls.handle_error(detail=str(ve), status_code=status.HTTP_400_BAD_REQUEST)
            except Exception as err:
                cls.handle_error(detail=str(err))

        @cls.router.get(
            "/major-tp",
            status_code=status.HTTP_200_OK,
            dependencies=[Depends(require_roles([*KAPRODI_ROLES, *PKL_REGISTRATION_ROLES, "siswa", "student"]))],
        )
        def get_pkl_major_tp(
            id_major: str = Query(...),
            db: Session = Depends(get_db),
        ):
            try:
                data = _service.get_major_tp(db, id_major)
                return cls.handle_success(
                    data=data,
                    message="Data TP PKL jurusan berhasil dimuat",
                )
            except ValueError as ve:
                cls.handle_error(detail=str(ve), status_code=status.HTTP_400_BAD_REQUEST)
            except Exception as err:
                cls.handle_error(detail=str(err))

        @cls.router.post(
            "/major-tp",
            status_code=status.HTTP_200_OK,
            dependencies=[Depends(require_roles(KAPRODI_ROLES))],
        )
        def save_pkl_major_tp(
            data: SaveInternshipMajorTpDTO,
            payload: dict = Depends(get_current_user_payload),
            db: Session = Depends(get_db),
        ):
            try:
                result = _service.save_major_tp(db, data, payload)
                return cls.handle_success(
                    data=result,
                    message="TP PKL jurusan berhasil disimpan",
                )
            except ValueError as ve:
                cls.handle_error(detail=str(ve), status_code=status.HTTP_400_BAD_REQUEST)
            except Exception as err:
                cls.handle_error(detail=str(err))

        @cls.router.get(
            "/grades",
            status_code=status.HTTP_200_OK,
            dependencies=[Depends(require_roles(PKL_VIEW_ROLES))],
        )
        def get_pkl_grades(
            id_registration: str = Query(...),
            payload: dict = Depends(get_current_user_payload),
            db: Session = Depends(get_db),
        ):
            try:
                data = _service.get_grades(db, id_registration, payload)
                return cls.handle_success(
                    data=data,
                    message="Data penilaian PKL berhasil dimuat",
                )
            except ValueError as ve:
                cls.handle_error(detail=str(ve), status_code=status.HTTP_400_BAD_REQUEST)
            except Exception as err:
                cls.handle_error(detail=str(err))

        @cls.router.post(
            "/grades",
            status_code=status.HTTP_200_OK,
            dependencies=[Depends(require_roles(PKL_REGISTRATION_ROLES))],
        )
        def save_pkl_grades(
            data: SaveInternshipGradesDTO,
            payload: dict = Depends(get_current_user_payload),
            db: Session = Depends(get_db),
        ):
            try:
                result = _service.save_grades(db, data, payload)
                return cls.handle_success(
                    data=result,
                    message="Penilaian PKL berhasil disimpan",
                )
            except ValueError as ve:
                cls.handle_error(detail=str(ve), status_code=status.HTTP_400_BAD_REQUEST)
            except Exception as err:
                cls.handle_error(detail=str(err))

        @cls.router.get(
            "/grades/export-docx",
            status_code=status.HTTP_200_OK,
            dependencies=[Depends(require_roles(PKL_VIEW_ROLES))],
        )
        def export_pkl_grades_docx(
            id_registration: str = Query(...),
            payload: dict = Depends(get_current_user_payload),
            db: Session = Depends(get_db),
        ):
            try:
                buf = _service.export_grades_docx(db, id_registration, payload)
                return Response(
                    content=buf.getvalue(),
                    media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                    headers={
                        "Content-Disposition": f'attachment; filename="Daftar_Nilai_PKL_{id_registration[:8]}.docx"'
                    },
                )
            except ValueError as ve:
                cls.handle_error(detail=str(ve), status_code=status.HTTP_400_BAD_REQUEST)
            except Exception as err:
                cls.handle_error(detail=str(err))

        @cls.router.get(
            "/grades/export-rapor-docx",
            status_code=status.HTTP_200_OK,
            dependencies=[Depends(require_roles(PKL_VIEW_ROLES))],
        )
        def export_pkl_rapor_docx(
            id_registration: str = Query(...),
            payload: dict = Depends(get_current_user_payload),
            db: Session = Depends(get_db),
        ):
            try:
                buf = _service.export_rapor_pkl_docx(db, id_registration, payload)
                return Response(
                    content=buf.getvalue(),
                    media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                    headers={
                        "Content-Disposition": f'attachment; filename="Rapor_PKL_{id_registration[:8]}.docx"'
                    },
                )
            except ValueError as ve:
                cls.handle_error(detail=str(ve), status_code=status.HTTP_400_BAD_REQUEST)
            except Exception as err:
                cls.handle_error(detail=str(err))

        @cls.router.get(
            "/{supervisor_id}",
            status_code=status.HTTP_200_OK,
            dependencies=[Depends(require_roles(SUPERVISOR_MANAGER_ROLES))],
        )
        def get_by_id(supervisor_id: str, db: Session = Depends(get_db)):
            try:
                data = _service.get_by_id(db, supervisor_id)
                return cls.handle_success(
                    data=data,
                    message="Data pembimbing kerja praktik berhasil dimuat",
                )
            except ValueError as ve:
                cls.handle_error(detail=str(ve), status_code=status.HTTP_404_NOT_FOUND)
            except Exception as err:
                cls.handle_error(detail=str(err))

        @cls.router.post(
            "/",
            status_code=status.HTTP_201_CREATED,
            dependencies=[Depends(require_roles(SUPERVISOR_MANAGER_ROLES))],
        )
        def create_supervisor(
            data: CreateInternshipSupervisorDTO,
            db: Session = Depends(get_db),
        ):
            try:
                record = _service.create(db, data)
                return cls.handle_success(
                    data=record,
                    message="Akun pembimbing kerja praktik berhasil dibuat",
                    status_code=status.HTTP_201_CREATED,
                )
            except ValueError as ve:
                cls.handle_error(detail=str(ve), status_code=status.HTTP_400_BAD_REQUEST)
            except Exception as err:
                cls.handle_error(detail=str(err))

        @cls.router.put(
            "/{supervisor_id}",
            status_code=status.HTTP_200_OK,
            dependencies=[Depends(require_roles(SUPERVISOR_MANAGER_ROLES))],
        )
        def update_supervisor(
            supervisor_id: str,
            data: UpdateInternshipSupervisorDTO,
            db: Session = Depends(get_db),
        ):
            try:
                record = _service.update(db, supervisor_id, data)
                return cls.handle_success(
                    data=record,
                    message="Data pembimbing kerja praktik berhasil diperbarui",
                )
            except ValueError as ve:
                cls.handle_error(detail=str(ve), status_code=status.HTTP_400_BAD_REQUEST)
            except Exception as err:
                cls.handle_error(detail=str(err))

        @cls.router.delete(
            "/{supervisor_id}",
            status_code=status.HTTP_200_OK,
            dependencies=[Depends(require_roles(SUPERVISOR_MANAGER_ROLES))],
        )
        def delete_supervisor(supervisor_id: str, db: Session = Depends(get_db)):
            try:
                _service.delete(db, supervisor_id)
                return cls.handle_success(
                    data={"id": supervisor_id},
                    message="Data pembimbing kerja praktik berhasil dihapus",
                )
            except ValueError as ve:
                cls.handle_error(detail=str(ve), status_code=status.HTTP_404_NOT_FOUND)
            except Exception as err:
                cls.handle_error(detail=str(err))


InternshipSupervisorController.register_routes()
router = InternshipSupervisorController.get_router()
