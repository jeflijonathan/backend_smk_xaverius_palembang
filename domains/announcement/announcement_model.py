import uuid
from typing import Optional
from sqlalchemy import Column, String, ForeignKey, Text, Integer, UniqueConstraint
from sqlalchemy.orm import relationship
from config.database.db import Base, engine
from common.consts.timestamps import Timestamps


def generate_uuid():
    return str(uuid.uuid4())


class AnnouncementUserLogModel(Base, Timestamps):
    __tablename__ = "announcement_user_logs"
    
    id_log = Column(String(36), primary_key=True, default=generate_uuid, nullable=False)
    id_announcement = Column(String(36), ForeignKey("announcement.id_announcement", ondelete="CASCADE"), nullable=False)
    id_user = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    action = Column(String(50), nullable=False) # e.g. "created", "updated"
    
    # Relationships
    announcement = relationship("AnnouncementModel", back_populates="user_logs")
    user = relationship("UserModel")

    @property
    def user_name(self) -> Optional[str]:
        if self.user:
            return self.user.full_name or self.user.username
        return None

    @property
    def identifier(self) -> Optional[str]:
        if self.user:
            emp = getattr(self.user, "employee_profile", None)
            if emp and emp.niy:
                return emp.niy
            std = getattr(self.user, "student_profile", None)
            if std and std.nis:
                return std.nis
            return self.user.username
        return None

    @property
    def profile_url(self) -> Optional[str]:
        if self.user:
            emp = getattr(self.user, "employee_profile", None)
            if emp and emp.profile_url:
                return emp.profile_url
            std = getattr(self.user, "student_profile", None)
            if std and std.profile_url:
                return std.profile_url
        return None


class AnnouncementModel(Base, Timestamps):
    __tablename__ = "announcement"

    id_announcement = Column(String(36), primary_key=True, default=generate_uuid, nullable=False)
    title = Column(String(255), nullable=False)
    description = Column(Text, nullable=True)
    url_drive = Column(Text, nullable=True)
    status = Column(Integer, default=0, nullable=False)  # 0=Draft, 1=Published, 2=Archived

    user_logs = relationship("AnnouncementUserLogModel", back_populates="announcement", cascade="all, delete-orphan")


class UserNotificationReadModel(Base, Timestamps):
    __tablename__ = "user_notification_reads"
    __table_args__ = (
        UniqueConstraint("user_id", "notification_key", name="uq_user_notif_read"),
    )

    id = Column(String(36), primary_key=True, default=generate_uuid, nullable=False)
    user_id = Column(
        String(36),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    notification_key = Column(String(120), nullable=False, index=True)


try:
    UserNotificationReadModel.__table__.create(bind=engine, checkfirst=True)
except Exception:
    pass
