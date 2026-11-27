import uuid
from sqlalchemy import Column, String, Date, Text, ForeignKey
from sqlalchemy.orm import relationship, synonym
from config.database.db import Base
from common.consts.timestamps import Timestamps


def generate_uuid():
    return str(uuid.uuid4())


class DailyStudentAttendanceModel(Base, Timestamps):
    __tablename__ = "daily_student_attendances"

    id_daily_attendance = Column(
        String(36), primary_key=True, default=generate_uuid, nullable=False
    )
    id = synonym("id_daily_attendance")

    id_school_information = Column(
        String(36),
        ForeignKey("school_informations.id_school_information", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    id_class = Column(
        String(36),
        ForeignKey("classes.id_class", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    id_student = Column(
        String(36),
        ForeignKey("students.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    date = Column(Date, nullable=False, index=True)
    day = Column(String(20), nullable=False)
    semester = Column(String(50), nullable=True)

    # Status harian buku induk: HADIR, SAKIT, IZIN, ALPA
    status = Column(String(20), default="HADIR", nullable=False)
    notes = Column(Text, nullable=True)

    recorded_by = Column(String(36), nullable=True)
    recorded_by_name = Column(String(255), nullable=True)
    updated_by = Column(String(36), nullable=True)
    updated_by_name = Column(String(255), nullable=True)

    school_information = relationship(
        "SchoolInformationModel",
        foreign_keys=[id_school_information],
    )
    class_ = relationship(
        "ClassModel",
        foreign_keys=[id_class],
    )
    student = relationship(
        "StudentModel",
        foreign_keys=[id_student],
    )
