import uuid
from sqlalchemy import Column, String, Date, Text, ForeignKey, Boolean, Float, Integer
from sqlalchemy.orm import relationship, synonym
from config.database.db import Base
from common.consts.timestamps import Timestamps


def generate_uuid():
    return str(uuid.uuid4())


class StudentAttendanceModel(Base, Timestamps):
    __tablename__ = "student_attendances"

    id_student_attendance = Column(
        String(36), primary_key=True, default=generate_uuid, nullable=False
    )
    id = synonym("id_student_attendance")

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
    id_teacher = Column(
        String(36),
        ForeignKey("employees.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    teacher_name = Column(String(255), nullable=True)
    subject_name = Column(String(255), nullable=True)

    date = Column(Date, nullable=False, index=True)
    day = Column(String(20), nullable=False)
    jp = Column(String(50), nullable=True)
    time_range = Column(String(50), nullable=True)

    # Status: HADIR, IZIN, SAKIT, ALPA
    status = Column(String(20), default="HADIR", nullable=False)
    notes = Column(Text, nullable=True)

    # Relationships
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
    teacher = relationship(
        "EmployeeModel",
        foreign_keys=[id_teacher],
    )


class AttendanceSettingModel(Base, Timestamps):
    __tablename__ = "attendance_settings"

    id_setting = Column(
        String(36), primary_key=True, default=generate_uuid, nullable=False
    )
    id = synonym("id_setting")

    user_id = Column(
        String(36),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
        index=True,
    )
    use_face_verification = Column(Boolean, default=True, nullable=False)
    use_geolocation = Column(Boolean, default=True, nullable=False)
    school_latitude = Column(Float, nullable=True)
    school_longitude = Column(Float, nullable=True)
    max_radius_meters = Column(Integer, default=200, nullable=False)


class AttendanceSessionModel(Base, Timestamps):
    __tablename__ = "attendance_sessions"

    id_attendance_session = Column(
        String(36), primary_key=True, default=generate_uuid, nullable=False
    )
    id = synonym("id_attendance_session")

    id_school_information = Column(String(36), nullable=False, index=True)
    id_class = Column(String(36), nullable=False, index=True)
    date = Column(Date, nullable=False, index=True)
    jp = Column(String(50), nullable=True)
    subject_name = Column(String(255), nullable=True)

    # Status: BELUM_DIBUKA, DIBUKA, DITUTUP
    status = Column(String(30), default="BELUM_DIBUKA", nullable=False)
    session_token = Column(String(100), nullable=True)
    opened_by = Column(String(36), nullable=True)
    teaching_agenda = Column(Text, nullable=True)
