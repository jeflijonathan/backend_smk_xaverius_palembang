from fastapi import Depends, status
from sqlalchemy.orm import Session
from config.database.db import get_db
from common.base.baseController import BaseController, PaginationParams
from domains.auth.auth_middleware import get_current_user_payload, require_roles
from domains.parent.parent_service import ParentService
from domains.parent.dto.parent_dto import CreateParentDTO, UpdateMyParentProfileDTO, UpdateParentDTO


_service = ParentService()
PARENT_MANAGER_ROLES = ["tu", "kurikulum", "admin", "superadmin"]


class ParentController(BaseController, prefix="/parents", tags=["Parents"]):
    @classmethod
    def register_routes(cls):
        @cls.router.get(
            "/",
            status_code=status.HTTP_200_OK,
            dependencies=[Depends(require_roles(PARENT_MANAGER_ROLES))],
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
                    message="Data akun orang tua berhasil dimuat",
                )
            except Exception as err:
                cls.handle_error(detail=str(err))

        @cls.router.get(
            "/me",
            status_code=status.HTTP_200_OK,
            dependencies=[Depends(require_roles(["orang_tua", "parent"]))],
        )
        def get_my_parent_profile(
            payload: dict = Depends(get_current_user_payload),
            db: Session = Depends(get_db),
        ):
            try:
                data = _service.get_my_profile(db, payload)
                return cls.handle_success(
                    data=data,
                    message="Profil orang tua berhasil dimuat",
                )
            except ValueError as ve:
                cls.handle_error(detail=str(ve), status_code=status.HTTP_404_NOT_FOUND)
            except Exception as err:
                cls.handle_error(detail=str(err))

        @cls.router.put(
            "/me",
            status_code=status.HTTP_200_OK,
            dependencies=[Depends(require_roles(["orang_tua", "parent"]))],
        )
        def update_my_parent_profile(
            data: UpdateMyParentProfileDTO,
            payload: dict = Depends(get_current_user_payload),
            db: Session = Depends(get_db),
        ):
            try:
                updated = _service.update_my_profile(db, payload, data)
                return cls.handle_success(
                    data=updated,
                    message="Profil orang tua berhasil diperbarui",
                )
            except ValueError as ve:
                cls.handle_error(detail=str(ve), status_code=status.HTTP_400_BAD_REQUEST)
            except Exception as err:
                cls.handle_error(detail=str(err))

        @cls.router.get(
            "/{parent_id}",
            status_code=status.HTTP_200_OK,
            dependencies=[Depends(require_roles(PARENT_MANAGER_ROLES))],
        )
        def get_by_id(parent_id: str, db: Session = Depends(get_db)):
            try:
                data = _service.get_by_id(db, parent_id)
                return cls.handle_success(data=data, message="Data orang tua berhasil dimuat")
            except ValueError as ve:
                cls.handle_error(detail=str(ve), status_code=status.HTTP_404_NOT_FOUND)
            except Exception as err:
                cls.handle_error(detail=str(err))

        @cls.router.post(
            "/",
            status_code=status.HTTP_201_CREATED,
            dependencies=[Depends(require_roles(PARENT_MANAGER_ROLES))],
        )
        def create_parent(data: CreateParentDTO, db: Session = Depends(get_db)):
            try:
                record = _service.create(db, data)
                return cls.handle_success(
                    data=record,
                    message="Akun orang tua berhasil dibuat",
                    status_code=status.HTTP_201_CREATED,
                )
            except ValueError as ve:
                cls.handle_error(detail=str(ve), status_code=status.HTTP_400_BAD_REQUEST)
            except Exception as err:
                cls.handle_error(detail=str(err))

        @cls.router.put(
            "/{parent_id}",
            status_code=status.HTTP_200_OK,
            dependencies=[Depends(require_roles(PARENT_MANAGER_ROLES))],
        )
        def update_parent(
            parent_id: str,
            data: UpdateParentDTO,
            db: Session = Depends(get_db),
        ):
            try:
                record = _service.update(db, parent_id, data)
                return cls.handle_success(
                    data=record, message="Akun orang tua berhasil diperbarui"
                )
            except ValueError as ve:
                cls.handle_error(detail=str(ve), status_code=status.HTTP_400_BAD_REQUEST)
            except Exception as err:
                cls.handle_error(detail=str(err))

        @cls.router.delete(
            "/{parent_id}",
            status_code=status.HTTP_200_OK,
            dependencies=[Depends(require_roles(PARENT_MANAGER_ROLES))],
        )
        def delete_parent(parent_id: str, db: Session = Depends(get_db)):
            try:
                _service.delete(db, parent_id)
                return cls.handle_success(
                    data={"id": parent_id}, message="Akun orang tua berhasil dihapus"
                )
            except ValueError as ve:
                cls.handle_error(detail=str(ve), status_code=status.HTTP_404_NOT_FOUND)
            except Exception as err:
                cls.handle_error(detail=str(err))


ParentController.register_routes()
router = ParentController.get_router()
