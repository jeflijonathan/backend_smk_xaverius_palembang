import uuid
from sqlalchemy import Column, String, Date, DateTime, Float, Text, Boolean, ForeignKey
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


class LetterTypeModel(Base, Timestamps):
    __tablename__ = "letter_types"

    id_letter_type = Column(
        String(36), primary_key=True, default=generate_uuid, nullable=False
    )
    id = synonym("id_letter_type")

    name = Column(String(100), unique=True, nullable=False)
    # Status kehadiran saat surat dikonfirmasi: IZIN atau SAKIT
    attendance_status = Column(String(20), default="IZIN", nullable=False)
    is_active = Column(Boolean, default=True, nullable=False)

    created_by = Column(String(36), nullable=True)
    created_by_name = Column(String(255), nullable=True)


class LeaveLetterModel(Base, Timestamps):
    __tablename__ = "leave_letters"

    id_leave_letter = Column(
        String(36), primary_key=True, default=generate_uuid, nullable=False
    )
    id = synonym("id_leave_letter")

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
    id_letter_type = Column(
        String(36),
        ForeignKey("letter_types.id_letter_type", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )

    submission_date = Column(Date, nullable=False, index=True)
    start_date = Column(Date, nullable=False, index=True)
    end_date = Column(Date, nullable=False, index=True)
    reason = Column(Text, nullable=False)

    proof_file_id = Column(String(36), nullable=True)
    proof_file_url = Column(String(500), nullable=True)

    # Status: Menunggu, Dikonfirmasi, Ditolak, Dibatalkan
    status = Column(String(30), default="Menunggu", nullable=False, index=True)
    rejection_reason = Column(Text, nullable=True)

    submitted_by = Column(String(36), nullable=True)
    submitted_by_name = Column(String(255), nullable=True)
    submitted_by_role = Column(String(50), nullable=True)

    verified_by = Column(String(36), nullable=True)
    verified_by_name = Column(String(255), nullable=True)
    verified_at = Column(DateTime, nullable=True)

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
    letter_type = relationship(
        "LetterTypeModel",
        foreign_keys=[id_letter_type],
    )


class CounselingFollowUpModel(Base, Timestamps):
    __tablename__ = "counseling_follow_ups"

    id = Column(String(36), primary_key=True, default=generate_uuid, nullable=False)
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
    attendance_pct = Column(Float, nullable=True)
    problem_note = Column(Text, nullable=False)
    action_plan = Column(Text, nullable=False)
    follow_up_status = Column(String(40), default="Perlu Penanganan", nullable=False)
    counselor_id = Column(String(36), nullable=True)
    counselor_name = Column(String(255), nullable=True)

    student = relationship("StudentModel", foreign_keys=[id_student])
    school_information = relationship("SchoolInformationModel", foreign_keys=[id_school_information])
