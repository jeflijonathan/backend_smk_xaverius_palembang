from fastapi import Depends, status
from sqlalchemy.orm import Session
from config.database.db import get_db
from common.base.baseController import BaseController, PaginationParams
from domains.auth.auth_middleware import require_roles
from domains.internshipSupervisor.internship_supervisor_service import InternshipSupervisorService
from domains.internshipSupervisor.dto.internship_supervisor_dto import (
    CreateInternshipSupervisorDTO,
    UpdateInternshipSupervisorDTO,
)


_service = InternshipSupervisorService()
SUPERVISOR_MANAGER_ROLES = ["tu", "kurikulum", "waka_kurikulum", "admin", "superadmin"]


class InternshipSupervisorController(
    BaseController,
    prefix="/internship-supervisors",
    tags=["Internship Supervisors"],
):
    @classmethod
    def register_routes(cls):
        cls.router.dependencies.append(Depends(require_roles(SUPERVISOR_MANAGER_ROLES)))

        @cls.router.get("/", status_code=status.HTTP_200_OK)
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

        @cls.router.get("/{supervisor_id}", status_code=status.HTTP_200_OK)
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

        @cls.router.post("/", status_code=status.HTTP_201_CREATED)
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

        @cls.router.put("/{supervisor_id}", status_code=status.HTTP_200_OK)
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

        @cls.router.delete("/{supervisor_id}", status_code=status.HTTP_200_OK)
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
