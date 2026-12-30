import uuid
from sqlalchemy import Column, String, Integer, Text, ForeignKey, text
from sqlalchemy.orm import relationship, synonym
from config.database.db import Base, engine
from common.consts.timestamps import Timestamps


def generate_uuid():
    return str(uuid.uuid4())


class EffectiveWeekModel(Base, Timestamps):
    __tablename__ = "effective_weeks"

    id_effective_week = Column(
        String(36), primary_key=True, default=generate_uuid, nullable=False
    )
    id = synonym("id_effective_week")

    id_subject = Column(
        String(36),
        ForeignKey("school_subjects.id_subject", ondelete="CASCADE"),
        nullable=False,
    )
    id_school_information = Column(
        String(36),
        ForeignKey("school_informations.id_school_information", ondelete="CASCADE"),
        nullable=True,
    )
    id_major = Column(
        String(36),
        ForeignKey("majors.id_major", ondelete="SET NULL"),
        nullable=True,
    )
    id_majors = Column(Text, nullable=True)
    kelas = Column(String(20), nullable=True)
    Alokasi_Intrakurikuler = Column(Integer, default=0, nullable=False)
    Alokasi_Kokurikuler = Column(Integer, default=0, nullable=False)

    subject = relationship(
        "SchoolSubjectModel", back_populates="effective_weeks"
    )
    major = relationship(
        "MajorModel", foreign_keys=[id_major]
    )
    school_information = relationship(
        "SchoolInformationModel",
        foreign_keys=[id_school_information],
    )


try:
    with engine.connect() as conn:
        cols = [r[0] for r in conn.execute(text("SHOW COLUMNS FROM effective_weeks"))]
        if "kelas" not in cols:
            conn.execute(text("ALTER TABLE effective_weeks ADD COLUMN kelas VARCHAR(20) NULL"))
            conn.commit()
except Exception:
    pass
