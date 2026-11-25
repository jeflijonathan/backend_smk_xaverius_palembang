import uuid
from sqlalchemy import Column, String, Boolean, ForeignKey, Text, Integer
from sqlalchemy.dialects.mysql import LONGTEXT
from sqlalchemy.orm import relationship, synonym
from config.database.db import Base
from common.consts.timestamps import Timestamps


def generate_uuid():
    return str(uuid.uuid4())


class CategoryScheduleTimeModel(Base, Timestamps):
    __tablename__ = "category_schedule_times"

    id_category_schendule_time = Column(
        String(36), primary_key=True, default=generate_uuid, nullable=False
    )
    id = synonym("id_category_schendule_time")

    name = Column(String(255), nullable=False)
    status = Column(Boolean, default=True, nullable=False)

    schedule_times = relationship(
        "ScheduleTimeModel",
        back_populates="category_schedule_time",
        cascade="all, delete-orphan",
    )


class ScheduleTimeModel(Base, Timestamps):
    __tablename__ = "schedule_times"

    id_schendule_time = Column(
        String(36), primary_key=True, default=generate_uuid, nullable=False
    )
    id = synonym("id_schendule_time")

    hari = Column(String(50), nullable=False)
    jam_awal = Column(String(10), nullable=False)
    jam_akhir = Column(String(10), nullable=False)
    id_category_schendule_time = Column(
        String(36),
        ForeignKey(
            "category_schedule_times.id_category_schendule_time", ondelete="CASCADE"
        ),
        nullable=False,
    )

    category_schedule_time = relationship(
        "CategoryScheduleTimeModel", back_populates="schedule_times"
    )
    schedules = relationship(
        "ScheduleModel",
        back_populates="schedule_time",
        cascade="all, delete-orphan",
    )


class ScheduleModel(Base, Timestamps):
    __tablename__ = "schedules"

    id_schendule = Column(
        String(36), primary_key=True, default=generate_uuid, nullable=False
    )
    id = synonym("id_schendule")

    id_category_subject = Column(
        String(36),
        ForeignKey("category_subjects.id_category_subject", ondelete="CASCADE"),
        nullable=False,
    )
    id_duty_teacher = Column(
        String(36),
        ForeignKey("employees.id", ondelete="SET NULL"),
        nullable=True,
    )
    id_class = Column(
        String(36),
        ForeignKey("classes.id_class", ondelete="CASCADE"),
        nullable=False,
    )
    id_schendule_time = Column(
        String(36),
        ForeignKey("schedule_times.id_schendule_time", ondelete="CASCADE"),
        nullable=False,
    )
    status = Column(Boolean, default=True, nullable=False)

    category_subject = relationship(
        "CategorySubjectModel", back_populates="schedules"
    )
    duty_teacher = relationship(
        "EmployeeModel", foreign_keys=[id_duty_teacher], back_populates="duty_schedules"
    )
    class_ = relationship("ClassModel", back_populates="schedules")
    schedule_time = relationship("ScheduleTimeModel", back_populates="schedules")


class SchoolRosterModel(Base, Timestamps):
    __tablename__ = "school_rosters"

    id_school_roster = Column(
        String(36), primary_key=True, default=generate_uuid, nullable=False
    )
    id = synonym("id_school_roster")

    id_school_information = Column(
        String(36),
        ForeignKey("school_informations.id_school_information", ondelete="CASCADE"),
        nullable=False,
        unique=True,
    )
    schedules = Column(Text().with_variant(LONGTEXT, "mysql"), nullable=False)
    is_synced = Column(Boolean, default=True, nullable=False)

    school_information = relationship(
        "SchoolInformationModel",
        foreign_keys=[id_school_information],
    )


class SchoolMatrixScheduleModel(Base, Timestamps):
    __tablename__ = "school_matrix_schedules"

    id_matrix_schedule = Column(
        String(36), primary_key=True, default=generate_uuid, nullable=False
    )
    id = synonym("id_matrix_schedule")

    id_school_information = Column(
        String(36),
        ForeignKey("school_informations.id_school_information", ondelete="CASCADE"),
        nullable=False,
        unique=True,
    )
    matrix_data = Column(Text().with_variant(LONGTEXT, "mysql"), nullable=False)
    teachers_data = Column(Text().with_variant(LONGTEXT, "mysql"), nullable=True)
    guru_piket_data = Column(Text().with_variant(LONGTEXT, "mysql"), nullable=True)
    classes_data = Column(Text().with_variant(LONGTEXT, "mysql"), nullable=True)
    approval_data = Column(Text().with_variant(LONGTEXT, "mysql"), nullable=True)
    is_synced = Column(Boolean, default=True, nullable=False)
    status = Column(Boolean, default=True, nullable=False)

    school_information = relationship(
        "SchoolInformationModel",
        foreign_keys=[id_school_information],
    )


class TeacherScheduleRequestModel(Base, Timestamps):
    __tablename__ = "teacher_schedule_requests"

    id_schedule_request = Column(
        String(36), primary_key=True, default=generate_uuid, nullable=False
    )
    id = synonym("id_schedule_request")

    id_school_information = Column(
        String(36),
        ForeignKey("school_informations.id_school_information", ondelete="CASCADE"),
        nullable=True,
    )
    teacher_code = Column(Integer, nullable=False)
    teacher_name = Column(String(255), nullable=False)
    subject_name = Column(String(255), nullable=False)
    preferred_slots = Column(Text, nullable=False)  # JSON string array
    status = Column(String(50), default="VALID", nullable=False)  # VALID / CONFLICT / PENDING
    status_text = Column(String(100), default="Tersedia & Bebas Bentrok", nullable=False)
    conflict_reason = Column(Text, nullable=True)
    notes = Column(Text, nullable=True)

    school_information = relationship(
        "SchoolInformationModel",
        foreign_keys=[id_school_information],
    )


class CategoryExtraModel(Base, Timestamps):
    __tablename__ = "category_extras"

    id_category_extra = Column(
        String(36), primary_key=True, default=generate_uuid, nullable=False
    )
    id = synonym("id_category_extra")

    name = Column(String(255), nullable=False)
    description = Column(Text, nullable=True)
    status = Column(Boolean, default=True, nullable=False)


class ScheduleClassExtraModel(Base, Timestamps):
    __tablename__ = "schedule_class_extras"

    id_schedule_class_extra = Column(
        String(36), primary_key=True, default=generate_uuid, nullable=False
    )
    id = synonym("id_schedule_class_extra")

    id_school_information = Column(
        String(36),
        ForeignKey("school_informations.id_school_information", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    row_id = Column(String(100), nullable=False)
    day = Column(String(50), nullable=False)
    jp = Column(String(50), nullable=True)
    time_range = Column(String(50), nullable=True)
    class_name = Column(String(100), nullable=False)
    id_class = Column(
        String(36),
        ForeignKey("classes.id_class", ondelete="SET NULL"),
        nullable=True,
    )
    extra_name = Column(String(255), nullable=False)
    id_category_extra = Column(
        String(36),
        ForeignKey("category_extras.id_category_extra", ondelete="SET NULL"),
        nullable=True,
    )
    status = Column(Boolean, default=True, nullable=False)

    school_information = relationship(
        "SchoolInformationModel",
        foreign_keys=[id_school_information],
    )
    class_ = relationship(
        "ClassModel",
        foreign_keys=[id_class],
    )
    category_extra = relationship(
        "CategoryExtraModel",
        foreign_keys=[id_category_extra],
    )





