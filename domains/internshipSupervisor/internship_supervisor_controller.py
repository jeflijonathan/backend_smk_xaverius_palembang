from typing import Optional
from fastapi import Depends, Query, status
from sqlalchemy.orm import Session
from config.database.db import get_db
from common.base.baseController import BaseController, PaginationParams
from domains.auth.auth_middleware import get_current_user_payload, require_roles
from domains.internshipSupervisor.internship_supervisor_service import InternshipSupervisorService
from domains.internshipSupervisor.dto.internship_supervisor_dto import (
    CreateInternshipRegistrationDTO,
    CreateInternshipSupervisorDTO,
    UpdateInternshipRegistrationDTO,
    UpdateInternshipSupervisorDTO,
)


_service = InternshipSupervisorService()
SUPERVISOR_MANAGER_ROLES = ["tu", "kurikulum", "waka_kurikulum", "admin", "superadmin"]
PKL_REGISTRATION_ROLES = [
    "tu",
    "kurikulum",
    "waka_kurikulum",
    "guru_pembimbing",
    "pembimbing_iduka",
    "pembimbing_pkl",
    "kesiswaan",
    "kepala_sekolah",
    "admin",
    "superadmin",
]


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
