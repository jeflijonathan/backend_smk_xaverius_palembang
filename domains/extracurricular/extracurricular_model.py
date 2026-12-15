import uuid
from datetime import datetime
from sqlalchemy import (
    Boolean,
    Column,
    String,
    Integer,
    Text,
    Date,
    DateTime,
    ForeignKey,
    UniqueConstraint,
)
from sqlalchemy.orm import relationship, synonym
from config.database.db import Base, engine
from common.consts.timestamps import Timestamps


def generate_uuid():
    return str(uuid.uuid4())


class ExtracurricularModel(Base, Timestamps):
    __tablename__ = "extracurriculars"

    id_extracurricular = Column(
        String(36), primary_key=True, default=generate_uuid, nullable=False
    )
    id = synonym("id_extracurricular")

    nama_ekstra = Column(String(255), nullable=False)
    id_category_extra = Column(
        String(36),
        ForeignKey("category_extras.id_category_extra", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    id_school_information = Column(
        String(36),
        ForeignKey("school_informations.id_school_information", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    semester = Column(String(20), nullable=False, default="ganjil")  # ganjil | genap
    kuota = Column(Integer, nullable=True)  # null = tidak dibatasi
    deskripsi = Column(Text, nullable=True)
    status = Column(String(20), nullable=False, default="aktif")  # aktif | nonaktif

    category_extra = relationship("CategoryExtraModel", foreign_keys=[id_category_extra])
    school_information = relationship(
        "SchoolInformationModel", foreign_keys=[id_school_information]
    )
    coaches = relationship(
        "ExtracurricularCoachModel",
        back_populates="extracurricular",
        cascade="all, delete-orphan",
    )
    participants = relationship(
        "ExtracurricularParticipantModel",
        back_populates="extracurricular",
        cascade="all, delete-orphan",
    )
    learning_objectives = relationship(
        "ExtracurricularTpModel",
        back_populates="extracurricular",
        cascade="all, delete-orphan",
    )


class ExtracurricularCoachModel(Base, Timestamps):
    __tablename__ = "extracurricular_coaches"
    __table_args__ = (
        UniqueConstraint(
            "id_extracurricular",
            "id_employee",
            name="uq_extracurricular_coach",
        ),
    )

    id = Column(String(36), primary_key=True, default=generate_uuid, nullable=False)
    id_extracurricular = Column(
        String(36),
        ForeignKey("extracurriculars.id_extracurricular", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    id_employee = Column(
        String(36),
        ForeignKey("employees.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    extracurricular = relationship("ExtracurricularModel", back_populates="coaches")
    employee = relationship("EmployeeModel", foreign_keys=[id_employee])


class ExtracurricularParticipantModel(Base, Timestamps):
    __tablename__ = "extracurricular_participants"
    __table_args__ = (
        UniqueConstraint(
            "id_extracurricular",
            "id_student",
            name="uq_extracurricular_participant",
        ),
    )

    id = Column(String(36), primary_key=True, default=generate_uuid, nullable=False)
    id_extracurricular = Column(
        String(36),
        ForeignKey("extracurriculars.id_extracurricular", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    id_student = Column(
        String(36),
        ForeignKey("students.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    didaftarkan_oleh = Column(
        String(30), nullable=False, default="siswa"
    )  # siswa | guru | waka_kurikulum
    status = Column(String(20), nullable=False, default="aktif")  # aktif | keluar
    tanggal_daftar = Column(DateTime, nullable=False, default=datetime.utcnow)
    tanggal_keluar = Column(DateTime, nullable=True)

    extracurricular = relationship(
        "ExtracurricularModel", back_populates="participants"
    )
    student = relationship("StudentModel", foreign_keys=[id_student])
    grades = relationship(
        "ExtracurricularGradeModel",
        back_populates="participant",
        cascade="all, delete-orphan",
    )


class ExtracurricularTpModel(Base, Timestamps):
    __tablename__ = "extracurricular_tps"

    id = Column(String(36), primary_key=True, default=generate_uuid, nullable=False)
    id_extracurricular = Column(
        String(36),
        ForeignKey("extracurriculars.id_extracurricular", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    deskripsi_tp = Column(Text, nullable=False)

    extracurricular = relationship(
        "ExtracurricularModel", back_populates="learning_objectives"
    )


class ExtracurricularGradeModel(Base, Timestamps):
    __tablename__ = "extracurricular_grades"
    __table_args__ = (
        UniqueConstraint("id_participant", name="uq_extracurricular_grade_participant"),
    )

    id = Column(String(36), primary_key=True, default=generate_uuid, nullable=False)
    id_participant = Column(
        String(36),
        ForeignKey("extracurricular_participants.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    id_tp = Column(
        String(36),
        ForeignKey("extracurricular_tps.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    predikat = Column(
        String(30), nullable=False
    )  # amat_baik | baik | cukup_baik
    deskripsi = Column(Text, nullable=False)
    diinput_oleh = Column(
        String(36),
        ForeignKey("employees.id", ondelete="SET NULL"),
        nullable=True,
    )

    participant = relationship(
        "ExtracurricularParticipantModel", back_populates="grades"
    )
    tp = relationship("ExtracurricularTpModel", foreign_keys=[id_tp])
    inputter = relationship("EmployeeModel", foreign_keys=[diinput_oleh])


class ExtracurricularAttendanceModel(Base, Timestamps):
    __tablename__ = "extracurricular_attendances"
    __table_args__ = (
        UniqueConstraint(
            "id_extracurricular",
            "id_student",
            "meeting_date",
            name="uq_ekstra_att_student_date",
        ),
    )

    id_attendance = Column(String(36), primary_key=True, default=generate_uuid, nullable=False)
    id = synonym("id_attendance")

    id_extracurricular = Column(
        String(36),
        ForeignKey("extracurriculars.id_extracurricular", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    id_student = Column(
        String(36),
        ForeignKey("students.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    id_school_information = Column(
        String(36),
        ForeignKey("school_informations.id_school_information", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    meeting_number = Column(Integer, nullable=False, default=1)
    meeting_date = Column(Date, nullable=False, index=True)
    day = Column(String(30), nullable=True)
    time_range = Column(String(50), nullable=True)
    status = Column(String(20), nullable=False, default="HADIR")  # HADIR | SAKIT | IZIN | ALPA
    notes = Column(Text, nullable=True)
    verification_method = Column(String(40), nullable=True, default="MANUAL")
    verified_by = Column(String(100), nullable=True)

    student = relationship("StudentModel", foreign_keys=[id_student])


class ExtracurricularAttendanceSessionModel(Base, Timestamps):
    __tablename__ = "extracurricular_attendance_sessions"
    __table_args__ = (
        UniqueConstraint(
            "id_extracurricular",
            "meeting_date",
            name="uq_ekstra_att_session_date",
        ),
    )

    id_session = Column(String(36), primary_key=True, default=generate_uuid, nullable=False)
    id = synonym("id_session")

    id_extracurricular = Column(
        String(36),
        ForeignKey("extracurriculars.id_extracurricular", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    meeting_date = Column(Date, nullable=False, index=True)
    meeting_number = Column(Integer, nullable=False, default=1)
    is_open = Column(Boolean, nullable=False, default=False)
    close_at = Column(DateTime, nullable=True)
    agenda = Column(Text, nullable=True)
    updated_by = Column(String(100), nullable=True)


try:
    ExtracurricularAttendanceModel.__table__.create(bind=engine, checkfirst=True)
    ExtracurricularAttendanceSessionModel.__table__.create(bind=engine, checkfirst=True)
    from sqlalchemy import text as _sa_text
    with engine.begin() as _conn:
        _conn.execute(_sa_text("ALTER TABLE extracurricular_attendance_sessions ADD COLUMN agenda TEXT NULL"))
except Exception:
    pass
