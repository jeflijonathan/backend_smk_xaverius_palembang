from typing import List
from fastapi import Depends, status
from pydantic import BaseModel
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError
from config.database.db import get_db
from common.base.baseController import BaseController, PaginationParams
from domains.auth.auth_middleware import get_current_user_payload
from domains.announcement.announcement_model import UserNotificationReadModel
from domains.announcement.announcement_service import AnnouncementService
from domains.announcement.dto.announcement_dto import (
    AnnouncementCreateDTO,
    AnnouncementUpdateDTO,
)


class MarkNotificationsReadDTO(BaseModel):
    notification_keys: List[str]


def _friendly_db_error(error: IntegrityError) -> str:
    """Convert raw DB errors to user-friendly messages."""
    msg = str(error.orig) if error.orig else str(error)
    if "foreign key constraint fails" in msg.lower() or "1452" in msg:
        if "id_user" in msg:
            return "User yang dipilih tidak ditemukan di database."
        return "Data referensi tidak ditemukan di database."
    if "duplicate entry" in msg.lower() or "1062" in msg:
        return "Data sudah ada, tidak boleh duplikat."
    return "Terjadi kesalahan pada database. Silakan coba lagi."


class AnnouncementController(
    BaseController, prefix="/announcement", tags=["Announcement"]
):
    _service = AnnouncementService()

    @classmethod
    def register_routes(cls):
        @cls.router.get("/", status_code=status.HTTP_200_OK)
        def get_all(pagination: PaginationParams = Depends(PaginationParams), db: Session = Depends(get_db)):
            try:
                paginator_dict = pagination.to_dict()
                records = cls._service.get_all(db, paginator=paginator_dict)
                total_data = cls._service.count_all(db)
                return cls.handle_paginated_success(
                    data=records,
                    total_data=total_data,
                    page=pagination.page,
                    limit=pagination.limit,
                    message="Announcement retrieved successfully",
                )
            except Exception as error:
                print(f"DEBUG ERROR ANNOUNCEMENT: {str(error)}")
                import traceback
                traceback.print_exc()
                cls.handle_error(detail=f"Error asli: {str(error)}")

        @cls.router.get("/notifications/read", status_code=status.HTTP_200_OK)
        def get_read_notifications(
            user_payload: dict = Depends(get_current_user_payload),
            db: Session = Depends(get_db),
        ):
            try:
                UserNotificationReadModel.__table__.create(bind=db.get_bind(), checkfirst=True)
                user_id = user_payload.get("sub")
                rows = (
                    db.query(UserNotificationReadModel.notification_key)
                    .filter(UserNotificationReadModel.user_id == user_id)
                    .all()
                )
                return cls.handle_success(
                    data={"read_keys": [r[0] for r in rows]},
                    message="Read notification keys retrieved successfully",
                )
            except Exception as error:
                cls.handle_error(detail=str(error))

        @cls.router.post("/notifications/read", status_code=status.HTTP_200_OK)
        def mark_notifications_read(
            payload: MarkNotificationsReadDTO,
            user_payload: dict = Depends(get_current_user_payload),
            db: Session = Depends(get_db),
        ):
            try:
                UserNotificationReadModel.__table__.create(bind=db.get_bind(), checkfirst=True)
                user_id = user_payload.get("sub")
                keys = [str(k).strip() for k in (payload.notification_keys or []) if str(k).strip()]
                if keys:
                    existing = {
                        r[0]
                        for r in db.query(UserNotificationReadModel.notification_key)
                        .filter(
                            UserNotificationReadModel.user_id == user_id,
                            UserNotificationReadModel.notification_key.in_(keys),
                        )
                        .all()
                    }
                    for key in keys:
                        if key not in existing:
                            db.add(UserNotificationReadModel(user_id=user_id, notification_key=key))
                            existing.add(key)
                    db.commit()

                all_rows = (
                    db.query(UserNotificationReadModel.notification_key)
                    .filter(UserNotificationReadModel.user_id == user_id)
                    .all()
                )
                return cls.handle_success(
                    data={"read_keys": [r[0] for r in all_rows]},
                    message="Notifications marked as read",
                )
            except Exception as error:
                db.rollback()
                cls.handle_error(detail=str(error))

        @cls.router.get("/{id_announcement}", status_code=status.HTTP_200_OK)
        def get_by_id(id_announcement: str, db: Session = Depends(get_db)):
            try:
                record = cls._service.get_by_id(db, id_announcement)
                if not record:
                    cls.handle_error(
                        detail=f"Pengumuman dengan id {id_announcement} tidak ditemukan.",
                        status_code=status.HTTP_404_NOT_FOUND,
                    )
                return cls.handle_success(
                    data=record, message="Announcement retrieved successfully"
                )
            except Exception as error:
                cls.handle_error(detail="Gagal mengambil detail pengumuman.")

        @cls.router.post("/", status_code=status.HTTP_201_CREATED)
        def create(data: AnnouncementCreateDTO, db: Session = Depends(get_db)):
            try:
                record = cls._service.create(db, data)
                return cls.handle_success(
                    data=record,
                    message="Pengumuman berhasil dibuat.",
                    status_code=status.HTTP_201_CREATED,
                )
            except ValueError as error:
                cls.handle_error(detail=str(error), status_code=status.HTTP_400_BAD_REQUEST)
            except IntegrityError as error:
                db.rollback()
                cls.handle_error(
                    detail=_friendly_db_error(error),
                    status_code=status.HTTP_400_BAD_REQUEST,
                )
            except Exception as error:
                cls.handle_error(detail="Gagal membuat pengumuman. Silakan coba lagi.")

        @cls.router.patch("/{id_announcement}", status_code=status.HTTP_200_OK)
        def update(
            id_announcement: str,
            data: AnnouncementUpdateDTO,
            db: Session = Depends(get_db),
        ):
            try:
                record = cls._service.update(db, id_announcement, data)
                if not record:
                    cls.handle_error(
                        detail=f"Pengumuman dengan id {id_announcement} tidak ditemukan.",
                        status_code=status.HTTP_404_NOT_FOUND,
                    )
                return cls.handle_success(
                    data=record, message="Pengumuman berhasil diperbarui."
                )
            except ValueError as error:
                cls.handle_error(detail=str(error), status_code=status.HTTP_400_BAD_REQUEST)
            except IntegrityError as error:
                db.rollback()
                cls.handle_error(
                    detail=_friendly_db_error(error),
                    status_code=status.HTTP_400_BAD_REQUEST,
                )
            except Exception as error:
                cls.handle_error(detail="Gagal memperbarui pengumuman. Silakan coba lagi.")

        @cls.router.delete("/{id_announcement}", status_code=status.HTTP_200_OK)
        def delete(id_announcement: str, db: Session = Depends(get_db)):
            try:
                record = cls._service.delete(db, id_announcement)
                if not record:
                    cls.handle_error(
                        detail=f"Pengumuman dengan id {id_announcement} tidak ditemukan.",
                        status_code=status.HTTP_404_NOT_FOUND,
                    )
                return cls.handle_success(
                    data=record, message="Pengumuman berhasil dihapus."
                )
            except Exception as error:
                cls.handle_error(detail="Gagal menghapus pengumuman. Silakan coba lagi.")


AnnouncementController.register_routes()
router = AnnouncementController.get_router()

