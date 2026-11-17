from typing import Optional

from fastapi import Depends, Query, status
from sqlalchemy.orm import Session

from common.base.baseController import BaseController, PaginationParams
from config.database.db import get_db
from domains.teaching.dto.teaching_dto import (
    TeachingAssignmentCreate,
    TeachingAssignmentUpdate,
)
from domains.teaching.teaching_service import TeachingService


class TeachingStaffController(
    BaseController, prefix="/teaching-staff", tags=["Teaching Staff"]
):
    """Tabel pengajar: satu guru, maksimal 4 mapel, banyak kelas & periode."""

    _service = TeachingService()

    @classmethod
    def register_routes(cls):
        @cls.router.get("/", status_code=status.HTTP_200_OK)
        def get_all(
            pagination: PaginationParams = Depends(PaginationParams),
            periode: Optional[str] = Query(
                default=None, description="Filter periode, contoh 2025/2026"
            ),
            id_school_information: Optional[str] = Query(
                default=None, description="Filter berdasarkan id school information"
            ),
            db: Session = Depends(get_db),
        ):
            try:
                result = cls._service.get_all(
                    db,
                    page=pagination.page,
                    limit=pagination.limit,
                    periode=periode,
                    id_school_information=id_school_information,
                    search=pagination.value,
                    sort=pagination.sort,
                    order_by=pagination.order_by,
                )
                return cls.handle_paginated_success(
                    data=result["data"],
                    total_data=result["total_data"],
                    page=result["page"],
                    limit=result["limit"],
                    message="Teaching staff retrieved successfully",
                )
            except Exception as error:
                cls.handle_error(detail=str(error))

        @cls.router.get("/periods", status_code=status.HTTP_200_OK)
        def get_periods(db: Session = Depends(get_db)):
            try:
                return cls.handle_success(
                    data=cls._service.get_periods(db),
                    message="Teaching periods retrieved successfully",
                )
            except Exception as error:
                cls.handle_error(detail=str(error))

        @cls.router.post("/", status_code=status.HTTP_201_CREATED)
        def create(data: TeachingAssignmentCreate, db: Session = Depends(get_db)):
            try:
                record = cls._service.create(db, data)
                return cls.handle_success(
                    data=record,
                    message="Teaching assignment created successfully",
                    status_code=status.HTTP_201_CREATED,
                )
            except ValueError as error:
                cls.handle_error(
                    detail=str(error), status_code=status.HTTP_400_BAD_REQUEST
                )
            except Exception as error:
                cls.handle_error(detail=str(error))

        @cls.router.patch("/{id_class_room}", status_code=status.HTTP_200_OK)
        def update(
            id_class_room: str,
            data: TeachingAssignmentUpdate,
            db: Session = Depends(get_db),
        ):
            try:
                record = cls._service.update(db, id_class_room, data)
                if not record:
                    cls.handle_error(
                        detail=f"Teaching assignment with id {id_class_room} not found",
                        status_code=status.HTTP_404_NOT_FOUND,
                    )
                return cls.handle_success(
                    data=record, message="Teaching assignment updated successfully"
                )
            except ValueError as error:
                cls.handle_error(
                    detail=str(error), status_code=status.HTTP_400_BAD_REQUEST
                )
            except Exception as error:
                cls.handle_error(detail=str(error))

        @cls.router.delete("/{id_class_room}", status_code=status.HTTP_200_OK)
        def delete(id_class_room: str, db: Session = Depends(get_db)):
            try:
                record = cls._service.delete(db, id_class_room)
                if not record:
                    cls.handle_error(
                        detail=f"Teaching assignment with id {id_class_room} not found",
                        status_code=status.HTTP_404_NOT_FOUND,
                    )
                return cls.handle_success(
                    data=record, message="Teaching assignment deleted successfully"
                )
            except ValueError as error:
                cls.handle_error(
                    detail=str(error), status_code=status.HTTP_400_BAD_REQUEST
                )
            except Exception as error:
                cls.handle_error(detail=str(error))


TeachingStaffController.register_routes()
router = TeachingStaffController.get_router()
