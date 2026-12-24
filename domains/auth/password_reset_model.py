import uuid
from datetime import datetime
from sqlalchemy import Boolean, Column, DateTime, String
from config.database.db import Base, engine


def generate_uuid():
    return str(uuid.uuid4())


class PasswordResetTokenModel(Base):
    __tablename__ = "password_reset_tokens"

    id = Column(String(36), primary_key=True, default=generate_uuid, nullable=False)
    account_type = Column(String(30), nullable=False)  # employee | student | parent | pkl
    target_id = Column(String(36), nullable=False, index=True)
    email = Column(String(255), nullable=False, index=True)
    otp_code = Column(String(10), nullable=False)
    token = Column(String(255), nullable=False, unique=True, index=True)
    expires_at = Column(DateTime, nullable=False)
    is_used = Column(Boolean, default=False, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)


try:
    PasswordResetTokenModel.__table__.create(bind=engine, checkfirst=True)
except Exception:
    pass
