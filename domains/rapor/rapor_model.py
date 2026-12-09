import uuid
from sqlalchemy import Column, String, Text, ForeignKey, UniqueConstraint
from sqlalchemy.orm import relationship
from config.database.db import Base, engine
from common.consts.timestamps import Timestamps


def generate_uuid():
    return str(uuid.uuid4())


class RaporDecisionModel(Base, Timestamps):
    __tablename__ = "rapor_decisions"
    __table_args__ = (
        UniqueConstraint(
            "id_school_information",
            "id_student",
            "semester",
            name="uq_rapor_decision_student_sem",
        ),
    )

    id = Column(String(36), primary_key=True, default=generate_uuid, nullable=False)
    id_school_information = Column(
        String(36),
        ForeignKey("school_informations.id_school_information", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    id_class = Column(
        String(36),
        ForeignKey("classes.id_class", ondelete="SET NULL"),
        nullable=True,
    )
    id_student = Column(
        String(36),
        ForeignKey("students.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    semester = Column(String(20), nullable=False, default="ganjil")
    keputusan_manual = Column(String(100), nullable=True)  # Lulus | Tidak Lulus | Naik Kelas | Tinggal Kelas
    catatan_wali_kelas = Column(Text, nullable=True)
    google_drive_url = Column(Text, nullable=True)
    drive_notes = Column(Text, nullable=True)
    updated_by = Column(String(255), nullable=True)

    student = relationship("StudentModel", foreign_keys=[id_student])
    school_information = relationship("SchoolInformationModel", foreign_keys=[id_school_information])


try:
    RaporDecisionModel.__table__.create(bind=engine, checkfirst=True)
except Exception:
    pass
