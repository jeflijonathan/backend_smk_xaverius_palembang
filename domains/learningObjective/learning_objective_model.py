import uuid
from sqlalchemy import Column, String, Boolean, Float, ForeignKey, Date, Text, DECIMAL, Integer, text
from sqlalchemy.orm import relationship
from config.database.db import Base, engine
from common.consts.timestamps import Timestamps


def generate_uuid():
    return str(uuid.uuid4())


class LearningObjectiveModel(Base, Timestamps):
    __tablename__ = "tujuan_pembelajaran"

    id = Column(String(36), primary_key=True, default=generate_uuid, nullable=False)
    name = Column(String(255), nullable=False)
    category = Column(String(30), default="FORMATIF", nullable=False)  # FORMATIF | SUMATIF_LM | SUMATIF_AS
    lingkup_materi = Column(String(120), nullable=True)

    id_mapel = Column(
        String(36),
        ForeignKey("school_subjects.id_subject", ondelete="CASCADE"),
        nullable=False,
    )
    id_class = Column(
        String(36),
        ForeignKey("classes.id_class", ondelete="SET NULL"),
        nullable=True,
    )
    id_guru = Column(
        String(36),
        ForeignKey("employees.id", ondelete="CASCADE"),
        nullable=False,
    )
    id_school_information = Column(
        String(36),
        ForeignKey("school_informations.id_school_information", ondelete="CASCADE"),
        nullable=False,
    )
    has_sub_assessment = Column(Boolean, default=False, nullable=False)
    is_optional = Column(Boolean, default=False, nullable=False)
    sort_order = Column(Integer, default=0, nullable=False)
    status = Column(Boolean, default=True, nullable=False)

    mapel = relationship("SchoolSubjectModel", foreign_keys=[id_mapel])
    kelas = relationship("ClassModel", foreign_keys=[id_class])
    guru = relationship("EmployeeModel", foreign_keys=[id_guru])
    school_information = relationship("SchoolInformationModel", foreign_keys=[id_school_information])
    sub_objectives = relationship(
        "SubLearningObjectiveModel",
        back_populates="learning_objective",
        cascade="all, delete-orphan",
        order_by="SubLearningObjectiveModel.sort_order.asc(), SubLearningObjectiveModel.created_at.asc()",
    )


class SubLearningObjectiveModel(Base, Timestamps):
    __tablename__ = "sub_tujuan_pembelajaran"

    id = Column(String(36), primary_key=True, default=generate_uuid, nullable=False)
    id_tp = Column(
        String(36),
        ForeignKey("tujuan_pembelajaran.id", ondelete="CASCADE"),
        nullable=False,
    )
    parent_sub_id = Column(String(36), nullable=True)
    sort_order = Column(Integer, default=0, nullable=False)
    name = Column(String(255), nullable=False)
    is_optional = Column(Boolean, default=False, nullable=False)
    status = Column(Boolean, default=True, nullable=False)

    learning_objective = relationship("LearningObjectiveModel", back_populates="sub_objectives")


class StudentAcademicScoreModel(Base, Timestamps):
    __tablename__ = "student_academic_scores"

    id = Column(String(36), primary_key=True, default=generate_uuid, nullable=False)
    id_tp = Column(
        String(36),
        ForeignKey("tujuan_pembelajaran.id", ondelete="CASCADE"),
        nullable=False,
    )
    id_sub_tp = Column(
        String(36),
        ForeignKey("sub_tujuan_pembelajaran.id", ondelete="CASCADE"),
        nullable=True,
    )
    id_student = Column(
        String(36),
        ForeignKey("students.id", ondelete="CASCADE"),
        nullable=False,
    )
    id_class = Column(
        String(36),
        ForeignKey("classes.id_class", ondelete="CASCADE"),
        nullable=False,
    )
    score = Column(Float, nullable=True)
    notes = Column(String(255), nullable=True)


class PenilaianFormatifModel(Base, Timestamps):
    __tablename__ = "penilaian_formatif"

    id = Column(String(36), primary_key=True, default=generate_uuid, nullable=False)
    siswa_id = Column(
        String(36),
        ForeignKey("students.id", ondelete="CASCADE"),
        nullable=False,
    )
    tp_node_id = Column(
        String(36),
        ForeignKey("tujuan_pembelajaran.id", ondelete="CASCADE"),
        nullable=False,
    )
    judul_asesmen = Column(String(255), nullable=False)
    tanggal = Column(Date, nullable=True)
    nilai = Column(DECIMAL(5, 2), nullable=True)
    catatan = Column(Text, nullable=True)


class AturanAgregasiModel(Base, Timestamps):
    __tablename__ = "aturan_agregasi"

    id = Column(String(36), primary_key=True, default=generate_uuid, nullable=False)
    tp_node_id = Column(
        String(36),
        ForeignKey("tujuan_pembelajaran.id", ondelete="CASCADE"),
        nullable=False,
    )
    metode = Column(String(30), default="rata_rata", nullable=False)  # rata_rata | bobot | tertinggi | terakhir
    sertakan_formatif_langsung = Column(Boolean, default=True, nullable=False)


class RaporSiswaModel(Base, Timestamps):
    __tablename__ = "rapor_siswa"

    id = Column(String(36), primary_key=True, default=generate_uuid, nullable=False)
    siswa_id = Column(
        String(36),
        ForeignKey("students.id", ondelete="CASCADE"),
        nullable=False,
    )
    periode_id = Column(
        String(36),
        ForeignKey("school_informations.id_school_information", ondelete="CASCADE"),
        nullable=False,
    )
    tanggal_terbit = Column(Date, nullable=True)
    catatan_wali_kelas = Column(Text, nullable=True)

    details = relationship(
        "RaporDetailMapelModel",
        back_populates="rapor",
        cascade="all, delete-orphan",
    )


class RaporDetailMapelModel(Base, Timestamps):
    __tablename__ = "rapor_detail_mapel"

    id = Column(String(36), primary_key=True, default=generate_uuid, nullable=False)
    rapor_id = Column(
        String(36),
        ForeignKey("rapor_siswa.id", ondelete="CASCADE"),
        nullable=False,
    )
    mapel_id = Column(
        String(36),
        ForeignKey("school_subjects.id_subject", ondelete="CASCADE"),
        nullable=False,
    )
    semester_ganjil = Column(DECIMAL(5, 2), nullable=True)
    semester_genap = Column(DECIMAL(5, 2), nullable=True)
    nilai_uts = Column(DECIMAL(5, 2), nullable=True)
    nilai_uas = Column(DECIMAL(5, 2), nullable=True)
    nilai_akhir_mapel = Column(DECIMAL(5, 2), nullable=True)
    deskripsi_capaian = Column(Text, nullable=True)

    rapor = relationship("RaporSiswaModel", back_populates="details")


try:
    LearningObjectiveModel.__table__.create(bind=engine, checkfirst=True)
    SubLearningObjectiveModel.__table__.create(bind=engine, checkfirst=True)
    StudentAcademicScoreModel.__table__.create(bind=engine, checkfirst=True)
    PenilaianFormatifModel.__table__.create(bind=engine, checkfirst=True)
    AturanAgregasiModel.__table__.create(bind=engine, checkfirst=True)
    RaporSiswaModel.__table__.create(bind=engine, checkfirst=True)
    RaporDetailMapelModel.__table__.create(bind=engine, checkfirst=True)
    with engine.begin() as conn:
        for ddl in [
            "ALTER TABLE tujuan_pembelajaran ADD COLUMN is_optional BOOLEAN NOT NULL DEFAULT FALSE",
            "ALTER TABLE tujuan_pembelajaran ADD COLUMN sort_order INT NOT NULL DEFAULT 0",
            "ALTER TABLE sub_tujuan_pembelajaran ADD COLUMN parent_sub_id VARCHAR(36) NULL",
            "ALTER TABLE sub_tujuan_pembelajaran ADD COLUMN sort_order INT NOT NULL DEFAULT 0",
            "ALTER TABLE sub_tujuan_pembelajaran ADD COLUMN is_optional BOOLEAN NOT NULL DEFAULT FALSE",
            "ALTER TABLE rapor_detail_mapel ADD COLUMN nilai_uts DECIMAL(5,2) NULL",
            "ALTER TABLE rapor_detail_mapel ADD COLUMN nilai_uas DECIMAL(5,2) NULL",
        ]:
            try:
                conn.execute(text(ddl))
            except Exception:
                pass
except Exception:
    pass
